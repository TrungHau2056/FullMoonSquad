"""API đối tác: chữ ký, trả lời đúng quy ước từng bên, chống trùng, và không làm sai một đồng nào."""
import csv
import hashlib
import json
import threading
import time
from types import SimpleNamespace

import pytest

from app import config, db
from app import repository as repo
from app.adapters.official import load_official
from app.ingest.pii import init_vault, token_for
from app.partners import ghn, sepay, shopee, vnpay
from app.partners.common import BadPayload, BadSignature
from app.partners.simulator import Keys, PartnerSimulator, bank_accounts, via_partner_apis
from app.services.partner_inbox import PartnerInbox
from tests.test_official_dataset import DATASET

H = "/api/v1/webhooks"


# ------------------------------------------------------------------ chữ ký
def test_vnpay_signature_follows_the_documented_steps():
    """Chuỗi ký viết tay theo tài liệu: xếp theo tên, mã hóa kiểu PHP, bỏ vnp_SecureHash và tham số lạ."""
    import hmac
    p = {"vnp_TxnRef": "PAY1", "vnp_Amount": "1000000", "vnp_OrderInfo": "Thanh toan don:5", "x": "1", "vnp_SecureHash": "zz"}
    data = "vnp_Amount=1000000&vnp_OrderInfo=Thanh+toan+don%3A5&vnp_TxnRef=PAY1"
    assert vnpay.sign(p, "k") == hmac.new(b"k", data.encode(), hashlib.sha512).hexdigest()


def test_sepay_signature_window_and_raw_bytes():
    sim = PartnerSimulator(Keys(), clock=lambda: 1000)
    h, raw = sim.sepay(id=1, bank="VPBank", account="1", at="2026-12-20 10:00:00", amount=5, content="Đơn 1", ref="")
    sepay.verify(raw, h, sim.keys.sepay, 1300)
    for bad_raw, now, secret in ((raw, 1301, sim.keys.sepay), (raw + b" ", 1000, sim.keys.sepay), (raw, 1000, ""), (raw, 1000, "x")):
        with pytest.raises(BadSignature):
            sepay.verify(bad_raw, h, secret, now)
    with pytest.raises(BadSignature):
        sepay.verify(raw, h | {"x-sepay-timestamp": "²"}, sim.keys.sepay, 1000)


@pytest.mark.parametrize("response,transaction,want", [
    ("00", "00", "success"), ("00", "02", "pending"), ("24", "00", "pending"), ("07", "07", "held"), ("11", "02", "failed")])
def test_vnpay_success_needs_both_codes(response, transaction, want):
    assert vnpay.status_of(response, transaction) == want


@pytest.mark.parametrize("field,value", [("transferAmount", 10.5), ("transferAmount", True), ("transferAmount", -1),
                                         ("transferAmount", 0), ("transferType", "x"), ("transactionDate", "hôm nay")])
def test_sepay_rejects_bad_fields(field, value):
    _, raw = PartnerSimulator(Keys()).sepay(id=1, bank="B", account="1", at="2026-12-20 10:00:00", amount=5, content="x", ref="")
    with pytest.raises(BadPayload):
        sepay.parse(json.dumps(json.loads(raw) | {field: value}).encode())


def test_shopee_request_with_wrong_key_is_refused():
    sim = PartnerSimulator(Keys())
    sim.add_escrow(18, "SN1", dict(sale=100_000, commission=-8_001, withholding=-1_501, shipping_fee=-3_000))
    ok = sim.shopee_client().escrow_detail(18, sim.shop_token(18), "SN1")
    assert shopee.parse(ok) == dict(sale=100_000, commission=-8_001, withholding=-1_501, shipping_fee=-3_000)
    with pytest.raises(BadPayload):
        shopee.ShopeeClient(sim.PARTNER_ID, "sai", sim.shopee_server, time.time).escrow_detail(18, sim.shop_token(18), "SN1")


def test_ghn_utc_time_and_fold():
    sim = PartnerSimulator(Keys())
    b = dict(merchant_id="MCH-018", tracking_no="G1", order_id="ORD-1", cod=100, fee=10)
    calls = [sim.ghn(**b, type="switch_status", status="delivered", at="2026-09-12T01:00:00+07:00"),
             sim.ghn(**b, type="cod", status="delivered", at="2026-09-22T16:00:00+07:00", transferred_at="2026-09-22T16:00:00+07:00")]
    assert json.loads(calls[0][1])["Time"] == "2026-09-11T18:00:00.000Z"
    row = ghn.fold([ghn.parse(raw) for _, raw in calls])
    assert row["delivered_at"] == "2026-09-12T01:00:00+07:00" and row["remittance_status"] == "remitted"


# ------------------------------------------------------------------ cả bộ dữ liệu BTC đi vòng qua API đối tác
@pytest.mark.skipif(not (DATASET / "data" / "sales_orders.csv").exists(), reason="không có dataset BTC")
def test_whole_dataset_through_partner_apis_changes_nothing(tmp_path):
    def dump(name, transform):
        conn, vault = db.connect(tmp_path / f"{name}.db"), init_vault(tmp_path / f"{name}-vault.db")
        load_official(DATASET, conn, vault, transform)
        out = {t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY rowid")] for t in db.SOURCE_TABLES}
        conn.close(), vault.close()
        return out
    assert dump("file", None) == dump("api", via_partner_apis)


@pytest.mark.skipif(not (DATASET / "data" / "sales_orders.csv").exists(), reason="không có dataset BTC")
def test_dataset_values_really_come_from_the_partner_side(monkeypatch):
    """Bẻ sai phần nhận thì dữ liệu phải đổi theo: chứng tỏ bài so ở trên không lấy lén số từ file."""
    src = {n: list(csv.DictReader(open(DATASET / "data" / f"{n}.csv", encoding="utf-8-sig")))
           for n in ("bank_statement", "payments", "cod_shipments", "settlement_lines", "bank_accounts")}
    for mod, table, col in ((sepay, "bank_statement", "amount_vnd"), (vnpay, "payments", "amount_vnd")):
        real = mod.parse
        monkeypatch.setattr(mod, "parse", lambda x, real=real, col=col: real(x) | {col: 7})
        assert any(r[col] == "7" for r in via_partner_apis(src)[table])
        monkeypatch.setattr(mod, "parse", real)
    real_fold, real_escrow = ghn.fold, shopee.parse
    monkeypatch.setattr(ghn, "fold", lambda es: real_fold(es) | {"cod_amount_vnd": 7})
    monkeypatch.setattr(shopee, "parse", lambda x: real_escrow(x) | {"commission": -7})
    out = via_partner_apis(src)
    assert sum(r["cod_amount_vnd"] == "7" for r in out["cod_shipments"]) == 56
    assert sum(r["amount_vnd"] == "-7" for r in out["settlement_lines"]) >= 176


# ------------------------------------------------------------------ webhook trên app đang chạy
def _send(client, h, **body):
    r = client.post("/api/v1/demo/partners/send", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _tracked_claim(client, login, order_id, amount):
    """Đề xuất lập tay, đã duyệt và đã làm ngoài app: đang chờ tiền về."""
    h = login("u-018-acct")
    r = client.post(f"/api/v1/findings/{order_id}/draft", headers=h, json={
        "manual": {"action_type": "COLLECT_BALANCE", "amount_vnd": amount, "text": "thử"}})
    assert r.status_code == 201, r.text
    a = r.json()["action"]
    for uid in ("u-018-acct", "u-018-owner")[2 - a["required_approvals"]:]:
        r = client.post(f"/api/v1/actions/{a['action_id']}/approve", headers=login(uid),
                        json={"approver_id": uid, "decision": "approve", "comment": ""})
        if r.status_code == 403:  # người lập không được duyệt đề xuất của mình
            continue
    r = client.post(f"/api/v1/actions/{a['action_id']}/outcome", headers=h, json={"kind": "executed", "external_ref": "T-1"})
    assert r.status_code == 200, r.text
    return a["action_id"]


def test_bank_credit_closes_the_claim_once_even_if_sent_twice(client, login):
    aid = _tracked_claim(client, login, "ORD-F1808", 90_000)
    h = login("u-018-acct")
    bad = _send(client, h, event="sepay_credit", order_id="ORD-F1808", amount_vnd=90_000, tamper=True)
    assert bad["replies"][0]["status"] == 401 and bad["before"] == bad["after"]
    r = _send(client, h, event="sepay_credit", order_id="ORD-F1808", amount_vnd=60_000, times=2)
    assert [x["outcome"] for x in r["replies"]] == ["credited", "duplicate"]
    assert all(x["status"] == 200 and x["body"] == {"success": True} for x in r["replies"])
    got = next(a for a in r["after"] if a["action_id"] == aid)
    assert got["status"] == "PARTLY_RECOVERED"
    account = bank_accounts(config.DATA_DIR)["MCH-018"][1]
    assert account not in json.dumps(r) and account[-4:] in r["request"]["body"]
    paid = got["recovered_vnd"]
    r = _send(client, h, event="sepay_credit", order_id="ORD-F1808", amount_vnd=90_000)
    got = next(a for a in r["after"] if a["action_id"] == aid)
    assert got["status"] == "CLOSED" and got["recovered_vnd"] == paid + 90_000
    tr = client.get("/api/v1/findings/ORD-F1808/trace", headers=h).json()
    assert sum(s["event_type"] == "PARTNER_EVENT" for s in tr["steps"]) == 2


def test_public_webhooks_answer_in_each_partners_own_format(client):
    r = client.post(f"{H}/sepay", content=b"{}")
    assert r.status_code == 401 and r.json() == {"success": False, "message": "bad_signature"}
    r = client.get(f"{H}/vnpay", params={"vnp_Amount": "1"})
    assert r.status_code == 200 and r.json() == {"RspCode": "97", "Message": "Invalid signature"}
    assert client.post(f"{H}/ghn", content=b"{}").status_code == 401
    assert client.post(f"{H}/sepay", content=b"x" * 70_000).status_code == 413


def test_simulator_respects_login_role_and_merchant(client, login):
    body = {"event": "sepay_credit", "order_id": "ORD-F1808", "amount_vnd": 1}
    url = "/api/v1/demo/partners/send"
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, json=body, headers=login("u-015-acct")).status_code == 403
    assert client.post(url, json=body, headers=login("u-rm")).status_code in (400, 403)
    r = client.post(url, json=body | {"event": "ghn_cod_transferred"}, headers=login("u-018-acct"))
    assert r.status_code == 409 and r.json()["code"] == "no_partner_record"


# ------------------------------------------------------------------ hộp nhận tin, kho riêng
@pytest.fixture
def box(tmp_path):
    path = tmp_path / "store.db"
    conn = db.connect(path)
    repo.init(conn)
    conn.executescript("""
      CREATE TABLE merchants (merchant_id, owner_account);
      CREATE TABLE sales_orders (order_id, merchant_id);
      CREATE TABLE payments (payment_id, merchant_id, order_id, provider, provider_order_ref, status, amount_vnd);
      CREATE TABLE cod_shipments (shipment_id, merchant_id, order_id, carrier, tracking_no);
      INSERT INTO sales_orders VALUES ('ORD-0001','MCH-018'), ('ORD-0002','MCH-018'), ('ORD-0003','MCH-011');
      INSERT INTO payments VALUES ('PAY-000001','MCH-018','ORD-0001','VNPAY','WEB00000001','HELD','250000'),
                                  ('PAY-000002','MCH-018','ORD-0002','VNPAY','WEB00000002','CAPTURED','250000');
      INSERT INTO cod_shipments VALUES ('SHP-1','MCH-018','ORD-0001','GHN','GHN00000001');""")
    conn.execute("INSERT INTO merchants VALUES ('MCH-018', ?)", (token_for("8800", "account"),))
    conn.commit()
    keys = Keys()
    calls, events = [], []

    def make(connection):
        appr = SimpleNamespace(add_receipt=lambda mid, oid, kind, amt, actor: calls.append((oid, amt)))
        bus = SimpleNamespace(publish=lambda et, **kw: events.append((et, kw)))
        return PartnerInbox(connection, bus, appr, keys)
    yield SimpleNamespace(box=make(conn), make=make, path=path, sim=PartnerSimulator(keys), calls=calls, events=events, conn=conn)
    conn.close()


def _credit(s, content, amount=1000, id=1, account="8800"):
    return s.sim.sepay(id=id, bank="VPBank", account=account, at="2026-12-20 10:00:00", amount=amount, content=content, ref="FT1")


@pytest.mark.parametrize("content,amount,account,outcome,calls", [
    ("TT ORD0001 NGUYEN VAN A", 1000, "8800", "credited", [("ORD-0001", 1000)]),
    ("thanh toan web00000002", 1000, "8800", "credited", [("ORD-0002", 1000)]),
    ("COD GHN00000001", 1000, "8800", "credited", [("ORD-0001", 1000)]),
    ("TT ORD0001 ORD0002", 1000, "8800", "unmatched", []),      # hai đơn: để người xem
    ("TT ORD00011", 1000, "8800", "unmatched", []),             # mã dài hơn, không cắt bừa
    ("TT ORD0003", 1000, "8800", "unmatched", []),              # đơn của shop khác
    ("TT ORD0001", -1000, "8800", "money_out", []),
    ("TT ORD0001", 1000, "9999", "unknown_account", [])])
def test_credit_is_attached_only_when_the_order_is_certain(box, content, amount, account, outcome, calls):
    h, raw = _credit(box, content, amount, account=account)
    r = box.box.sepay(h, raw)
    assert (r.status, r.body, r.outcome) == (200, {"success": True}, outcome) and box.calls == calls
    assert "8800" not in str(box.events) and "NGUYEN" not in str(box.events)


def test_failed_effect_is_rolled_back_so_the_partner_can_resend(box):
    good, box.box.approvals.add_receipt = box.box.approvals.add_receipt, lambda *a: 1 / 0
    h, raw = _credit(box, "ORD-0001")
    assert box.box.sepay(h, raw).status == 500
    box.box.approvals.add_receipt = good
    assert box.box.sepay(h, raw).outcome == "credited"


def test_same_event_on_two_servers_at_once_counts_once(box):
    h, raw = _credit(box, "ORD-0001")
    gate, out = threading.Barrier(2), []

    def server():
        conn = db.connect(box.path)
        gate.wait()
        out.append(box.make(conn).sepay(h, raw).outcome)
        conn.close()
    ts = [threading.Thread(target=server) for _ in range(2)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sorted(out) == ["credited", "duplicate"] and len(box.calls) == 1


def test_vnpay_reply_codes(box):
    def ipn(**kw):
        a = dict(merchant_id="MCH-018", payment_id="PAY-000001", txn_no=1, amount=250_000, status="success", info="x") | kw
        return box.box.vnpay(box.sim.vnpay(**a)).body["RspCode"]
    assert ipn(payment_id="PAY-999999") == "01"
    assert ipn(merchant_id="MCH-011") == "01"        # máy thu của shop khác
    assert ipn(amount=2_500_000) == "04"
    assert ipn(payment_id="PAY-000002") == "02"      # đã ghi nhận từ trước
    assert [ipn(status="failed"), ipn(), ipn(), ipn(status="failed")] == ["00", "00", "02", "02"]
    p = box.sim.vnpay(merchant_id="MCH-018", payment_id="PAY-000001", txn_no=1, amount=250_000, status="success", info="x")
    assert box.box.vnpay(p | {"vnp_Amount": "1"}).body["RspCode"] == "97"
    assert box.calls == []  # cổng báo thành công không phải là tiền đã về


def test_carrier_saying_transferred_does_not_close_anything(box):
    a = dict(merchant_id="MCH-018", tracking_no="GHN00000001", order_id="ORD-0001", type="cod", status="delivered",
             at="2026-12-20T10:00:00+07:00", cod=1000, fee=10, transferred_at="2026-12-20T10:00:00+07:00")
    h, raw = box.sim.ghn(**a)
    assert [box.box.ghn(h, raw).outcome for _ in range(2)] == ["recorded", "duplicate"] and box.calls == []
    assert box.box.ghn(*box.sim.ghn(**a | {"merchant_id": "MCH-011"})).status == 404
    assert box.box.ghn({}, raw).status == 401


def test_off_unless_asked_and_never_on_vercel():
    import os
    import subprocess
    import sys
    code = "from app.api.main import app; print(sum('partner' in p or 'webhook' in p for p in app.openapi()['paths']))"
    base = {k: v for k, v in os.environ.items() if k not in ("PARTNER_SIM", "VERCEL")}

    def count(**env):
        return int(subprocess.run([sys.executable, "-c", code], env=base | env, cwd=config.ROOT / "backend",
                                  capture_output=True, text=True, check=True).stdout.split()[-1])
    assert count(PARTNER_SIM="0") == 0 and count(PARTNER_SIM="1", VERCEL="1") == 0 and count(PARTNER_SIM="1") == 5


def test_bank_accounts_are_read_for_both_data_layouts():
    assert bank_accounts(config.ROOT / "data" / "fixture")["MCH-018"][1]
    if (DATASET / "data").is_dir():
        assert bank_accounts(DATASET)["MCH-018"][1].isdigit()
