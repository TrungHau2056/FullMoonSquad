"""Chạy rule engine trên dataset chính thức của BTC (data/ + reference/ + practice_set/).

Dataset nằm ngoài git (dữ liệu của BTC). Không có thư mục thì cả file tự SKIP, CI vẫn xanh.
Đặt OFFICIAL_DATASET_DIR nếu gói dữ liệu không ở <repo>/dataset/ai-merchant-revenue-assurance.
"""
import json
import os
import re
import sqlite3
from pathlib import Path

import pytest

from app import config, db
from app.rules.evaluate import evaluate_merchant
from app.rules.metrics import sort_queue
from app.rules.routing import recommended_actions, required_approvals
from app.services.dataset_run import practice_check, raw_values, run_dataset

DATASET = Path(os.environ.get("OFFICIAL_DATASET_DIR", config.ROOT / "dataset" / "ai-merchant-revenue-assurance"))
pytestmark = pytest.mark.skipif(not (DATASET / "data" / "sales_orders.csv").exists(),
                                reason=f"không có dataset BTC tại {DATASET}")

# Số đếm theo mã trên 2.400 đơn: (số đơn, tổng exposure). Khớp bảng A3 của nhóm Data.
EXPECTED_BY_CODE = {
    "FEE_NOT_ACCRUED": (30, 0), "COD_NOT_REMITTED": (25, 19_657_460), "COMMISSION_NOT_ACCRUED": (25, 0),
    "SETTLEMENT_LATE": (25, 9_743_097), "TRANSFER_UNMATCHED": (25, 0), "REFUND_NOT_SYNCED": (20, 0),
    "PARTIAL_PAYMENT": (18, 1_894_000), "PLATFORM_SUBSIDY_MISSING": (18, 0), "ORDER_MAPPING_ERROR": (16, 0),
    "CANCEL_NOT_REFUNDED": (15, -8_358_126), "CASH_DRAWER_SHORT": (15, 1_022_000), "CHARGEBACK": (15, 4_715_000),
    "DUPLICATE_CAPTURE": (15, -9_078_128), "FALSE_PAYMENT_SUCCESS": (15, 6_442_000),
    "FEE_OVERCHARGE": (15, 257_128), "PAYOUT_NETTING": (15, 425_000), "PROVIDER_HOLD": (15, 10_560_034),
    "SHIPPING_OMITTED": (15, 435_000), "STALE_FEE_SCHEDULE": (15, 0), "WITHHOLDING_NOT_ACCRUED": (15, 0),
}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return run_dataset(DATASET, tmp_path_factory.mktemp("official"))


# ------------------------------------------------------------------ Phụ lục A: tập luyện tập
def test_practice_set_50_of_50(run):
    rows = practice_check(DATASET, run.findings)
    bad = [r for r in rows if not r["ok"]]
    assert len(rows) == 50 and not bad, bad


# ------------------------------------------------------------------ chạy trên mọi đơn
def test_full_run_counts(run):
    assert len(run.findings) == 2400 and len(run.summaries) == 40
    assert run.status_counts == {"MATCHED": 1813, "WAIT": 220, "OPEN": 367}
    # WAIT = 219 IN_TRANSIT + ORD-02400 (COD đang giao, hãng chưa thu)
    wait = [f for f in run.findings.values() if f["status"] == "WAIT"]
    assert sum(f["root_cause_code"] == "IN_TRANSIT" for f in wait) == 219
    assert [f["order_id"] for f in wait if f["root_cause_code"] != "IN_TRANSIT"] == ["ORD-02400"]
    assert sum(f["in_transit_vnd"] for f in run.findings.values()) == 125_672_038


def test_root_cause_distribution(run):
    got = {k: (n, e) for k, n, e in run.by_code()}
    assert got == EXPECTED_BY_CODE
    codes = {r["code"] for r in _reference(run, "root_causes")}
    assert set(got) <= codes


def test_every_exception_has_owner_and_evidence(run):
    for f in run.findings.values():
        assert f["evidence_refs"] and f["evidence_refs"][0] == f["order_id"]
        if f["is_exception"]:
            assert f["owner"] and f["priority"] in ("P0", "P1", "P2") and f["reasoning"]


# ------------------------------------------------------------------ bốn ca demo (đề mục 7)
def test_demo_ord_00047_cod_not_remitted(run):
    f = run.findings["ORD-00047"]
    assert (f["merchant_id"], f["root_cause_code"], f["status"]) == ("MCH-018", "COD_NOT_REMITTED", "OPEN")
    assert f["contractual_net_vnd"] == 418_460 and f["open_exposure_vnd"] == 418_460
    assert (f["expected_payout_date"], f["grace_end_date"]) == ("2026-09-14", "2026-09-15")
    assert f["contract_id"] == "CTR-0211" and f["owner"] == "carrier_ops" and f["priority"] == "P1"
    assert {"PAY-000045", "SHP-000003"} <= set(f["evidence_refs"])


def test_demo_ord_00373_duplicate_capture(run):
    f = run.findings["ORD-00373"]
    assert (f["merchant_id"], f["root_cause_code"], f["priority"]) == ("MCH-011", "DUPLICATE_CAPTURE", "P0")
    assert f["contractual_net_vnd"] == 922_807 and f["received_vnd"] == 1_845_614
    assert f["open_exposure_vnd"] == -922_807 and f["extra"]["refund_amount"] == 931_000
    assert f["contract_id"] == "CTR-0121" and f["money_state"] == "CUSTOMER_MONEY"
    assert {"PAY-000368", "PAY-000369", "STL-00203", "BNK-000512"} <= set(f["evidence_refs"])


def test_demo_ord_02186_in_transit(run):
    f = run.findings["ORD-02186"]
    assert (f["merchant_id"], f["root_cause_code"], f["status"], f["is_exception"]) == ("MCH-018", "IN_TRANSIT", "WAIT", 0)
    assert f["contractual_net_vnd"] == 120_990 and f["open_exposure_vnd"] == 0 and f["in_transit_vnd"] == 120_990
    assert (f["expected_payout_date"], f["grace_end_date"], f["recheck_date"]) == ("2026-12-02", "2026-12-03", "2026-12-04")


def test_demo_ord_00219_00220_mapping_counts_money_once(run):
    a, b = run.findings["ORD-00219"], run.findings["ORD-00220"]
    for f in (a, b):
        assert f["merchant_id"] == "MCH-015" and f["root_cause_code"] == "ORDER_MAPPING_ERROR"
        assert f["open_exposure_vnd"] == 0 and f["owner"] == "payment_ops" and f["needs_ai"]
    # 178.000 chỉ quy về ORD-00220 (mã phía cổng), không tính lần hai cho ORD-00219.
    assert b["received_vnd"] == 178_000 and a["received_vnd"] == 0
    assert {"PAY-000216", "TXN-000214", "STL-00133-001"} <= set(b["evidence_refs"])
    assert [tuple(m) for m in a["extra"]["mapping"]] == [("PAY-000216", "ORD-00219", "ORD-00220")]
    assert [[x["amount_vnd"] for x in recommended_actions(f)] for f in (a, b)] == [[178_000], [178_000]]


# ------------------------------------------------------------------ hai góc nhìn merchant (UC-5, UC-6)
def _channel_table(run, mid):
    out = {}
    for f in run.findings.values():
        if f["merchant_id"] != mid:
            continue
        r = out.setdefault(f["channel"], dict(orders=0, MATCHED=0, WAIT=0, OPEN=0, short=0, excess=0))
        r["orders"] += 1
        r[f["status"]] += 1
        if f["is_exception"]:
            r["short" if f["open_exposure_vnd"] > 0 else "excess"] += f["open_exposure_vnd"]
    return out


def test_uc5_mch_018_view(run):
    t = _channel_table(run, "MCH-018")
    assert t["WEB"] == dict(orders=32, MATCHED=22, WAIT=2, OPEN=8, short=1_853_890, excess=0)
    assert t["POS"] == dict(orders=27, MATCHED=23, WAIT=4, OPEN=0, short=0, excess=0)
    # AC-02.2: bổ sung vốn 80.000.000 tách khỏi doanh thu, không gắn đơn nào.
    nr = {x["bank_line_id"]: x for x in run.non_revenue["MCH-018"]}
    assert nr["BNK-000865"]["kind"] == "OWNER_FUNDS" and nr["BNK-000865"]["amount_vnd"] == 80_000_000
    assert not any("BNK-000865" in f["evidence_refs"] for f in run.findings.values())
    assert {x["kind"] for x in nr.values()} >= {"OWNER_FUNDS", "INTEREST", "ACCOUNT_FEE"}


def test_uc6_mch_011_view(run):
    t = _channel_table(run, "MCH-011")
    assert t["WEB"] == dict(orders=28, MATCHED=20, WAIT=3, OPEN=5, short=1_823_585, excess=-922_807)
    assert t["TIKTOK"] == dict(orders=20, MATCHED=18, WAIT=0, OPEN=2, short=0, excess=-797_240)
    assert t["SHOPEE"] == dict(orders=11, MATCHED=8, WAIT=2, OPEN=1, short=15_000, excess=0)


def test_ac_05_2_customer_money_first(run):
    q = [f["order_id"] for f in sort_queue([f for f in run.findings.values() if f["merchant_id"] == "MCH-011"])]
    assert q.index("ORD-00373") < q.index("ORD-00985") and q.index("ORD-00700") < q.index("ORD-00985")
    assert run.findings["ORD-00985"]["open_exposure_vnd"] == 1_723_585


def test_ac_07_3_small_book_change_needs_two(run):
    f = run.findings["ORD-00315"]
    assert f["root_cause_code"] == "FEE_NOT_ACCRUED" and f["extra"]["ledger_amount"] == 2_042
    assert required_approvals("LEDGER_FIX", 2_042) == 2


# ------------------------------------------------------------------ chính sách đối soát
def test_card_rail_mismatch_uses_domestic_and_blanks_net(run):
    f = run.findings["ORD-00223"]  # tập luyện tập để trống net
    assert f["contractual_net_vnd"] is None and f["expected_payout_date"] == "2026-09-11"
    assert f["root_cause_code"] == "FEE_OVERCHARGE" and f["extra"]["assumption"] == "card_rail_domestic"
    assert f["open_exposure_vnd"] == 20_000


def test_period_cost_adjustments_not_allocated(run):
    period = {lid for checks in run.batch_checks.values() for b in checks for lid in b["period_line_ids"]}
    assert len(period) == 24
    assert not any(period & set(f["evidence_refs"]) for f in run.findings.values())


def test_transfer_unmatched_pairs_one_credit_each(run):
    tu = [f for f in run.findings.values() if f["root_cause_code"] == "TRANSFER_UNMATCHED"]
    assert all(len(f["extra"]["candidates"]) == 1 for f in tu)
    assert len({f["extra"]["candidates"][0] for f in tu}) == 25
    # Tên người chuyển đã token hóa vẫn so được với người trả (cùng loại token): 18 ca có tên, 7 ca "CHUYEN KHOAN".
    assert sum(bool(f["extra"]["same_payer"]) for f in tu) == 18


def test_result_does_not_depend_on_row_order(run):
    conn = db.connect(run.store_path)
    try:
        data = db.MerchantScope(conn, "MCH-015").load_all()
    finally:
        conn.close()
    shuffled = {k: list(reversed(v)) for k, v in data.items()}
    key = lambda fs: sorted((f["order_id"], f["root_cause_code"], f["open_exposure_vnd"]) for f in fs)  # noqa: E731
    assert key(evaluate_merchant(data)["findings"]) == key(evaluate_merchant(shuffled)["findings"])


# ------------------------------------------------------------------ PII và cô lập merchant
def test_no_raw_pii_in_store_or_findings(run):
    raw = sorted(set(raw_values(run.vault_path)), key=len, reverse=True)
    assert len(raw) > 2000  # tên khách, người trả, số tài khoản, email, địa chỉ
    pat = re.compile("|".join(map(re.escape, raw)))
    conn = sqlite3.connect(run.store_path)
    try:
        for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{t}")')]
            for row in conn.execute(f'SELECT * FROM "{t}"'):
                for c, v in zip(cols, row):
                    assert not (isinstance(v, str) and pat.search(v)), f"PII thô ở {t}.{c}"
        names = [r[0] for r in conn.execute("SELECT counterparty FROM bank_statement WHERE txn_type = 'CREDIT_TRANSFER'")]
    finally:
        conn.close()
    assert sum(n.startswith("PII-NA-") for n in names) == 18
    blob = json.dumps([run.findings, run.summaries, run.channels, run.non_revenue], ensure_ascii=False)
    assert not pat.search(blob)


def test_evidence_belongs_to_same_merchant(run):
    conn = sqlite3.connect(run.store_path)
    try:
        owner = {}
        for table, col in db.ID_COLUMNS.items():
            owner |= dict(conn.execute(f'SELECT "{col}", merchant_id FROM "{table}"').fetchall())
        owner |= dict(conn.execute("SELECT provider_txn_id, merchant_id FROM payments").fetchall())
    finally:
        conn.close()
    for f in run.findings.values():
        for ref in f["evidence_refs"]:
            assert owner.get(ref) == f["merchant_id"], (f["order_id"], ref)


def _reference(run, name):
    conn = db.connect(run.store_path)
    try:
        return db.reference(conn, name)
    finally:
        conn.close()


# ------------------------------------------------------------------ lời viết cho người dùng
def test_claim_is_named_after_its_cause(run):
    want = {"FEE_OVERCHARGE": "Đề nghị đối tác hoàn phí thu dư", "CHARGEBACK": "Phản hồi tranh chấp thẻ",
            "SHIPPING_OMITTED": "Đề nghị đối tác bổ sung phí ship", "PAYOUT_NETTING": "Đề nghị đối tác xem lại tiền phạt"}
    got = {}
    for f in run.findings.values():
        for a in recommended_actions(f):
            if a["action_type"] == "CLAIM_PROVIDER":
                got.setdefault(f["root_cause_code"], set()).add(a["label"])
    assert got == {k: {v} for k, v in want.items()}


def test_late_wallet_money_is_checked_in_the_wallet_first(run):
    """Ví và sàn trả tiền vào ví của shop: việc đầu tiên là xem ví, không đề nghị đối tác chuyển tiền."""
    seen = set()
    for f in run.findings.values():
        for a in recommended_actions(f):
            if a["action_type"] == "PROVIDER_REQUEST" and f["root_cause_code"] == "SETTLEMENT_LATE":
                wallet = f["method"] in ("EWALLET", "ESCROW")
                assert (a["label"] == "Kiểm tra số dư ví đối tác") == wallet, f["order_id"]
                seen.add(wallet)
    assert seen == {True, False}


def test_chargeback_is_not_late(run):
    """Tiền đã về rồi mới bị ghi nợ lại: không đếm ngày trễ."""
    fs = [f for f in run.findings.values() if f["root_cause_code"] == "CHARGEBACK"]
    assert len(fs) == 15 and all(f["days_overdue"] == 0 and f["open_exposure_vnd"] > 0 for f in fs)


def test_explanations_use_no_technical_words(run):
    bad = re.compile(r"\b(seller basis|rail|payout|capture|settlement|provider|refund|net|merchant|classifier|cutoff|held|"
                     r"investigator|risk_review|onepay,? rail)\b|\b[A-Z]+_[A-Z_]+\b|\d{4}-\d\d-\d\d", re.I)
    hits = {x for f in run.findings.values() for x in f["reasoning"] + f["date_reasoning"] if bad.search(x)}
    hits |= {a["label"] for f in run.findings.values() for a in recommended_actions(f) if bad.search(a["label"])}
    assert not hits, sorted(hits)[:5]


# ------------------------------------------------------------------ nghiệp vụ theo tài liệu của BTC
def test_chargeback_splits_fee_and_also_fixes_the_books(run):
    """root_causes.csv: bị trừ tranh chấp cộng phí xử lý, sổ chưa ghi; khiếu nại và đồng thời ghi sổ."""
    for f in (f for f in run.findings.values() if f["root_cause_code"] == "CHARGEBACK"):
        ex, acts = f["extra"], recommended_actions(f)
        assert ex["disputed_vnd"] + ex["dispute_fee_vnd"] == ex["chargeback_vnd"] == f["open_exposure_vnd"]
        assert ex["disputed_vnd"] == f["net_breakdown"]["customer_paid"]
        assert [(a["action_type"], a["amount_vnd"]) for a in acts] == [
            ("CLAIM_PROVIDER", ex["chargeback_vnd"]), ("LEDGER_FIX", ex["chargeback_vnd"])]
        assert acts[1]["required_approvals"] == 2


def test_explanations_have_no_blank_reference(run):
    bad = [x for f in run.findings.values() for x in f["reasoning"] if re.search(r"\bmã\s*[;,.]|None", x)]
    assert not bad, bad[:3]


def test_every_non_vpbank_service_kept_has_a_vpbank_alternative():
    """Đề 6.3 và bảng trong vpbank-merchant-services-snapshot.md."""
    from app.rules.channels import nearest_vpbank as n
    assert {m: n("WEB", m) for m in ("CARD", "EWALLET", "QR_GATEWAY")} == dict.fromkeys(("CARD", "EWALLET", "QR_GATEWAY"), "EcomPay")
    assert n("WEB", "VIETQR") == n("WEB", "TRANSFER") == n("POS", "VIETQR") == n("WEB", "COD") == "MerchantQR"
    assert n("POS", "CARD") == "SmartPOS" and n("POS", "EWALLET") and n("POS", "QR_GATEWAY")
    assert n("SHOPEE", "ESCROW") is None and n("POS", "CASH") is None
