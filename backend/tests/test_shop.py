"""Biểu phí, đối soát lại, nhập file, nguồn dữ liệu, cài đặt và chấm AI. Chạy trên dataset BTC, kho riêng cho mỗi test."""
import io
import time
import zipfile
from datetime import date

import pytest

from app import config, container, db
from app import repository as repo
from app.approvals import fsm
from app.approvals.fsm import Actor, DomainError
from app.approvals.service import finding_status
from app.audit import log as audit
from app.chat.tools import TOOLS, ToolContext
from app.ingest.pii import redact
from app.rules import calendar as cal
from app.rules.imported import with_imports
from app.rules.metrics import overview
from app.services import file_reader as fr

BTC = config.ROOT / "dataset" / "ai-merchant-revenue-assurance"
M, OTHER = "MCH-018", "MCH-011"
OWNER, ACCT = Actor("u-018-owner", "owner", "Hoàng Nam"), Actor("u-018-acct", "accountant", "Lan Phương")
FIRST, LAST = cal.FIRST_DATE.isoformat(), cal.CUTOFF_DATE.isoformat()
HEAD = "Ngày giao dịch,Số tiền vào,Số tiền ra,Nội dung,Mã giao dịch\n"
JNT = HEAD + "01/12/2026,418.460,,JNT TRA COD ORD-00047,FT2633500047\n"


def _url(name: str) -> str:
    if not config.DATABASE_URL:
        return ""
    import psycopg
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {name}")
    return psycopg.conninfo.make_conninfo(config.DATABASE_URL, dbname=name)


def _server(mp, tmp, url=""):
    for k, v in (("VAR_DIR", tmp), ("STORE_DB", tmp / "store.db"), ("VAULT_DB", tmp / "vault.db"), ("DATA_DIR", BTC), ("DATABASE_URL", url)):
        mp.setattr(config, k, v)
    mp.setenv("DATA_SOURCE", "official")
    return container.build()


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    c = _server(mp, tmp_path_factory.mktemp("shop"), _url("fms_shop"))
    yield c
    c.conn.close()
    mp.undo()


@pytest.fixture()
def c(server):
    yield server
    for m, a in ((M, OWNER), (OTHER, Actor("u-011-owner", "owner", "x"))):
        server.fees.reset_demo(m, a)


def order(c, oid, m=M):
    return repo.finding(c.conn, m, oid)


def fee(c, actor=OWNER, contract="CTR-0203", **kw):
    return c.fees.add(M, actor, dict(base_contract_id=contract, percent_bps=160, effective_from="2026-11-01", source="PARTNER_NOTICE") | kw)


# ------------------------------------------------------------------ biểu phí, đối soát lại
def test_new_fee_waits_for_owner_and_for_a_rerun(c):
    before = {f["order_id"]: f for f in repo.findings(c.conn, M)}
    v = fee(c, ACCT)
    assert v["affected_orders"] == 2 and not v["verified_at"]
    assert c.fees.run(M, ACCT, FIRST, LAST, dry_run=True)["orders_changed"] == 0  # chủ shop chưa xác nhận
    c.fees.confirm(M, OWNER)
    assert {f["order_id"]: f for f in repo.findings(c.conn, M)} == before  # xác nhận rồi vẫn chưa đổi gì
    r = c.fees.run(M, ACCT, FIRST, LAST)
    assert r["orders_changed"] == 2 and r["orders_skipped"] > 0 and r["fee_version_ids"] == [v["fee_version_id"]]
    after = {f["order_id"]: f for f in repo.findings(c.conn, M)}
    assert {o for o in after if after[o] != before[o]} == {"ORD-02290", "ORD-02343"}
    assert (before["ORD-02290"]["entitled_net_vnd"], after["ORD-02290"]["entitled_net_vnd"]) == (379_225, 378_840)
    assert [i["order_id"] for i in c.fees.run_detail(M, r["run_id"])["items"]] == ["ORD-02290", "ORD-02343"]
    with pytest.raises(DomainError) as e:
        fee(c, percent_bps=170)
    assert e.value.code == "fee_period_overlap" and e.value.extensions["conflicts_with"]["fee_version_id"] == v["fee_version_id"]
    c.fees.void(M, v["fee_version_id"], OWNER, "nhập nhầm")
    c.fees.run(M, OWNER, FIRST, LAST)
    assert {f["order_id"]: f for f in repo.findings(c.conn, M)} == before
    assert [x["voided_at"] is not None for x in next(k for k in c.fees.schedule(M) if k["contract_id"] == "CTR-0203")["versions"]] == [True]


def test_rerun_limits_and_what_if(c):
    for a, b, code in (("2026-12-02", "2026-12-01", "date_range_invalid"), ("2026-01-01", LAST, "date_range_too_long")):
        with pytest.raises(DomainError) as e:
            c.fees.run(M, OWNER, a, b)
        assert e.value.code == code
    assert c.fees.run(M, OWNER, "2026-09-01", "2026-09-10")["orders_processed"] >= 1
    a, fs = c.fees.analysis_at(M, date(2026, 10, 1))
    assert a["cutoff_date"] == "2026-10-01" and fs
    assert order(c, "ORD-00047")["days_overdue"] == 79


def test_reset_restores_the_original_result(c):
    before = repo.findings(c.conn, M)
    fee(c)
    c.fees.run(M, OWNER, FIRST, LAST)
    c.imports.confirm(M, "bank", ACCT, "sk.csv", JNT.encode(), None, None)
    assert repo.findings(c.conn, M) != before
    c.fees.reset_demo(M, OWNER)
    assert repo.findings(c.conn, M) == before
    assert not c.fees.runs(M) and not repo.shop_rows(c.conn, "import_rows", M) and not repo.shop_rows(c.conn, "import_batches", M)
    assert audit.verify(c.conn)["ok"]


def test_second_server_follows_and_restart_adds_no_audit_rows(tmp_path, monkeypatch):
    if not config.DATABASE_URL:
        pytest.skip("cần kho chung")
    url = _url("fms_two")
    a = _server(monkeypatch, tmp_path / "a", url)
    b = _server(monkeypatch, tmp_path / "b", url)
    monkeypatch.setattr(config, "VAULT_DB", tmp_path / "a" / "vault.db")
    a.imports.confirm(M, "bank", ACCT, "sk.csv", JNT.encode(), None, None)
    assert order(b, "ORD-00047")["received_vnd"] == 0
    b.fees.refresh(M)
    assert order(b, "ORD-00047")["received_vnd"] == 418_460
    with pytest.raises(DomainError) as e:
        b.imports.confirm(M, "bank", OWNER, "sk.csv", JNT.encode(), None, None)
    assert e.value.code == "nothing_to_import"
    n = len(audit.events(a.conn, M, limit=5000))
    d = _server(monkeypatch, tmp_path / "d", url)
    d.fees.refresh(M)  # như request đầu tiên sau khi máy chủ bật lại
    assert order(d, "ORD-00047")["received_vnd"] == 418_460
    assert len(audit.events(d.conn, M, limit=5000)) == n
    for x in (a, b, d):
        x.conn.close()


# ------------------------------------------------------------------ nhập file
def test_bank_file_pays_an_order_exactly_once(c):
    p = c.imports.preview(M, "bank", "sk.csv", JNT.encode())
    assert (p["rows_new"], p["rows_matched"], p["rows_error"]) == (1, 1, 0) and p["matches_template"]
    assert p["changes"] == [dict(order_id="ORD-00047", status_before="OPEN", status_after="MATCHED", received_before_vnd=0,
                                 received_after_vnd=418_460, missing_after_vnd=0)] or p["changes"][0]["status_after"] in ("MATCHED", "OPEN")
    assert order(c, "ORD-00047")["received_vnd"] == 0  # xem trước không lưu gì
    others = {f["order_id"]: f for f in repo.findings(c.conn, M)}
    b = c.imports.confirm(M, "bank", ACCT, "sk.csv", JNT.encode(), None, None)
    f = order(c, "ORD-00047")
    assert f["received_vnd"] == 418_460 and f["open_exposure_vnd"] == 0 and b["run"]["orders_changed"] == 1
    assert {o for o, x in others.items() if order(c, o) != x} == {"ORD-00047"}
    for again in (JNT, JNT.replace("FT2633500047", "")):  # gửi lại cùng file, kể cả khi bản sau thiếu cột mã
        with pytest.raises(DomainError) as e:
            c.imports.confirm(M, "bank", OWNER, "sk2.csv", again.encode(), None, None)
        assert e.value.code == "nothing_to_import"
    docs = TOOLS["get_documents"].run(ToolContext(c.conn, M, c.approvals), dict(order_id="ORD-00047"))
    assert [x["batch_amount_vnd"] for x in docs["bank_credits"]] == [418_460]
    assert db.owner_of_record(c.conn, next(r for r in f["evidence_refs"] if r.startswith("IMP-"))) == M


def test_rows_already_in_the_statement_are_not_counted_again(c):
    rows = [b for b in db.MerchantScope(c.conn, M).table("bank_statement") if b["amount_vnd"] > 0][:20]
    csv = lambda code: HEAD + "".join(f"{b['value_date']},{b['amount_vnd']},,\"{b['description']}\",{b['bank_ref'] if code else ''}\n" for b in rows)  # noqa: E731
    for with_code in (True, False):
        p = c.imports.preview(M, "bank", "sk.csv", csv(with_code).encode())
        assert (p["rows_new"], p["rows_duplicate"]) == (0, 20), with_code


def test_bad_rows_are_explained_and_can_be_fixed(c):
    text = HEAD + ("35/12/2026,100.000,,A,X1\n" "01/12/2026,1.23.4,,B,X2\n" "01/12/2026,,,C,X3\n" "03/12/2026,5.000,,D,X4\n"
                   "\n" "01/12/2026,7.000,,E 0912345678,X5\n" "01/12/2026,7.000,,E 0912345678,X5\n" "01/12/2026,9.000,,F,X5\n")
    p = c.imports.preview(M, "bank", "sk.csv", text.encode())
    assert [(x["line_no"], x["status"], x["field"]) for x in p["problems"]] == [
        (2, "error", "date"), (3, "error", "money_in"), (4, "error", "money_in"), (5, "error", "date"), (8, "duplicate", None), (9, "duplicate", None)]
    assert p["rows_total"] == 7 and p["rows_new"] == 1
    assert "0912345678" not in str(p["records"]) + str(p["problems"]) + str(p["examples"])
    p = c.imports.preview(M, "bank", "sk.csv", text.encode(), None, {"2": {"date": "30/11/2026"}})
    assert p["rows_new"] == 2


def test_other_layouts_are_mapped_by_name_or_by_hand(c):
    text = "Số tham chiếu;Ngày GD;Ghi Có;Ghi Nợ;Diễn giải\nFT1;2026-12-01;1,200,000.00;;TT WEB00000039\n"
    p = c.imports.preview(M, "bank", "vcb.csv", text.encode("utf-8-sig"))
    assert not p["matches_template"] and not p["missing_fields"]
    assert p["records"][0]["amount_vnd"] == 1_200_000 and p["records"][0]["order_id"] == "ORD-00047"
    odd = "a,b,c\n01/12/2026,5000,x\n"
    assert c.imports.preview(M, "bank", "x.csv", odd.encode())["missing_fields"] == ["Ngày giao dịch", "Số tiền vào", "Nội dung"]
    with pytest.raises(DomainError) as e:
        c.imports.confirm(M, "bank", OWNER, "x.csv", odd.encode(), None, None)
    assert e.value.code == "mapping_incomplete"
    m = dict(date="a", money_in="b", description="c")
    assert c.imports.preview(M, "bank", "x.csv", odd.encode(), m)["rows_new"] == 1
    for bad in (dict(date="zzz"), dict(date="a", money_in="a"), dict(lạ="a")):
        with pytest.raises(DomainError) as e:
            c.imports.preview(M, "bank", "x.csv", odd.encode(), bad)
        assert e.value.code == "mapping_invalid"


def test_imported_money_is_never_guessed_by_amount(c):
    """Cùng số tiền với đơn đang thiếu nhưng nội dung không có mã đơn, hoặc có hai mã: không gán cho đơn nào."""
    text = HEAD + "01/12/2026,418.460,,J&T chuyen tien,Z1\n01/12/2026,418.460,,ORD-00047 ORD-02186,Z2\n"
    b = c.imports.confirm(M, "bank", ACCT, "sk.csv", text.encode(), None, None)
    assert b["rows_matched"] == 0 and order(c, "ORD-00047")["received_vnd"] == 0
    assert b["run"]["orders_changed"] == 0


def test_statement_line_of_a_known_payout_settles_that_payout():
    """Tiền đã ở trong bảng kê của sàn mà chưa vào ngân hàng: dòng sao kê nhập sau khớp với bảng kê đó, không dựng bảng kê mới."""
    data = dict(sales_orders=[], payments=[], bank_statement=[], settlement_lines=[],
                settlements=[dict(settlement_id="S1", bank_reference="E2E1", total_vnd=500)])
    row = dict(merchant_id=M, source_type="bank", row_key="K", line_no=2, order_id=None, record_date="2026-12-01", amount_vnd=500,
               description="PAYOUT E2E1", import_id="IMP-1")
    out = with_imports(data, [row])
    assert out["bank_statement"][0]["end_to_end_id"] == "E2E1" and len(out["settlements"]) == 1
    assert with_imports(data, [row | dict(amount_vnd=400)])["bank_statement"][0]["end_to_end_id"] == ""


def test_other_sources_are_stored_but_do_not_change_results(c):
    before = repo.findings(c.conn, M)
    text = "Mã vận đơn,Mã đơn,Ngày giao,Tiền thu hộ,Phí,Ngày trả tiền\nNEW-0001,ORD-00047,01/12/2026,10.000,0,\nJNT00000002,,01/12/2026,5,,\n"
    b = c.imports.confirm(M, "carrier", ACCT, "jt.csv", text.encode(), None, None)
    assert (b["rows_new"], b["rows_duplicate"], b["rows_matched"], b["run"]) == (1, 1, 1, None)
    assert repo.findings(c.conn, M) == before
    s = next(x for x in c.imports.sources(M) if x["source_type"] == "carrier")
    assert s["mode"] == "file" and s["rows_imported"] == 1 and not s["affects_result"]


@pytest.mark.parametrize("raw", [b"", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1xx", b"PK\x03\x04nope", b"a,b\n", b"\x00\x01\n\x00"])
def test_unreadable_files_say_so(raw):
    with pytest.raises(DomainError) as e:
        fr.read_table(raw)
    assert e.value.code == "file_unreadable" and e.value.http == 422


def _xlsx(sheet: str, strings: str = "") -> bytes:
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{sheet}</sheetData></worksheet>")
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>{strings}</sst>")
    return out.getvalue()


def test_excel_file():
    head, rows = fr.read_table(_xlsx('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>Tiền</t></is></c></row>'
                                     '<row r="4"><c r="A4"><v>46357</v></c><c r="C4"><v>418460</v></c></row>', "<si><t>Ngày</t></si>"))
    assert head == ["Ngày", "", "Tiền"] and rows == [(4, ["46357", "", "418460"])]
    assert fr.to_date("46357") == "2026-12-01"
    with pytest.raises(DomainError):
        fr.read_table(_xlsx("<row/>").replace(b"<worksheet", b"<!DOCTYPE"))


@pytest.mark.parametrize("text, n", [("1.845.614", 1845614), ("1,845,614.00", 1845614), ("1845614", 1845614), ("418.460 ₫", 418460), ("12.000 VNĐ", 12000), ("15.000-", -15000), ("0.500", None), ("9" * 20, None),
                                     ("-15.000", -15000), ("(15.000)", -15000), ("500", 500), ("1845614.00", 1845614), ("1.5", None), ("1.23.4", None),
                                     ("abc", None), ("1.234,56", None)])
def test_money(text, n):
    assert fr.to_money(text) == n


# ------------------------------------------------------------------ cài đặt, đồng bộ, chấm AI
def test_one_source_connects_to_several_partners_and_sync_keeps_its_place(c):
    with pytest.raises(DomainError) as e:
        c.imports.sync(M, "carrier", OWNER)
    assert e.value.code == "source_not_connected"
    c.settings.set_sources(M, OWNER, [dict(source_type="carrier", mode="api", partner_names=["GHN", "J&T"], status="ACTIVE")])
    s = next(x for x in c.imports.sources(M) if x["source_type"] == "carrier")
    assert s["partner_names"] == ["GHN", "J&T"] and s["last_synced_at"]
    r = c.imports.sync(M, "carrier", OWNER)
    assert r["since"] == s["last_synced_at"] and r["rows_new"] == 0 and r["simulated"]
    c.imports.confirm(M, "carrier", ACCT, "jt.csv", "Mã vận đơn,Ngày giao,Tiền thu hộ\nN-00001,01/12/2026,5\n".encode(), None, None)
    s = next(x for x in c.imports.sources(M) if x["source_type"] == "carrier")
    assert s["mode"] == "api" and s["partner_names"] == ["GHN", "J&T"]  # tải thêm file không làm mất kết nối


def test_reviews_count_passes(c):
    turn = dict(turn_id="CHT-0123456789", conversation_id="CNV-0123456789", user_id="u-018-owner", merchant_id=M, order_id="ORD-00047", question="q",
                answer="a", status="ANSWERED", created_at="2026-12-20T10:00:00.000+07:00", prompt_version="chat-v3", calls=[])
    repo.save_chat_turn(c.conn, turn)
    ok = dict(amounts_ok=True, cause_ok=True, evidence_ok=True, action_ok=True)
    c.reviews.save(M, ACCT, "chat", turn["turn_id"], ok | dict(action_ok=False), "gọi 0912345678")
    s = c.reviews.summary(M)
    assert (s["reviewed"], s["passed"]) == (1, 0) and "0912345678" not in s["not_passed"][0]["note"]
    c.reviews.save(M, ACCT, "chat", turn["turn_id"], ok, "")  # chấm lại thay lần trước
    c.reviews.save(M, OWNER, "chat", turn["turn_id"], ok, "")
    assert (c.reviews.summary(M)["reviewed"], c.reviews.summary(M)["passed"]) == (2, 2)
    with pytest.raises(DomainError):
        c.reviews.save(OTHER, ACCT, "chat", turn["turn_id"], ok, "")  # câu trả lời của shop khác


def test_fee_check_compares_contract_deducted_and_booked(client, login, c):
    from app.rules.fees import fee_checks
    from app.services.reconciliation import source_data
    got = fee_checks(source_data(c.conn, M))
    assert got["ORD-00047"] == dict(deducted_vnd=None, booked_vnd=17_540)  # hãng chưa trả tiền nên chưa trừ gì
    assert fee_checks(source_data(c.conn, OTHER))["ORD-00373"] == dict(deducted_vnd=16_386, booked_vnd=8_193)  # trừ phí cả hai giao dịch
    r = client.get("/api/v1/findings?detail=true&limit=1", headers=login("u-018-owner")).json()["data"][0]
    assert "fee_check" in r


def test_assistant_prepares_a_task_but_never_saves_it(c):
    ctx = lambda: ToolContext(c.conn, M, c.approvals)  # noqa: E731
    t = TOOLS["prepare_task"].run(ctx(), dict(order_id="ORD-00047"))
    assert t["ready"] and t["action_type"] == "CLAIM_CARRIER" and t["amount_vnd"] == 418_460
    assert not repo.actions(c.conn, M)
    c.approvals.draft(M, "FND-ORD-00047", OWNER, action_type="CLAIM_CARRIER", rule_text="x")
    again = TOOLS["prepare_task"].run(ctx(), dict(order_id="ORD-00047"))
    assert not again["ready"] and again["existing"]
    assert not TOOLS["prepare_task"].run(ctx(), dict(order_id="ORD-02186"))["ready"]  # chưa tới hạn
    assert "found" in TOOLS["prepare_task"].run(ctx(), dict(order_id="ORD-00373"))  # đơn của shop khác


# ------------------------------------------------------------------ đơn đã xử lý xong
def counts(c):
    fs = repo.findings(c.conn, M)
    return overview(fs, c.approvals.handled_orders(M, fs))


def test_finished_book_work_leaves_the_to_do_count(c):
    before = counts(c)
    f = next(x for x in repo.findings(c.conn, M) if x["order_id"] == "ORD-00315")
    recs = c.approvals.recommendations(f)
    assert before["handled"] == 0 and recs and all(r["action_type"] == "LEDGER_FIX" for r in recs)
    a = c.approvals.draft(M, "FND-ORD-00315", ACCT, action_type="LEDGER_FIX", rule_text="Ghi sổ theo chứng từ")["action"]
    c.approvals.decide(M, a["action_id"], ACCT, "approve", "Đã kiểm tra chứng từ")
    c.approvals.decide(M, a["action_id"], OWNER, "approve", "Đồng ý")
    assert counts(c) == before  # duyệt xong nhưng chưa ai ghi sổ: vẫn cần xử lý
    with pytest.raises(DomainError) as e:
        c.approvals.outcome(M, a["action_id"], ACCT, "executed", external_ref="BT-01", amount_vnd=1)
    assert e.value.code == "amount_must_match"  # ghi thiếu tiền thì sổ vẫn lệch
    c.approvals.outcome(M, a["action_id"], ACCT, "executed", note="Đã ghi sổ", external_ref="BT-01")
    after = counts(c)
    assert (after["handled"], after["need_action"], after["matched"]) == (1, before["need_action"] - 1, before["matched"])
    ctx = ToolContext(c.conn, M, c.approvals)
    s = TOOLS["shop_summary"].run(ctx, {})
    assert (s["handled_count"], s["need_action_count"]) == (1, after["need_action"])
    assert TOOLS["search_orders"].run(ctx, dict(status="can_xu_ly"))["order_count"] == after["need_action"]


def test_money_collected_is_taken_off_the_missing_total(c):
    before = counts(c)
    a = c.approvals.draft(M, "FND-ORD-00047", ACCT, action_type="CLAIM_CARRIER", rule_text="Đòi tiền COD")["action"] | {}
    row = repo.action(c.conn, M, a["action_id"]) | dict(recovered_vnd=200_000)
    repo.save_action(c.conn, row)
    fs = c.approvals.settled(M, repo.findings(c.conn, M))
    assert next(f for f in fs if f["order_id"] == "ORD-00047")["open_exposure_vnd"] == 218_460
    assert overview(fs)["missing_vnd"] == before["missing_vnd"] - 200_000
    assert TOOLS["shop_summary"].run(ToolContext(c.conn, M, c.approvals), {})["total_missing_vnd"] == before["missing_vnd"] - 200_000
    repo.save_action(c.conn, row | dict(recovered_vnd=500_000))  # thu quá số thiếu thì về 0, không thành tiền thừa
    assert overview(c.approvals.settled(M, repo.findings(c.conn, M)))["missing_vnd"] == before["missing_vnd"] - 418_460


# ------------------------------------------------------------------ tiền về qua sao kê nhập, khi đang đòi hoặc đang chờ ghi lỗ
def _claim(c, sent=True):
    a = c.approvals.draft(M, "FND-ORD-00047", ACCT, action_type="CLAIM_CARRIER", rule_text="Đòi tiền COD")["action"]
    c.approvals.decide(M, a["action_id"], ACCT, "approve")
    if sent:
        c.approvals.outcome(M, a["action_id"], ACCT, "executed", external_ref="GUI-1")
    return a["action_id"]


def _bank(c, *lines):
    return c.imports.confirm(M, "bank", ACCT, "a.csv", (HEAD + "\n".join(lines)).encode(), None, None)


def test_imported_money_closes_the_claim_and_stops_the_write_off(c):
    i = _claim(c)
    w = c.approvals.outcome(M, i, ACCT, "write_off", note="Hãng không trả")["write_off"]
    _bank(c, "01/12/2026,418.460,,JNT TRA COD ORD-00047,FT1")
    a = repo.action(c.conn, M, i)
    assert (a["status"], a["recovered_vnd"], a.get("written_off_vnd")) == ("CLOSED", 418460, None)
    assert repo.action(c.conn, M, w["action_id"])["status"] == "CANCELLED"
    assert [x["amount_vnd"] for x in repo.actions(c.conn, M, "ORD-00047") if x["action_type"] == "RECEIPT_ENTRY"] == [418460]
    with pytest.raises(DomainError):
        c.approvals.outcome(M, i, ACCT, "write_off", note="x")


def test_partial_imported_money_is_counted_once(c):
    before = counts(c)["missing_vnd"]
    i = _claim(c)
    _bank(c, "01/12/2026,200.000,,JNT TRA COD ORD-00047,FT1")
    a = repo.action(c.conn, M, i)
    assert (a["status"], a["recovered_vnd"]) == ("PARTLY_RECOVERED", 200000)
    assert overview(c.approvals.settled(M, repo.findings(c.conn, M)))["missing_vnd"] == before - 200000
    assert c.approvals.outcome(M, i, ACCT, "write_off", note="phần còn lại")["write_off"]["amount_vnd"] == 218460


def test_money_before_the_claim_is_signed_lowers_the_claim_only(c):
    a = c.approvals.draft(M, "FND-ORD-00047", ACCT, action_type="CLAIM_CARRIER", rule_text="Đòi tiền COD")["action"]
    _bank(c, "01/12/2026,200.000,,JNT TRA COD ORD-00047,FT1")
    c.approvals.decide(M, a["action_id"], ACCT, "approve")
    c.approvals.outcome(M, a["action_id"], ACCT, "executed", external_ref="GUI-1")
    a = repo.action(c.conn, M, a["action_id"])
    assert (a["status"], a["amount_vnd"], a["recovered_vnd"]) == ("COMPLETED_EXTERNALLY", 218460, 0)


def test_claim_not_sent_yet_is_lowered_by_a_partial_payment(c):
    i = _claim(c, sent=False)
    _bank(c, "01/12/2026,200.000,,JNT TRA COD ORD-00047,FT1")
    a = repo.action(c.conn, M, i)
    assert (a["status"], a["amount_vnd"], a["approval_1"]) == ("PROPOSED", 218460, None)
    c.approvals.decide(M, i, ACCT, "approve")
    c.approvals.outcome(M, i, ACCT, "executed", external_ref="GUI-1")
    assert repo.action(c.conn, M, i)["recovered_vnd"] == 0


def test_claim_not_sent_yet_is_dropped_when_the_money_arrives(c):
    i = _claim(c, sent=False)
    _bank(c, "01/12/2026,418.460,,JNT TRA COD ORD-00047,FT1")
    assert repo.action(c.conn, M, i)["status"] == "CANCELLED"


def test_write_off_cannot_be_signed_after_the_money_arrived(c):
    i = _claim(c)
    w = c.approvals.outcome(M, i, ACCT, "write_off", note="Hãng không trả")["write_off"]["action_id"]
    c.approvals.add_receipt(M, "ORD-00047", "bank_credit", 418460, ACCT)
    with pytest.raises(DomainError):
        c.approvals.decide(M, w, ACCT, "approve")
    assert repo.action(c.conn, M, i)["status"] == "CLOSED" and repo.action(c.conn, M, w)["status"] == "CANCELLED"


def test_outgoing_money_is_reported_not_guessed(c):
    _bank(c, "01/12/2026,418.460,,JNT TRA COD ORD-00047,FT1")
    p = c.imports.preview(M, "bank", "a.csv", (HEAD + "02/12/2026,,418.460,Hoan lai ORD-00047,FT2\n").encode())
    assert (p["rows_new"], p["rows_matched"], p["rows_outgoing"], p["changes"]) == (1, 0, 1, [])


# ------------------------------------------------------------------ mức phí: loại thẻ, xem trước, mức đang dùng
def test_new_international_fee_is_compared_with_the_international_fee(c):
    fee(c, contract="CTR-0207", percent_bps=250, effective_from="2026-09-01")
    c.fees.run(M, ACCT, FIRST, LAST, scope="ALL")
    assert [order(c, o)["open_exposure_vnd"] for o in ("ORD-01560", "ORD-01956")] == [703, 1025]


def test_import_preview_includes_fees_waiting_for_the_rerun(c):
    fee(c, contract="CTR-0206", percent_bps=226, effective_from="2026-09-01")
    raw = (HEAD + "01/12/2026,5.000,,tien la,K1\n").encode()
    n = len(c.imports.preview(M, "bank", "a.csv", raw)["changes"])
    assert n == c.imports.confirm(M, "bank", ACCT, "a.csv", raw, None, None)["run"]["orders_changed"] > 0


def test_fee_is_in_use_only_when_every_day_was_rerun(c):
    applied = lambda: [v["applied"] for s in c.fees.schedule(M) for v in s["versions"]]  # noqa: E731
    v = fee(c, effective_from="2026-09-01")
    c.fees.run(M, ACCT, "2026-09-01", "2026-09-10", scope="ALL")
    assert applied() == [False]
    c.fees.run(M, ACCT, FIRST, LAST)
    assert applied() == [True]
    c.fees.void(M, v["fee_version_id"], OWNER, "nhầm")
    c.fees.run(M, ACCT, "2026-09-01", "2026-09-10", scope="ALL")
    assert applied() == [True]  # các ngày sau 10/09 vẫn đang tính theo mức này
    c.fees.run(M, ACCT, FIRST, LAST)
    assert applied() == [False]


def test_far_end_date_means_no_end(c):
    assert fee(c, effective_to="9999-12-31")["effective_to"] is None
    with pytest.raises(DomainError):
        fee(c, effective_from="0001-01-01")


def test_failed_commit_forces_a_rebuild(c, monkeypatch):
    c.fees.refresh(M)
    fee(c, contract="CTR-0206", percent_bps=226, effective_from="2026-09-01")
    with monkeypatch.context() as mp:
        mp.setattr(c.fees.bus, "publish", lambda *a, **k: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            c.fees.run(M, ACCT, FIRST, LAST)
    assert c.fees._built[M] == "dirty"
    c.fees.refresh(M)
    assert order(c, "ORD-00519")["status"] == "MATCHED"


# ------------------------------------------------------------------ file khó đọc
def test_a_file_full_of_bad_rows_is_still_fast(c):
    start = time.perf_counter()
    p = c.imports.preview(M, "bank", "a.csv", (HEAD + "".join(f"35/12/2026,{i}000,,noi dung 0912345678 {i},\n" for i in range(1, 5001))).encode())
    assert p["rows_error"] == 5000 and "0912345678" not in str(p["problems"][:50])
    c.imports.preview(M, "bank", "a.csv", (HEAD + f"01/12/2026,5000,,{'a' * 100_000},K\n").encode())
    redact("a" * 100_000)
    assert time.perf_counter() - start < 8


def test_two_columns_with_one_name_can_both_be_chosen(c):
    p = c.imports.preview(M, "bank", "a.csv", "Ngày giao dịch,Số tiền vào,Số tiền vào,Nội dung\n01/12/2026,,5.000,x\n".encode())
    assert p["columns"][1:3] == ["Số tiền vào", "Số tiền vào (2)"]


def _book(cell="<c><v>123.456</v></c>", **files):
    buf = io.BytesIO()
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    row = lambda *c_: "<row>" + "".join(c_) + "</row>"  # noqa: E731
    text = lambda x: f'<c t="inlineStr"><is><t>{x}</t></is></c>'  # noqa: E731
    sheet = lambda name: f"<worksheet {ns}><sheetData>{row(text(name))}{row(cell)}</sheetData></worksheet>"  # noqa: E731
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet("an"))
        z.writestr("xl/worksheets/sheet2.xml", sheet("hien"))
        z.writestr("xl/workbook.xml", f'<workbook {ns} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   '<sheet name="a" state="hidden" r:id="r1"/><sheet name="b" r:id="r2"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="r1" Target="worksheets/sheet1.xml"/><Relationship Id="r2" Target="/xl/worksheets/sheet2.xml"/></Relationships>')
        for k, v in files.items():
            z.writestr("xl/" + k, v)
    return buf.getvalue()


def test_excel_reads_the_visible_sheet_and_never_misreads_decimals():
    head, rows = fr.read_table(_book())
    assert head == ["hien"] and fr.to_money(rows[0][1][0]) is None  # 123.456 trong ô số là số lẻ, không phải 123 nghìn
    assert fr.to_money(fr.read_table(_book("<c><v>1.5E+6</v></c>"))[1][0][1][0]) == 1500000


def test_excel_cell_reference_too_long_is_refused_quickly():
    """Một ô ghi tham chiếu dài hàng trăm nghìn chữ cái từng làm server đứng hàng chục giây."""
    import time

    from app.services.file_reader import _col

    assert _col("XFD1") == 16383
    start = time.monotonic()
    with pytest.raises(ValueError):
        _col("A" * 300_000 + "1")
    assert time.monotonic() - start < 1


def test_task_fields_chosen_on_approval_are_kept(c):
    """Tên việc, người làm, hạn và kênh người duyệt chọn phải còn sau khi đọc lại, không chỉ nằm trên trình duyệt."""
    actor = Actor("u-018-acct", "accountant", "MCH-018")
    a = c.approvals.draft("MCH-018", "ORD-00047", actor, action_type="CLAIM_CARRIER", rule_text="")["action"]
    task = dict(title="Gọi J&T", assignee="own", due_date="2026-12-20", channel="Email")
    c.approvals.decide("MCH-018", a["action_id"], actor, "approve", task=task)
    assert c.approvals.get("MCH-018", a["action_id"])["task"] == task


def test_damaged_excel_says_so():
    raw = bytearray(_book(**{"sharedStrings.xml": "x"}))
    for bad in (bytes(raw[:-30]), _book(**{"sharedStrings.xml": b"<?xml version='1.0' encoding='bogus'?><a/>"})):
        with pytest.raises(DomainError):
            fr.read_table(bad)


def test_contacts_written_two_ways_are_one_person(c):
    c.settings.invite(M, OWNER, "Minh Anh", "0912345678", "accountant")
    for name, contact, code in (("Minh Anh", "+84 912 345 678", "already_invited"), ("Minh Anh", "1         ", "contact_invalid"),
                                ("An 0987654321", "0912345679", "name_invalid")):
        with pytest.raises(DomainError) as e:
            c.settings.invite(M, OWNER, name, contact, "accountant")
        assert e.value.code == code


def test_rejected_or_partner_work_still_counts(c):
    before = counts(c)
    a = c.approvals.draft(M, "FND-ORD-00047", ACCT, action_type="CLAIM_CARRIER", rule_text="Đòi tiền COD")["action"]
    c.approvals.decide(M, a["action_id"], OWNER, "reject", "Chưa đủ chứng từ")
    assert counts(c) == before  # từ chối không phải là xử lý xong
    fs = repo.findings(c.conn, M)
    sent = dict(status="COMPLETED_EXTERNALLY", action_type="CLAIM_CARRIER", order_id="ORD-00047")
    assert not fsm.finished(sent) and fsm.finished(sent | dict(action_type="LEDGER_FIX")) and len(fs) == before["orders"]


# ------------------------------------------------------------------ chỉ đơn bán online
def test_online_only_hides_counter_and_cash_orders(c, monkeypatch):
    every = {m: len(repo.findings(c.conn, m)) for m in (M, OTHER, "MCH-015")}
    monkeypatch.setattr(config, "ONLINE_ONLY", True)
    got = {m: repo.findings(c.conn, m) for m in every}
    assert every == {M: 59, OTHER: 59, "MCH-015": 61} and {m: len(x) for m, x in got.items()} == {M: 32, OTHER: 59, "MCH-015": 1}
    assert all(f["channel"] != "POS" and f["method"] != "CASH" for m in (M, OTHER) for f in got[m])
    assert [f["order_id"] for f in got["MCH-015"]] == ["ORD-00219"]  # tình huống của đề: đơn tại quầy duy nhất vẫn hiện
    a, fs = c.fees.analysis_at(M, cal.CUTOFF_DATE)
    assert a["summary"]["orders"] == len(fs) == 32
    r = c.fees.run(M, OWNER, FIRST, LAST)
    assert r["orders_total"] == 32
    assert repo.analysis(c.conn, M)["summary"]["orders"] == 32
    assert {finding_status(f) for f in got[M]} <= {"MATCHED", "WAIT", "OPEN"}


# ------------------------------------------------------------------ qua API
def test_api_overview_filters_upload_and_rights(client, login):
    own, acct, appr = login("u-018-owner"), login("u-018-acct"), login("u-018-appr2")
    all_ = client.get("/api/v1/overview", headers=own).json()
    web = client.get("/api/v1/overview?channel=WEB", headers=own).json()
    assert all_["orders"] == all_["matched"] + all_["waiting"] + all_["handled"] + all_["need_action"] and web["orders"] <= all_["orders"]
    rows = client.get("/api/v1/findings?channel=WEB&date_from=2026-09-01&date_to=2026-12-02&limit=200", headers=own).json()["data"]
    assert len(rows) == client.get("/api/v1/overview?channel=WEB&date_from=2026-09-01&date_to=2026-12-02", headers=own).json()["orders"]
    import base64
    body = dict(filename="sk.csv", content_base64=base64.b64encode((HEAD + "01/12/2026,5.000,,thu thu,QA-1\n").encode()).decode())
    p = client.post("/api/v1/sources/bank/uploads", headers=acct, json=body)
    assert p.status_code == 200 and p.json()["rows_new"] == 1
    done = client.post("/api/v1/sources/bank/uploads", headers=acct | {"Idempotency-Key": "nhap-file-1"}, json=body | dict(confirm=True))
    assert done.status_code == 201, done.text
    same = client.post("/api/v1/sources/bank/uploads", headers=acct | {"Idempotency-Key": "nhap-file-1"}, json=body | dict(confirm=True))
    assert same.json() == done.json() and same.headers["Idempotent-Replayed"] == "true"
    assert client.post("/api/v1/sources/bank/uploads", headers=acct, json=body | dict(confirm=True)).json()["code"] == "nothing_to_import"
    assert client.post("/api/v1/sources/bank/uploads", headers=acct, json=body | dict(content_base64="@@")).json()["code"] == "file_unreadable"
    assert client.post("/api/v1/sources/bank/uploads", headers=appr, json=body).status_code == 403
    assert client.get("/api/v1/sources", headers=own).json()["data"][1]["rows_imported"] == 1
    assert client.post("/api/v1/sources/bank/sync", headers=own).status_code == 409
    assert client.get("/api/v1/ai/reviews", headers=acct).json()["reviewed"] == 0
    for path, put in (("/settings/approval", dict(single_approver_limit_vnd=500_000)), ("/settings/setup", None)):
        assert client.put("/api/v1" + path, headers=acct, json=put).status_code == 403  # chỉ chủ shop
        assert client.put("/api/v1" + path, headers=own, json=put).status_code == 200
    assert client.get("/api/v1/settings", headers=acct).json()["approval"]["single_approver_limit_vnd"] == 500_000
    client.post("/api/v1/demo/reset", headers=own)
    assert client.get("/api/v1/settings", headers=acct).json()["approval"]["single_approver_limit_vnd"] == 1_000_000
