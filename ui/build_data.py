"""Build data.js for the demo UI.

Input : ../output/order_results.json, ../output/merchant_measures.json and the official dataset.
Output: data.js (the five demo orders, plus channel totals for their three shops; no buyer names, phones or addresses).
Run   : python3 build_data.py
Note  : the inputs are not in this repo. data.js is already built, so the demo runs without this script.
"""
import csv, json, re, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DS = ROOT / "dataset" / "ai-merchant-revenue-assurance"
SHOPS = ["MCH-018", "MCH-011", "MCH-015"]
DEMO = ["ORD-00047", "ORD-02186", "ORD-00373", "ORD-00219", "ORD-00220"]  # the only orders shown in the app
CUTOFF = dt.date(2026, 12, 2)
HOLIDAYS = {dt.date(2026, 9, 2)}


def read(path):
    return list(csv.DictReader(open(path, encoding="utf-8-sig")))


def group(rows, key):
    out = {}
    for r in rows:
        out.setdefault(r[key], []).append(r)
    return out


def next_bd(d):
    d += dt.timedelta(1)
    while d.weekday() > 4 or d in HOLIDAYS:
        d += dt.timedelta(1)
    return d


def vn(d):
    return d.strftime("%d/%m/%Y") if d else ""


def day(s):
    return dt.date.fromisoformat(s[:10]) if s else None


def n(v):
    return f"{int(v):,}"


results = json.load(open(ROOT / "output" / "order_results.json"))
measures = json.load(open(ROOT / "output" / "merchant_measures.json"))
measures = measures if isinstance(measures, list) else list(measures.values())
orders = {r["order_id"]: r for r in read(DS / "data" / "sales_orders.csv")}
pays = group(read(DS / "data" / "payments.csv"), "order_id")
cods = {r["order_id"]: r for r in read(DS / "data" / "cod_shipments.csv")}
books = {r["order_id"]: r for r in read(DS / "data" / "ar_subledger.csv")}
contracts = {r["contract_id"]: r for r in read(DS / "reference" / "merchant_provider_contracts.csv")}
pay_by_id = {r["payment_id"]: r for r in read(DS / "data" / "payments.csv")}
stl_by_id = {r["settlement_id"]: r for r in read(DS / "data" / "settlements.csv")}
bank_by_id = {r["statement_line_id"]: r for r in read(DS / "data" / "bank_statement.csv")}
ref_by_id = {r["refund_id"]: r for r in read(DS / "data" / "refunds.csv")}
stl_lines = group(read(DS / "data" / "settlement_lines.csv"), "provider_txn_id")
fee_booked = {}
for _g in read(DS / "data" / "gl_journal.csv"):
    if _g["account_code"] == "642" and _g["order_id"]:
        fee_booked[_g["order_id"]] = fee_booked.get(_g["order_id"], 0) + int(_g["debit_vnd"] or 0)


def fee_check(i, plist, calc):
    """Fee by contract (from the calculation), fee the partner actually deducted, fee booked in the ledger (account 642).
    None means the partner has not paid out yet, so nothing was deducted."""
    by_contract = -sum(x[1] for x in calc if x[1] < 0)
    cod = cods.get(i)
    if cod:
        deducted = int(cod["carrier_fee_vnd"]) if cod["remittance_status"] == "remitted" else None
    else:
        lines = [x for p in plist for x in stl_lines.get(p["provider_txn_id"], []) if x["line_type"] != "sale" and int(x["amount_vnd"]) < 0]
        deducted = -sum(int(x["amount_vnd"]) for x in lines) if lines else (0 if plist else None)
    return [by_contract, deducted, fee_booked.get(i, 0)]
first_order = {}
for _o in orders.values():
    first_order[_o["merchant_id"]] = min(first_order.get(_o["merchant_id"], _o["order_time"]), _o["order_time"])

PARTNER = {"JNT": "J&T", "GHN": "GHN", "GHTK": "GHTK", "SHOPEE": "Shopee", "TIKTOK": "TikTok Shop", "VNPAY": "VNPAY",
           "MOMO": "MoMo", "ZALOPAY": "ZaloPay", "ONEPAY": "OnePay", "VIETQR": "VietQR",
           "BANK_TRANSFER": "Chuyển khoản", "CASH": "Tiền mặt"}
SOURCE = {"JNT": "carrier", "GHN": "carrier", "GHTK": "carrier", "SHOPEE": "market", "TIKTOK": "market",
          "BANK_TRANSFER": "bank", "CASH": "oms"}
P0 = {"DUPLICATE_CAPTURE", "CANCEL_NOT_REFUNDED", "CHARGEBACK"}
P2 = {"FEE_NOT_ACCRUED", "STALE_FEE_SCHEDULE", "COMMISSION_NOT_ACCRUED", "REFUND_NOT_SYNCED"}


def contract_for(r, pay):
    """The saved results pick one COD contract per merchant; use the carrier's own contract instead."""
    if r["rail"] != "COD" or not pay:
        return r["contract_id"]
    for c in contracts.values():
        if c["merchant_id"] == r["merchant_id"] and c["rail_code"] == "COD" and c["provider_code"] == pay["provider_code"]:
            return c["contract_id"]
    return r["contract_id"]


def act(i, kind, name, amount, to, note="", msg="", entry=None, later="", msg2=""):
    """entry: drafted journal lines [side, account, name, order, amount]; debits equal credits."""
    out = {"id": i, "kind": kind, "name": name, "amt": int(amount), "to": to, "note": note, "msg": msg}
    if msg2:  # customer message after the refund is done; msg is the one shown while it waits for approval
        out["msg2"] = msg2
    if entry:
        assert sum(x[4] for x in entry if x[0] == "Nợ") == sum(x[4] for x in entry if x[0] == "Có"), name
        out.update(entry=entry, later=later)
    return out


def story(r, o, pay, partner, due, grace):
    """Returns title, one-line summary, reason, proposal and actions. Every number comes from the source records."""
    rc, i = r["root_cause"], r["order_id"]
    exp, net, got = r["open_exposure_vnd"], r["contractual_net_vnd"], r["received_vnd"] or 0
    gross, fee = (int(pay["amount_vnd"]), int(pay["fee_vnd"])) if pay else (0, 0)
    b, today = books.get(i, {}), vn(CUTOFF)
    txn = pay["provider_txn_id"] if pay else ""
    if rc == "COD_NOT_REMITTED":
        c = cods[i]
        cod, ship, when = n(c["cod_amount_vnd"]), c["shipment_id"], vn(day(c["delivered_at"]))
        return (f"{partner} chưa trả tiền COD", f"Giao ngày {when}, hạn trả {vn(due)}",
                f"{partner} giao thành công ngày {when}, thu hộ {cod}. Sau phí phải trả shop {n(net)}, hạn {vn(due)}. Đến {today} chưa nhận được tiền.",
                f"Yêu cầu {partner} trả {n(exp)}.",
                [act("A1", "claim", f"Đề nghị {partner} chuyển tiền COD", exp, partner, f"Vận đơn {ship}",
                     f"Kính gửi {partner},\n\nĐơn {i}, vận đơn {ship}, giao thành công ngày {when}, COD {cod} VND. Số tiền phải trả shop sau phí là {n(net)} VND, hạn {vn(due)}. Đến ngày {today} shop chưa nhận được khoản này.\n\nĐề nghị {partner} kiểm tra và thanh toán, hoặc phản hồi lý do và ngày dự kiến trả.")])
    if rc == "SETTLEMENT_LATE":
        return (f"{partner} thanh toán trễ", f"Khách trả {n(gross)}, hạn về {vn(due)}",
                f"Giao dịch {n(gross)} qua {partner} thành công. Sau phí phải trả shop {n(net)}, hạn {vn(due)}. Đến {today} chưa nhận được tiền.",
                f"Yêu cầu {partner} tra soát {n(exp)}.",
                [act("A1", "claim", f"Yêu cầu {partner} tra soát", exp, partner, f"Giao dịch {txn}",
                     f"Kính gửi {partner},\n\nGiao dịch {txn}, đơn {i}, số tiền {n(gross)} VND, trạng thái thành công. Số tiền phải trả shop sau phí là {n(net)} VND, hạn {vn(due)}. Đến ngày {today} shop chưa nhận được khoản này.\n\nĐề nghị {partner} tra soát và phản hồi ngày thanh toán.")])
    if rc == "FALSE_PAYMENT_SUCCESS":
        return ("Giao dịch lỗi, phần mềm ghi đã thu", f"{partner} ghi không thành công, {n(exp)}",
                f"Phần mềm bán hàng và sổ kế toán ghi đã thu {n(exp)}. {partner} ghi giao dịch không thành công, sao kê không có khoản này. Hàng đã giao.",
                f"Yêu cầu {partner} tra soát. Nếu khách chưa bị trừ tiền thì liên hệ khách thanh toán lại.",
                [act("A1", "claim", f"Yêu cầu {partner} tra soát", exp, partner, f"Giao dịch {txn}",
                     f"Kính gửi {partner},\n\nGiao dịch {txn}, đơn {i}, số tiền {n(exp)} VND. Phần mềm của shop ghi đã thu, hệ thống {partner} ghi không thành công và shop chưa nhận được tiền.\n\nĐề nghị {partner} tra soát và xác nhận khách đã bị trừ tiền hay chưa.")])
    if rc == "SHIPPING_OMITTED":
        return (f"{partner} trả thiếu phí ship", f"Phải nhận {n(net)}, thực nhận {n(got)}",
                f"Khách thanh toán {n(gross)}, gồm {n(exp)} phí ship. Sau phí phải nhận {n(net)}, {partner} trả {n(got)}. Số thiếu bằng phí ship.",
                f"Yêu cầu {partner} trả bổ sung {n(exp)}.",
                [act("A1", "claim", f"Yêu cầu {partner} trả bổ sung", exp, partner, f"Giao dịch {txn}",
                     f"Kính gửi {partner},\n\nGiao dịch {txn}, đơn {i}, số tiền {n(gross)} VND, gồm {n(exp)} VND phí ship. Phí dịch vụ {n(fee)} VND, số tiền phải trả shop là {n(net)} VND. Shop thực nhận {n(got)} VND, thiếu {n(exp)} VND.\n\nĐề nghị {partner} kiểm tra và thanh toán bổ sung.")])
    if rc == "PARTIAL_PAYMENT":
        total = int(o["customer_payable_vnd"])
        return ("Khách thanh toán thiếu", f"Đơn {n(total)}, đã trả {n(gross)}",
                f"Đơn {n(total)} đã giao. Khách chuyển khoản {n(gross)}, còn nợ {n(exp)}.",
                f"Nhắc khách thanh toán {n(exp)}.",
                [act("A1", "claim", "Nhắc khách thanh toán", exp, "Khách hàng", "",
                     f"Shop chào anh/chị, đơn {i} tổng {n(total)} VND, shop đã nhận {n(gross)} VND, còn thiếu {n(exp)} VND. Anh/chị chuyển khoản phần còn lại với nội dung {i}. Nếu đã chuyển, anh/chị gửi shop ảnh giao dịch để kiểm tra. Cảm ơn anh/chị.")])
    if rc == "PAYOUT_NETTING":
        real, plan = o["delivered_at"][11:16] + " " + vn(day(o["delivered_at"])), o["promise_deliver_by"][11:16] + " " + vn(day(o["promise_deliver_by"]))
        return (f"{partner} trừ phạt sai", f"Phạt giao trễ {n(exp)}, đơn giao đúng hạn",
                f"{partner} trừ {n(exp)} phạt giao trễ. Hạn giao {plan}, giao thành công {real}.",
                f"Khiếu nại, đề nghị hoàn {n(exp)}.",
                [act("A1", "claim", f"Khiếu nại {partner}", exp, partner, "",
                     f"Kính gửi {partner},\n\nĐơn {i} bị trừ {n(exp)} VND phạt giao trễ. Hạn giao là {plan}, đơn giao thành công lúc {real}.\n\nĐề nghị {partner} kiểm tra và hoàn lại {n(exp)} VND.")])
    if rc == "DUPLICATE_CAPTURE":
        return ("Khách bị trừ tiền 2 lần", f"2 giao dịch {n(gross)} cho cùng một đơn",
                f"Đơn có 2 giao dịch thành công, mỗi giao dịch {n(gross)}, tiền đều đã về shop. Sau phí, shop thu thừa {n(-exp)}. Chưa có bản ghi hoàn tiền.",
                f"Hoàn khách {n(gross)}, gồm cả {n(gross + exp)} phí {partner} đã trừ.",
                [act("A1", "refund", "Hoàn tiền cho khách", gross, "Khách hàng", f"Qua {partner}, giao dịch thứ 2",
                     f"Shop chào anh/chị, đơn {i} ghi nhận 2 giao dịch {n(gross)} VND. Shop đang kiểm tra giao dịch trùng và sẽ báo lại anh/chị.",
                     msg2=f"Shop chào anh/chị, shop đã hoàn {n(gross)} VND cho giao dịch trùng của đơn {i} qua {partner}. Thời gian tiền về tài khoản tùy theo ngân hàng của anh/chị. Shop xin lỗi vì sự bất tiện."),
                 act("A2", "book", "Ghi sổ khoản phải trả khách", -exp, "Sổ kế toán",
                     entry=[["Nợ", "112", "Tiền gửi ngân hàng", i, -exp], ["Có", "3387", "Tiền thừa chưa phân loại", i, -exp]],
                     later=f"Khi hoàn khách xong, ghi tiếp: Nợ 3387: {n(-exp)}; Nợ 642: {n(gross + exp)}; Có 112: {n(gross)}.")])
    if rc == "CANCEL_NOT_REFUNDED":
        gone = vn(day(o["cancelled_at"]))
        return ("Đơn hủy chưa hoàn tiền", f"Hủy ngày {gone}, khách đã trả {n(gross)}",
                f"Khách thanh toán {n(gross)}, đơn hủy ngày {gone}. Tiền đã về shop, chưa có bản ghi hoàn tiền. Sổ kế toán vẫn ghi doanh thu.",
                f"Hoàn khách {n(gross)} và giảm doanh thu trong sổ kế toán.",
                [act("A1", "refund", "Hoàn tiền cho khách", gross, "Khách hàng", f"Qua {partner}, giao dịch {txn}",
                     f"Shop chào anh/chị, đơn {i} đã hủy ngày {gone}. Shop đang hoàn {n(gross)} VND qua {partner} và sẽ báo khi hoàn tiền xong."),
                 act("A2", "book", "Giảm doanh thu đơn hủy", b["invoice_ar_vnd"], "Sổ kế toán")])
    if rc == "CHARGEBACK":
        line = r["evidence"]["bank_lines"][-1]
        return ("Khách khiếu nại giao dịch thẻ", f"Ngân hàng trừ {n(exp)}",
                f"Shop đã nhận {n(net)}. Sau khi khách khiếu nại, tài khoản bị trừ {n(exp)}, gồm {n(gross)} tiền đơn và {n(exp - gross)} phí xử lý.",
                f"Gửi {partner} hóa đơn và chứng từ giao hàng.",
                [act("A1", "claim", "Phản hồi khiếu nại thẻ", exp, partner, f"Dòng sao kê {line}",
                     f"Kính gửi {partner},\n\nTài khoản shop bị trừ {n(exp)} VND (dòng sao kê {line}) do khách khiếu nại giao dịch {txn}, đơn {i}.\n\nShop gửi kèm hóa đơn và chứng từ giao hàng. Đề nghị {partner} xem xét lại và thông báo nếu cần bổ sung hồ sơ.")])
    if rc == "ORDER_MAPPING_ERROR":
        return ("Thanh toán gắn sai đơn", "178,000 của ORD-00220 gắn vào ORD-00219",
                "Mã giao dịch POS00000174 của VietQR thuộc ORD-00220, phần mềm bán hàng gắn vào ORD-00219. Sổ kế toán ghi ORD-00219 đã trả, ORD-00220 còn nợ. Tiền đã về đủ.",
                "Gắn lại 178,000 cho ORD-00220 và kiểm tra thanh toán của ORD-00219. Không thu lại tiền khách của ORD-00220.",
                [act("A1", "link", "Gắn thanh toán về ORD-00220", 178000, "Phần mềm bán hàng", "Mã VietQR POS00000174"),
                 act("A2", "book", "Sửa công nợ ORD-00219, ORD-00220", 178000, "Sổ kế toán",
                     entry=[["Nợ", "131", "Phải thu khách hàng", "ORD-00219", 178000], ["Có", "131", "Phải thu khách hàng", "ORD-00220", 178000]])])
    if rc == "TRANSFER_UNMATCHED":
        line = r["evidence"]["bank_lines"][0]
        return ("Chuyển khoản không có mã đơn", f"Đã nhận {n(got)}, chưa gắn đơn",
                f"Tài khoản nhận {n(got)}, nội dung chuyển khoản không có mã đơn. Số tiền và thời gian khớp với đơn này. Sổ kế toán vẫn ghi khách còn nợ.",
                "Kiểm tra và gắn vào đơn. Không thu lại tiền khách.",
                [act("A1", "link", "Gắn thanh toán vào đơn", got, "Phần mềm bán hàng", f"Dòng sao kê {line}"),
                 act("A2", "book", "Xóa công nợ của khách", b["open_ar_vnd"], "Sổ kế toán")])
    if rc == "CASH_DRAWER_SHORT":
        d = vn(day(o["order_time"]))
        return ("Thiếu tiền mặt cuối ngày", f"Kiểm két ngày {d}",
                f"Tiền mặt ngày {d} thiếu {n(exp)} so với máy bán hàng. Khoản thiếu tạm gắn vào đơn tiền mặt lớn nhất trong ngày, chưa xác định đơn bị sai.",
                "Kiểm tra lại với thu ngân trong ca.",
                [act("A1", "claim", "Kiểm tra với thu ngân", exp, "Cửa hàng", "",
                     f"Tiền mặt ngày {d} thiếu {n(exp)} VND so với máy bán hàng. Bạn kiểm tra lại các khoản chi chưa ghi và tiền thối trong ca, rồi báo lại kế toán.")])
    if rc == "REFUND_NOT_SYNCED":
        return ("Hoàn tiền chưa ghi sổ", f"{partner} đã hoàn khách {n(b['invoice_ar_vnd'])}",
                f"{partner} đã hoàn khách {n(b['invoice_ar_vnd'])} và trừ vào tiền trả shop. Sổ kế toán vẫn ghi doanh thu.",
                "Giảm doanh thu trong sổ kế toán.",
                [act("A1", "book", "Ghi sổ khoản hoàn tiền", b["invoice_ar_vnd"], "Sổ kế toán", f"Mã hoàn tiền {r['evidence']['refunds'][0]}")])
    diff = int(b["open_ar_vnd"])
    if rc == "STALE_FEE_SCHEDULE":
        return ("Sổ kế toán dùng biểu phí cũ", f"Phí {partner} ghi thiếu {n(diff)}",
                f"{partner} trừ phí {n(fee)} theo biểu phí từ 15/10/2026. Sổ kế toán ghi {n(b['fee_booked_vnd'])} theo biểu phí cũ. Tiền đã về đủ.",
                f"Ghi bổ sung {n(diff)} và cập nhật biểu phí.",
                [act("A1", "book", "Ghi bổ sung phí", diff, "Sổ kế toán")])
    what = "hoa hồng" if rc == "COMMISSION_NOT_ACCRUED" else "phí"
    return (f"Chưa ghi sổ {what}", f"{partner} đã trừ {n(diff)}",
            f"{partner} trừ {what} {n(diff)}, đúng hợp đồng. Tiền đã về đủ {n(got)}. Sổ kế toán chưa ghi khoản {what} này.",
            f"Ghi {what} {n(diff)} vào sổ kế toán.",
            [act("A1", "book", f"Ghi sổ {what}", diff, "Sổ kế toán")])


LATE = {"COD_NOT_REMITTED", "SETTLEMENT_LATE"}


def dates(r, o, pay, c, due, partner):
    """Start date, due date and the payment terms. Returned only when the steps give exactly the due date in the results."""
    if not (due and pay and c and int(c["sla_business_days"])):
        return [], ""
    cod = r["rail"] == "COD"
    start = dt.datetime.fromisoformat(o["order_time"] if cod else (pay["completed_at"] or pay["initiated_at"]))
    base = start.date()
    if base.weekday() > 4 or base in HOLIDAYS or start.hour >= int(c["cutoff_hour"]):
        base = next_bd(base)
    end = base
    for _ in range(int(c["sla_business_days"])):
        end = next_bd(end)
    if end != due:
        return [], ""
    out = [["Ngày đặt hàng" if cod else "Ngày thanh toán", start.strftime("%H:%M ") + vn(start.date())], ["Hạn thanh toán", vn(due)]]
    if r["root_cause"] in LATE:
        out.append(["Trễ hạn", f"{(CUTOFF - due).days} ngày"])
    terms = f"{partner} thanh toán trong {c['sla_business_days']} ngày làm việc" + (f", tính từ ngày {vn(base)}" if base != start.date() else "") + "."
    return out, terms


def when(kind, ids):
    """Date of the first record behind a history step, dd/mm/yyyy, or empty."""
    for x in ids:
        rec = {"pay": pay_by_id, "stl": stl_by_id, "bank": bank_by_id, "ref": ref_by_id}[kind].get(x)
        if rec:
            v = {"pay": ("completed_at", "initiated_at"), "stl": ("paid_out_at", "settlement_date"),
                 "bank": ("booking_date", "value_date"), "ref": ("completed_at", "requested_at")}[kind]
            v = rec[v[0]] or rec[v[1]]
            if v:
                return vn(day(v))
    return ""


def chain(r, o, pay, partner):
    """Order -> payment -> payout -> bank -> books. Items: step, source id, ok / missing / wait, date."""
    out = chain_steps(r, o, pay, partner)
    e = r["evidence"]
    for x in out:
        k = x[0]
        d = (vn(day(o["order_time"])) if k == "Đơn hàng" else
             when("pay", e["payments"] or ["PAY-000216"]) if k == "Thanh toán" else
             vn(day(cods[r["order_id"]]["delivered_at"])) if k.endswith("thu hộ") and r["order_id"] in cods else
             when("stl", ["-".join(y.split(" ")[0].split("-")[:2]) for y in x[1].split(" · ")]) if k.endswith("chuyển tiền") else
             when("bank", x[1].split(" · ")) if k == "Ngân hàng" else
             when("ref", e["refunds"]) if k == "Hoàn tiền" else "")
        x.append(d if x[2] == "ok" or k in ("Đơn hàng", "Thanh toán") else "")
    return out


def chain_steps(r, o, pay, partner):
    e, rc, wait = r["evidence"], r["root_cause"], r["root_cause"] == "IN_TRANSIT"
    gap = "wait" if wait else "miss"
    out = [["Đơn hàng", r["order_id"], "ok"]]
    if rc == "ORDER_MAPPING_ERROR":
        return out + [["Thanh toán", "PAY-000216 · mã POS00000174 là của ORD-00220", "miss"],
                      ["VietQR chuyển tiền", "STL-00133-001 · 178,000", "ok"], ["Ngân hàng", "BNK-000715", "ok"],
                      ["Sổ kế toán", "ORD-00219 ghi đã trả, ORD-00220 ghi còn nợ", "miss"]]
    out.append(["Thanh toán", " · ".join(e["payments"]) or "Không có", "miss" if rc in ("FALSE_PAYMENT_SUCCESS", "DUPLICATE_CAPTURE", "PARTIAL_PAYMENT") else "ok"])
    if e.get("cod_shipment"):
        out.append([f"{partner} thu hộ", e["cod_shipment"], "ok"])
    if pay and pay["provider_code"] == "CASH":
        out.append(["Kiểm két", "Thiếu 30,000" if rc == "CASH_DRAWER_SHORT" else "Đủ", "miss" if rc == "CASH_DRAWER_SHORT" else "ok"])
    else:
        if pay and pay["provider_code"] != "BANK_TRANSFER":
            s = sorted({"-".join(x.split("-")[:2]) for x in e["settlement_lines"]})
            out.append([f"{partner} chuyển tiền", " · ".join(s) or ("Chưa đến hạn" if wait else "Chưa có"), "ok" if s else gap])
        bk = e["bank_lines"]
        out.append(["Ngân hàng", " · ".join(bk) or ("Chưa đến hạn" if wait else "Chưa có"), ("miss" if rc == "CHARGEBACK" else "ok") if bk else gap])
    if rc in ("CANCEL_NOT_REFUNDED", "DUPLICATE_CAPTURE"):
        out.append(["Hoàn tiền", "Chưa có", "miss"])
    if e["refunds"]:
        out.append(["Hoàn tiền", " · ".join(e["refunds"]), "ok"])
    if rc in P2 or rc == "TRANSFER_UNMATCHED":
        out.append(["Sổ kế toán", "Chưa ghi đúng", "miss"])
    return out


rows, cells, days = [], {}, {}
for r in results:
    if r["merchant_id"] not in SHOPS:
        continue
    i, rc = r["order_id"], r["root_cause"]
    o = orders[i]
    plist = pays.get(i, [])
    pay = plist[0] if plist else None
    code = pay["provider_code"] if pay else ("VIETQR" if rc == "ORDER_MAPPING_ERROR" else "CASH")
    partner = PARTNER[code]
    _st = "ok" if rc == "NONE" else "wait" if rc == "IN_TRANSIT" else "issue"
    days.setdefault(r["merchant_id"], []).append([o["order_time"][:10], _st, partner])  # order date, state, partner: re-run preview and fee-change impact
    due = day(r["expected_payout_date"])
    grace = next_bd(due) if due else None
    exp = r["open_exposure_vnd"]
    if rc == "ORDER_MAPPING_ERROR":
        exp = 0  # no confirmed cash loss, same as the team sheet and the BRD
    state = "ok" if rc == "NONE" else "wait" if rc == "IN_TRANSIT" else "issue"
    ct = contract_for(r, pay)
    c = contracts.get(ct)
    if i not in DEMO:  # other orders only count towards the channel totals, with no order code
        age = (CUTOFF - (due or day(o["order_time"]))).days if state == "issue" else 0
        cust = rc == "PARTIAL_PAYMENT"  # delivered, customer paid only part: the rest is owed by the customer
        key = (r["merchant_id"], r["channel"], SOURCE.get(code, "gateway"), state, (exp > 0) - (exp < 0), age > 60, cust)
        c = cells.setdefault(key, {"shop": key[0], "ch": key[1], "src": key[2], "state": state, "age": 61 if age > 60 else 0, "n": 0, "exp": 0, "got": 0, "net": 0})
        if cust:
            c["cust"] = True
        c["n"], c["exp"], c["got"], c["net"] = c["n"] + 1, c["exp"] + exp, c["got"] + (r["received_vnd"] or 0), c["net"] + (r["contractual_net_vnd"] or 0)
        continue
    row = {"id": i, "shop": r["merchant_id"], "ch": r["channel"], "p": partner, "src": SOURCE.get(code, "gateway"),
           "date": vn(day(o["order_time"])), "net": r["contractual_net_vnd"], "got": r["received_vnd"] or 0,
           "due": vn(due), "state": state, "exp": exp, "rc": rc, "ct": ct or ""}
    if state != "ok":
        row["chain"] = chain(r, o, pay, partner)
        base = []
        if pay and c:
            rate = (int(c["percent_bps"]) + int(c["payment_fee_bps"]) + int(c["commission_bps"])) / 100
            sub = int(o["discount_platform_vnd"] or 0)
            # Rules document: paid = seller basis - subsidy + shipping; entitlement = seller basis + subsidy + shipping
            entitled = int(pay["amount_vnd"]) + 2 * sub
            fee = entitled - r["contractual_net_vnd"]
            cod = r["rail"] == "COD"
            base = [["Tiền hàng, phí ship, trợ giá sàn" if sub else "Tiền thu hộ (COD)" if cod else "Khách thanh toán", entitled]]
            amt = int(pay["amount_vnd"])
            half = lambda x: int(x + 0.5)  # amounts in VND, rounded half up
            pf, fx, sf = half(amt * int(c["percent_bps"]) / 10000), int(c["fixed_fee_vnd"]), half(amt * int(c["payment_fee_bps"]) / 10000)
            if not sub and not int(c["commission_bps"]) and not int(c["withholding_bps"]) and pf + fx + sf == fee:
                rate_txt = (str(int(c["percent_bps"]) / 100).rstrip("0").rstrip(".")).replace(".", ",")
                if pf:
                    base.append([f"Phí {'thu hộ' if cod else 'thanh toán'} {rate_txt}%", -pf])
                if sf:
                    base.append(["Phí cổng thanh toán", -sf])
                if fx:
                    base.append(["Phí cố định mỗi đơn", -fx])
            elif fee:
                base.append(["Tổng phí", -fee])
            base.append([f"{partner} phải trả shop" if partner not in ("Chuyển khoản", "Tiền mặt") else "Số tiền phải nhận", r["contractual_net_vnd"]])
            if not int(c["commission_bps"]) and fee:
                row["rate"] = f"{rate:g}%".replace(".", ",") + (f" + {n(c['fixed_fee_vnd'])}" if int(c["fixed_fee_vnd"]) else "")
        row["calc"] = base
        row["fee3"] = fee_check(i, plist, base)
        row["grace"] = vn(grace)
        row["review"] = vn(next_bd(grace)) if grace else ""
        ref = due or day(o["order_time"])
        row["age"] = max(0, (CUTOFF - ref).days)
    if state == "wait":
        row["title"] = "Tiền đang về"
        row["dates"], row["terms"] = dates(r, o, pay, c, due, partner)
        if row["dates"]:
            row["dates"].append(["Kiểm tra lại", row["review"]])
        row["short"] = f"Hạn {vn(due)}"
        row["why"] = f"{partner} phải trả {n(r['contractual_net_vnd'])}, hạn {vn(due)}. Chỉ tính quá hạn sau ngày {vn(grace)}."
        row["todo"] = f"Theo dõi, kiểm tra lại ngày {row['review']}."
    if state == "issue":
        row["dates"], row["terms"] = dates(r, o, pay, c, due, partner)
        row["pr"] = "P0" if rc in P0 else "P2" if rc in P2 else "P1"
        row["title"], row["short"], row["why"], row["todo"], acts = story(r, o, pay, partner, due, grace)
        if i == "ORD-00220":
            row["same"] = "ORD-00219"  # one case, two orders
            acts = []
        row["acts"] = acts
    rows.append(row)

shops = {}
for m in measures:
    if m["merchant_id"] not in SHOPS:
        continue
    shops[m["merchant_id"]] = {
        "name": m["trade_name"], "from": vn(day(first_order[m["merchant_id"]])), "type": "Hộ kinh doanh" if m["business_type"] == "household" else "Công ty", "bank": m["bank"],
        "other": m["bank_credits"],
        "ch": {k: {"fee": v["effective_fee_rate"], "days": v["avg_settlement_bd"], "ded": v["contract_deductions_vnd"], "gmv": v["gmv_vnd"]} for k, v in m["by_channel"].items()}}

# fee schedules for the settings screen: the contract in force at the cut-off, plus the date of the last change
PNAME = {"VIETQR": "VietQR", "MOMO": "MoMo", "ZALOPAY": "ZaloPay", "VNPAY": "VNPAY", "BANK_TRANSFER": "Chuyển khoản", "CASH": "Tiền mặt",
         "GHN": "GHN", "GHTK": "GHTK", "JNT": "J&T", "SHOPEE": "Shopee", "TIKTOK": "TikTok Shop"}
GROUP = {"ESCROW": "Sàn", "COD": "Giao hàng thu hộ", "QR_GATEWAY": "Thanh toán online", "EWALLET": "Thanh toán online", "VIETQR": "Thanh toán online",
         "CARD": "Thanh toán online", "TRANSFER": "Ngân hàng", "CASH": "Ngân hàng"}
def pct(b):
    return f"{int(b) / 100:g}".replace(".", ",") + "%"
def fee_rows(mid):
    rows_ = []
    for c in contracts.values():
        if c["merchant_id"] != mid or (c["effective_to"] and c["effective_to"] < "2026-12-02"):
            continue
        name = PNAME.get(c["provider_code"], c["provider_code"])
        if c["method_code"] == "CARD":
            name = "Thẻ nội địa" if c["rail_code"] == "CARD_DOM" else "Thẻ quốc tế"
        parts = []
        if int(c["percent_bps"]): parts.append(f"Phí {pct(c['percent_bps'])}")
        if int(c["fixed_fee_vnd"]): parts.append(f"{int(c['fixed_fee_vnd']):,} VND/đơn")
        if int(c["commission_bps"]): parts.append(f"Hoa hồng {pct(c['commission_bps'])}")
        if int(c["payment_fee_bps"]): parts.append(f"Phí thanh toán {pct(c['payment_fee_bps'])}")
        if int(c["withholding_bps"]): parts.append(f"Khấu trừ {pct(c['withholding_bps'])}")
        sla = int(c["sla_business_days"])
        pay = "Nhận ngay" if c["method_code"] == "CASH" else "Về trong ngày" if sla == 0 else f"Về sau {sla} ngày làm việc"
        if c["method_code"] != "CASH" and int(c["cutoff_hour"]) < 24:
            pay += f", chốt {int(c['cutoff_hour'])}:00"
        prev = [x for x in contracts.values() if x["merchant_id"] == mid and x["rail_code"] == c["rail_code"] and x["provider_code"] == c["provider_code"] and x["effective_to"] and x["effective_to"] < c["effective_from"]]
        rows_.append({"g": GROUP.get(c["method_code"], "Khác"), "p": name, "fee": ", ".join(parts) or "Không mất phí", "pay": pay,
                      "chg": f"Đổi từ {vn(dt.date.fromisoformat(c['effective_from']))}, trước đó {pct(prev[-1]['percent_bps'])}" if prev else "", "id": c["contract_id"]})
        if prev:  # fee history: old and new rate, start date, contract ids
            rows_[-1]["hist"] = {"old": f"Phí {pct(prev[-1]['percent_bps'])}", "new": ", ".join(parts), "from": c["effective_from"], "ct": c["contract_id"], "prev": prev[-1]["contract_id"]}
    order = ["Sàn", "Giao hàng thu hộ", "Thanh toán online", "Ngân hàng", "Khác"]
    return sorted(rows_, key=lambda r: (order.index(r["g"]), r["p"]))
for k in shops:
    shops[k]["fees"] = fee_rows(k)

for k in days:
    days[k].sort()
out = {"cutoff": vn(CUTOFF), "shops": {k: shops[k] for k in SHOPS}, "orders": rows, "cells": list(cells.values()), "days": days}


def with_unit(x):
    """Every amount written in a sentence carries its unit: 418,460 VND."""
    if isinstance(x, str):
        return re.sub(r"(?<![\d,.-])\d{1,3}(?:,\d{3})+(?![\d,]*\d)(?! VND)", lambda m: m.group() + " VND", x)
    if isinstance(x, dict):
        return {k: with_unit(v) for k, v in x.items()}
    return [with_unit(v) for v in x] if isinstance(x, list) else x


out = with_unit(out)
(HERE / "data.js").write_text("// Generated by build_data.py. Do not edit by hand.\nwindow.DATA = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
print(len(rows), "orders,", sum(c["n"] for c in cells.values()), "more in channel totals")
