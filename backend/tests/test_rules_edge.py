"""Edge case của rule engine (Phụ lục A, BRD 8.2, BRD 14) dựng bằng dữ liệu tối thiểu, không qua API."""
import csv
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from app import config, db
from app.ingest import loader
from app.ingest.pii import init_vault
from app.rules import calendar as cal
from app.rules.channels import MIN_ORDERS_FOR_CHANGE, recommend
from app.rules.evaluate import evaluate_merchant
from app.rules.money import contractual_net

M = "MCH-900"


def _order(oid, ref, **kw):
    o = dict(order_id=oid, merchant_id=M, channel="POS", method="CARD", provider="ONEPAY", fulfillment="NONE",
             order_time="2026-10-05T10:00", gmv_vnd=500000, discount_merchant_vnd=0, platform_subsidy_vnd=0,
             shipping_fee_customer_vnd=0, shipping_fee_merchant_vnd=0, order_status="COMPLETED",
             payment_status_reported="SUCCESS", channel_order_ref=ref)
    return o | kw


def _pay(pid, oid, ref, txn, amount=500000, **kw):
    p = dict(payment_id=pid, merchant_id=M, order_id=oid, provider="ONEPAY", provider_txn_id=txn,
             provider_order_ref=ref, status="CAPTURED", amount_vnd=amount, captured_at="2026-10-05T10:01",
             card_rail="domestic")
    return p | kw


def _contract(cid, rail="domestic", bps=100, **kw):
    c = dict(contract_id=cid, merchant_id=M, provider="ONEPAY", method="CARD", rail=rail, percent_bps=bps,
             fixed_fee_vnd=0, commission_bps=0, withholding_bps=0, cutoff_hour=22, sla_business_days=2,
             effective_from="2026-01-01", effective_to="")
    return c | kw


def _line(lid, sid, txn, ref, net, fee=5000):
    return dict(line_id=lid, settlement_id=sid, merchant_id=M, provider_txn_id=txn, channel_order_ref=ref,
                gross_vnd=net + fee, fee_vnd=fee, net_vnd=net, line_type="SALE", line_status="PAID")


def _data(orders, payments, contracts=None, lines=(), settlements=(), bank=(), gl=()):
    return dict(merchants=[dict(merchant_id=M, trade_name="Test", business_type="company", bank_name="X",
                                owner_account="ACC-900")],
                sales_orders=list(orders), payments=list(payments), refunds=[], cod_shipments=[],
                merchant_provider_contracts=list(contracts or [_contract("CTR-1")]), settlements=list(settlements),
                settlement_lines=list(lines), bank_statement=list(bank), gl_journal=list(gl), ops_tickets=[])


def _by_order(data, cutoff=cal.CUTOFF_DATE):
    return {f["order_id"]: f for f in evaluate_merchant(data, cutoff)["findings"]}


def _paid(sid, net, ref_e2e):
    return (dict(settlement_id=sid, merchant_id=M, provider="ONEPAY", payout_date="2026-10-07", total_vnd=net,
                 bank_reference=ref_e2e, status="PAID"),
            dict(bank_line_id=f"BNK-{sid}", merchant_id=M, value_date="2026-10-07", amount_vnd=net,
                 end_to_end_id=ref_e2e, txn_type="PAYOUT", counterparty_account="ACC-ONEPAY", description=""))


# ------------------------------------------------------------------ ghép theo khóa
def test_empty_reference_never_matches():
    """Lỗi cũ: mã rỗng được đưa vào chỉ mục, payment có provider_order_ref rỗng bị gán sang đơn có mã rỗng."""
    orders = [_order("ORD-A", ""), _order("ORD-B", "POS-B", order_time="2026-10-05T09:00")]
    pays = [_pay("PAY-B", "ORD-B", "", "TXN-B")]
    f = _by_order(_data(orders, pays))
    assert f["ORD-A"]["root_cause_code"] != "ORDER_MAPPING_ERROR"
    assert "PAY-B" not in f["ORD-A"]["evidence_refs"]
    assert "PAY-B" in f["ORD-B"]["evidence_refs"]


def test_ambiguous_provider_ref_goes_to_review():
    """BRD 8.2: mã provider xác định nhiều đơn → NEEDS_REVIEW, không tự chọn (trước đây âm thầm dùng order_id)."""
    orders = [_order("ORD-A", "DUP-REF"), _order("ORD-B", "DUP-REF")]
    f = _by_order(_data(orders, [_pay("PAY-A", "ORD-A", "DUP-REF", "TXN-A")]))["ORD-A"]
    assert f["root_cause_code"] is None and f["money_state"] == "NEEDS_INVESTIGATION"
    assert f["extra"]["error"] == "ambiguous_provider_ref" and "ambiguous_provider_ref" in f["data_issues"]
    assert f["open_exposure_vnd"] == 0


def test_wallet_money_is_not_a_shortage():
    """Ví điện tử đã ghi trả nhưng ngân hàng chưa nhận: nhắc rút, không tính thiếu. Ví chưa ghi trả và quá hạn thì vẫn phải hỏi."""
    kw = dict(provider="MOMO", method="EWALLET")
    ct = [_contract("CTR-1", rail="", **kw)]
    order, pay = _order("ORD-A", "REF-A", **kw), _pay("PAY-A", "ORD-A", "REF-A", "TXN-A", provider="MOMO", card_rail="")
    paid = _paid("STL-A", 495000, "E2E-A")[0] | dict(provider="MOMO")
    f = _by_order(_data([order], [pay], ct, [_line("L1", "STL-A", "TXN-A", "REF-A", 495000)], [paid]))["ORD-A"]
    assert f["extra"].get("in_wallet") and f["root_cause_code"] == "IN_TRANSIT" and f["open_exposure_vnd"] == 0
    assert not f["is_exception"]
    f = _by_order(_data([order], [pay], ct))["ORD-A"]
    assert f["root_cause_code"] == "SETTLEMENT_LATE" and f["open_exposure_vnd"] == 495000


# ------------------------------------------------------------------ hợp đồng và rail
def test_contract_without_effective_date_is_not_applied():
    """Lỗi cũ: effective_from rỗng ("" <= ngày) bị coi là luôn hiệu lực."""
    d = _data([_order("ORD-A", "R-A")], [_pay("PAY-A", "ORD-A", "R-A", "TXN-A")],
              contracts=[_contract("CTR-1", effective_from="")])
    f = _by_order(d)["ORD-A"]
    assert f["contract_id"] is None and f["contractual_net_vnd"] is None
    assert f["extra"]["error"] == "missing_contract_effective_date"
    assert "missing_contract_effective_date" in f["data_issues"]


def test_missing_contract_error_code():
    d = _data([_order("ORD-A", "R-A")], [_pay("PAY-A", "ORD-A", "R-A", "TXN-A")],
              contracts=[_contract("CTR-1", effective_from="2026-11-01")])
    f = _by_order(d)["ORD-A"]
    assert f["extra"]["error"] == "missing_contract" and f["expected_payout_date"] is None


def test_unsupported_card_rail_when_no_domestic_and_no_fee_match():
    contracts = [_contract("CTR-I", rail="international", bps=250), _contract("CTR-P", rail="premium", bps=300)]
    d = _data([_order("ORD-A", "R-A")], [_pay("PAY-A", "ORD-A", "R-A", "TXN-A", card_rail="amex")],
              contracts=contracts)
    f = _by_order(d)["ORD-A"]
    assert f["contract_id"] is None and f["extra"]["error"] == "unsupported_card_rail"
    assert "unsupported_card_rail" in f["data_issues"]


def test_rail_by_fee_actually_charged_else_domestic():
    contracts = [_contract("CTR-D", bps=100), _contract("CTR-I", rail="international", bps=250)]
    st, bk = _paid("STL-1", 487500, "E2E-1")
    d = _data([_order("ORD-A", "R-A")], [_pay("PAY-A", "ORD-A", "R-A", "TXN-A")], contracts=contracts,
              lines=[_line("STL-1-001", "STL-1", "TXN-A", "R-A", 487500, fee=12500)], settlements=[st], bank=[bk])
    f = _by_order(d)["ORD-A"]
    assert f["contract_id"] == "CTR-I" and f["contractual_net_vnd"] == 487500  # 250 bps khớp phí đã thu
    st, bk = _paid("STL-1", 493000, "E2E-1")
    d["settlement_lines"] = [_line("STL-1-001", "STL-1", "TXN-A", "R-A", 493000, fee=7000)]
    d["settlements"], d["bank_statement"] = [st], [bk]
    f = _by_order(d)["ORD-A"]
    assert f["contract_id"] == "CTR-D"  # 7.000 ₫ không khớp rail nào → nội địa
    assert any("giả định thẻ nội địa" in x for x in f["reasoning"])


def test_marketplace_payment_fee_bps():
    """Phụ lục A: phí xử lý = (percent_bps + payment_fee_bps) × số khách đã trả + fixed; hoa hồng, khấu trừ trên seller basis."""
    nb = contractual_net(gmv=450000, discount_merchant=0, platform_subsidy=20000, shipping_customer=0,
                         shipping_merchant=0, percent_bps=200, fixed_fee=0, commission_bps=600, withholding_bps=150,
                         payment_fee_bps=100)
    assert nb.customer_paid == 430000
    assert nb.processing_fee == 12900  # 300 bps × 430.000
    assert nb.commission == 27000 and nb.withholding == 6750
    assert nb.contractual_net == 450000 + 20000 - 12900 - 27000 - 6750


def test_rounding_half_up_formula():
    nb = contractual_net(gmv=100050, discount_merchant=0, platform_subsidy=0, shipping_customer=0, shipping_merchant=0,
                         percent_bps=50, fixed_fee=0, commission_bps=0, withholding_bps=0)
    assert nb.processing_fee == 500  # 500,25 → 500
    nb = contractual_net(gmv=100100, discount_merchant=0, platform_subsidy=0, shipping_customer=0, shipping_merchant=0,
                         percent_bps=50, fixed_fee=0, commission_bps=0, withholding_bps=0)
    assert nb.processing_fee == 501  # 500,5 → 501 theo (x + 5000) // 10000


# ------------------------------------------------------------------ phân loại
def test_received_more_than_contract_is_not_reported_as_matched():
    """Lỗi cũ: received >= entitled → NONE "khớp", che khoản nhận thừa không giải thích được."""
    st, bk = _paid("STL-1", 499000, "E2E-1")
    d = _data([_order("ORD-A", "R-A")], [_pay("PAY-A", "ORD-A", "R-A", "TXN-A")],
              lines=[_line("STL-1-001", "STL-1", "TXN-A", "R-A", 499000, fee=1000)], settlements=[st], bank=[bk])
    f = _by_order(d)["ORD-A"]  # net hợp đồng 495.000, nhận 499.000
    assert f["root_cause_code"] is None and f["is_exception"] == 1
    assert f["open_exposure_vnd"] == -4000 and f["money_state"] == "NEEDS_INVESTIGATION"


def test_customer_money_not_hidden_behind_mapping_error():
    """P0 luôn đứng đầu: đơn vừa thu trùng vừa có payment gắn nhầm mã phải là DUPLICATE_CAPTURE (P0)."""
    orders = [_order("ORD-A", "R-A"), _order("ORD-B", "R-B")]
    pays = [_pay("PAY-1", "ORD-A", "R-A", "TXN-1"), _pay("PAY-2", "ORD-A", "R-A", "TXN-2"),
            _pay("PAY-3", "ORD-B", "R-A", "TXN-3")]  # PAY-3 ghi ORD-B nhưng mã provider chỉ ORD-A
    f = _by_order(_data(orders, pays))
    assert f["ORD-A"]["root_cause_code"] == "DUPLICATE_CAPTURE" and f["ORD-A"]["priority"] == "P0"
    assert f["ORD-B"]["root_cause_code"] == "ORDER_MAPPING_ERROR"


def test_in_transit_never_counted_as_loss():
    d = _data([_order("ORD-A", "R-A")], [_pay("PAY-A", "ORD-A", "R-A", "TXN-A", captured_at="2026-12-02T21:59")])
    f = _by_order(d)["ORD-A"]
    assert f["root_cause_code"] == "IN_TRANSIT" and f["open_exposure_vnd"] == 0 and f["is_exception"] == 0
    assert f["expected_payout_date"] == "2026-12-04"


def test_no_payout_date_flagged():
    d = _data([_order("ORD-A", "R-A", payment_status_reported="PENDING")],
              [_pay("PAY-A", "ORD-A", "R-A", "TXN-A", status="FAILED", captured_at="")])
    f = _by_order(d)["ORD-A"]
    assert f["expected_payout_date"] is None and "no_payout_date" in f["data_issues"] and f["is_exception"] == 0


# ------------------------------------------------------------------ lịch (Phụ lục A)
def test_calendar_boundaries():
    # đúng giờ cutoff là "tại hoặc sau" → ngày làm việc kế tiếp; thứ Sáu sau cutoff → thứ Hai
    assert cal.anchor_day(datetime(2026, 9, 14, 22, 0), 22) == date(2026, 9, 15)
    assert cal.anchor_day(datetime(2026, 9, 18, 22, 30), 22) == date(2026, 9, 21)
    # 01/09 sau cutoff → bỏ qua 02/09 (nghỉ) → 03/09
    assert cal.anchor_day(datetime(2026, 9, 1, 23, 0), 22) == date(2026, 9, 3)
    assert cal.add_business_days(date(2026, 9, 1), 1) == date(2026, 9, 3)
    # SLA 0 ngày: payout ngay ngày mốc
    assert cal.expected_payout(datetime(2026, 11, 3, 10, 0), None, 0) == date(2026, 11, 3)
    # ân hạn: ngày chốt = hết ân hạn thì CHƯA quá hạn; sau 1 ngày mới quá hạn
    assert not cal.is_overdue(date(2026, 12, 1), cutoff=date(2026, 12, 2))
    assert cal.is_overdue(date(2026, 11, 30), cutoff=date(2026, 12, 2))
    assert cal.days_overdue(date(2026, 11, 30), cutoff=date(2026, 12, 2)) == 2  # đếm từ hạn trả
    assert cal.days_overdue(date(2026, 12, 1), cutoff=date(2026, 12, 2)) == 0  # còn trong ân hạn
    # ân hạn qua cuối tuần: dự kiến thứ Sáu 27/11 → ân hạn thứ Hai 30/11
    assert cal.grace_end(date(2026, 11, 27)) == date(2026, 11, 30)


# ------------------------------------------------------------------ đề xuất kênh
def test_channel_change_needs_minimum_sample():
    ch = dict(channel="WEB", provider="JNT", method="COD", orders=3, gmv_vnd=1_000_000, overdue_exposure_vnd=400_000,
              exceptions=1, codes=["COD_NOT_REMITTED"])
    m = dict(merchant_id=M, trade_name="Test")
    assert recommend(m, [ch])["channels"][0]["decision"] == "KEEP"
    big = ch | dict(orders=MIN_ORDERS_FOR_CHANGE)
    assert recommend(m, [big])["channels"][0]["decision"] == "CHANGE"


def _ch(provider, method, channel="WEB", orders=5, overdue=0, codes=()):
    return dict(channel=channel, provider=provider, method=method, orders=orders, gmv_vnd=1_000_000,
                overdue_exposure_vnd=overdue, exceptions=len(codes), codes=list(codes))


def _advice_of(*chs):
    return {a["channel"]: a for a in recommend(dict(merchant_id=M, trade_name="Test"), list(chs))["advice"]}


def test_channel_advice_follows_the_numbers():
    """Lời khuyên mỗi kênh phải đổi theo số liệu, không phải câu viết sẵn."""
    few = _advice_of(_ch("JNT", "COD", overdue=360_000, codes=["COD_NOT_REMITTED"]), _ch("MOMO", "EWALLET"))["WEB"]
    assert few["decision"] == "ADD" and few["headline"] == "Giữ cách thu tiền hiện tại, thử thêm QR trả trước"
    assert "36% doanh thu qua J&T (5 đơn)" in few["reason"] and "chưa đủ cơ sở để đổi" in few["reason"]
    assert few["vpbank_product"] == "MerchantQR"
    many = _advice_of(_ch("JNT", "COD", orders=MIN_ORDERS_FOR_CHANGE, overdue=360_000, codes=["COD_NOT_REMITTED"]))["WEB"]
    assert many["decision"] == "CHANGE" and many["headline"].startswith("Xem xét thay J&T") and "chưa đủ cơ sở" not in many["reason"]
    calm = _advice_of(_ch("ONEPAY", "CARD", "POS"), _ch("CASH", "CASH", "POS"))["POS"]
    assert (calm["decision"], calm["headline"], calm["reason"]) == ("KEEP", "Giữ nguyên", "Không có đơn cần xử lý.")
    dup = _advice_of(_ch("VNPAY", "QR_GATEWAY", codes=["DUPLICATE_CAPTURE"]))["WEB"]
    assert "chặn thanh toán trùng" in dup["headline"] and dup["vpbank_product"] == "EcomPay"


def test_marketplace_advice_never_suggests_another_gateway():
    a = _advice_of(_ch("SHOPEE", "ESCROW", "SHOPEE", orders=50, overdue=900_000, codes=["SETTLEMENT_LATE"]))["SHOPEE"]
    assert a["headline"] == "Giữ nguyên" and a["vpbank_product"] is None and "không đổi được cổng" in a["reason"]


# ------------------------------------------------------------------ nạp dữ liệu
def test_duplicate_source_row_is_dropped_and_flagged(tmp_path):
    """BRD 14 "dòng nguồn trùng": payment lặp không được biến thành thu trùng giả."""
    src = tmp_path / "data"
    shutil.copytree(config.DATA_DIR, src)
    with open(src / "payments.csv", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    dup = next(r for r in rows if r[0] == "PAY-F1102")
    with open(src / "payments.csv", "a", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerow(dup)
    conn = db.connect(tmp_path / "store.db")
    vault = init_vault(tmp_path / "vault.db")
    report = loader.load_csv_dir(src, conn, vault)
    assert report["payments"] == len(rows) - 1  # bản sao bị bỏ
    issues = db.rows(conn, "SELECT * FROM ingest_issues")
    assert issues == [dict(source_table="payments", record_id="PAY-F1102", merchant_id="MCH-011",
                           code="duplicate_source_row", detail="dòng lặp y hệt, đã bỏ bản sao")]
    f = _by_order_scope(conn, "MCH-011")["ORD-F1102"]
    assert f["root_cause_code"] == "NONE"
    conn.close()
    vault.close()


def _by_order_scope(conn, mid):
    data = db.MerchantScope(conn, mid).load_all()
    return {f["order_id"]: f for f in evaluate_merchant(data)["findings"]}


def test_missing_source_file_error_code(tmp_path):
    src = tmp_path / "data"
    shutil.copytree(config.DATA_DIR, src)
    (src / "refunds.csv").unlink()
    conn = sqlite3.connect(tmp_path / "s.db")
    try:
        loader.load_csv_dir(src, conn, init_vault(tmp_path / "v.db"))
        raise AssertionError("phải lỗi")
    except FileNotFoundError as e:
        assert str(e).startswith("missing_source_data")
    finally:
        conn.close()
    assert Path(src).exists()
