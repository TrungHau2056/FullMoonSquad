"""LLM giả lập tất định (adapter cho port LLMProvider).

Chỉ đọc đúng payload mà AI gateway gửi (giống một LLM thật), trả JSON theo schema của agent.
Dùng để prototype chạy không cần khóa API và để test lặp lại được.
Thay bằng adapter thật (Bedrock, Claude API...) trong adapters/llm/ mà không sửa gateway hay validator.
"""
from __future__ import annotations

import json
import re
from datetime import date


def _v(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " ₫"


def _d(iso: str | None) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else "—"


class MockLLM:
    name = "mock"
    model = "mock-deterministic-v1"

    def complete(self, *, agent: str, system: str, payload: dict, temperature: float) -> str:
        out = {"investigator": investigator, "advisor_note": advisor_note}.get(agent, advisor)(payload)
        return json.dumps(out, ensure_ascii=False)

    def converse(self, *, system: str, messages: list[dict], tools: list[dict], on_text=None) -> dict:
        out = chat(messages, {t["name"] for t in tools})
        if on_text:
            for piece in re.findall(r"\S+\s*", out["text"]):
                on_text(piece)
        return out


# ---------------------------------------------------------------- Investigator
def investigator(p: dict) -> dict:
    r = p["RULE_OUTPUT"]
    code = r["root_cause_code"]
    mid, oid = r["merchant_id"], r["order_id"]
    pays = p.get("payments", [])
    lines = p.get("settlement_lines", [])
    banks = p.get("bank_statement", [])
    orders = {o["order_id"]: o for o in p.get("sales_orders", [])}
    base = dict(order_id=oid, merchant_id=mid, secondary_causes=[], proposed_link=None, notes="")

    if code == "ORDER_MAPPING_ERROR":
        mapping = r["extra"].get("mapping", [])
        pid, claimed, actual = mapping[0]
        pay = next(x for x in pays if x["payment_id"] == pid)
        ref = (pay["provider_order_ref"] or "").strip()
        line = next((ln for ln in lines if (ln["provider_txn_id"] or "").strip() == pay["provider_txn_id"]), None)
        bank = banks[0] if banks else None
        refs = [pid, pay["provider_txn_id"]] + ([line["line_id"]] if line else []) + ([bank["bank_line_id"]] if bank else [])
        support = [f"{pid} có provider_order_ref {ref}, trùng channel_order_ref của {actual} ({actual} cùng merchant)."]
        if line:
            support.append(f"{line['line_id']} ghép {actual} qua mã cổng, net {_v(line['net_vnd'])}.")
        if bank:
            support.append(f"{bank['bank_line_id']} xác nhận tiền về {_v(bank['amount_vnd'])}.")
        other_order = claimed if oid == actual else actual
        has_own = any(x["order_id"] == other_order and x["payment_id"] != pid for x in pays)
        hyps = [dict(code="ORDER_MAPPING_ERROR", supporting=support, against=[]),
                dict(code="TRANSFER_UNMATCHED", supporting=[],
                     against=[f"Tiền đã gắn qua mã tham chiếu {ref}, không phải báo có trôi nổi."])]
        secondary = []
        if not has_own:
            secondary.append("FALSE_PAYMENT_SUCCESS")
            hyps.append(dict(code="FALSE_PAYMENT_SUCCESS",
                             supporting=[f"Chưa thấy thanh toán độc lập nào cho {claimed} trong dữ liệu được cung cấp."],
                             against=["Cần kiểm log POS trước khi kết luận khách chưa trả."]))
        amt = [line["net_vnd"]] if line else []
        return base | dict(
            status="PROPOSED", root_cause_code="ORDER_MAPPING_ERROR", confidence="high", evidence_refs=refs,
            hypotheses=hyps, secondary_causes=secondary,
            next_record_to_check=f"Thanh toán độc lập của {claimed} (log POS, sao kê cùng ngày)",
            proposed_link=dict(record_id=pid, from_order=claimed, to_order=actual),
            amounts_cited_vnd=amt, dates_cited=[],
            summary=(f"{pid} gắn nhầm vào {claimed}; mã cổng {ref} chỉ {actual}. Đề xuất gắn lại vào {actual} "
                     f"và rà {claimed} trước khi ghi nhận thiếu tiền."),
            notes="Bản thân lỗi gắn mã không chứng minh thiếu tiền.")

    if code == "TRANSFER_UNMATCHED":
        cands = r["extra"].get("candidates", [])
        pay = pays[0] if pays else {}
        if len(cands) == 1:
            b = next(x for x in banks if x["bank_line_id"] == cands[0])
            return base | dict(
                status="PROPOSED", root_cause_code="TRANSFER_UNMATCHED", confidence="medium",
                evidence_refs=[oid, pay.get("payment_id", oid), b["bank_line_id"]],
                hypotheses=[dict(code="TRANSFER_UNMATCHED",
                                 supporting=[f"{b['bank_line_id']} cùng số tiền {_v(b['amount_vnd'])}, ngày {_d(b['value_date'])}, "
                                             f"không có end_to_end_id.", "Không có báo có nào khác cùng số tiền trong cửa sổ ghép."],
                                 against=["Không có mã tham chiếu nên không loại trừ được trùng hợp số tiền."])],
                next_record_to_check=f"Xác nhận người chuyển của {b['bank_line_id']} với chủ shop",
                proposed_link=dict(record_id=b["bank_line_id"], from_order=None, to_order=oid),
                amounts_cited_vnd=[b["amount_vnd"]], dates_cited=[b["value_date"]],
                summary=f"Đề xuất gắn {b['bank_line_id']} vào {oid}; cần người xác nhận vì ghép theo số tiền và ngày.")
        return base | dict(
            status="NEEDS_REVIEW", root_cause_code="TRANSFER_UNMATCHED", confidence="low", evidence_refs=[oid] + cands,
            hypotheses=[dict(code="TRANSFER_UNMATCHED", supporting=[f"{len(cands)} báo có cùng số tiền"], against=[])],
            next_record_to_check="Hỏi chủ shop nội dung chuyển khoản", summary="Nhiều ứng viên, không đủ căn cứ chọn.")

    if code == "FALSE_PAYMENT_SUCCESS":
        pay = pays[0] if pays else None
        o = orders.get(oid, {})
        refs = [oid] + ([pay["payment_id"]] if pay else [])
        return base | dict(
            status="PROPOSED", root_cause_code="FALSE_PAYMENT_SUCCESS", confidence="medium", evidence_refs=refs,
            hypotheses=[
                dict(code="FALSE_PAYMENT_SUCCESS",
                     supporting=[f"Đơn ghi payment_status_reported = {o.get('payment_status_reported')}",
                                 f"{pay['payment_id']} có trạng thái {pay['status']}" if pay else "Không có payment",
                                 "Không có dòng settlement hay báo có ngân hàng"],
                     against=[]),
                dict(code="SETTLEMENT_LATE", supporting=[],
                     against=["Không có capture thành công nên không có tiền nào để provider chuyển."])],
            next_record_to_check="Log giao dịch trên terminal POS và biên lai in cho khách",
            amounts_cited_vnd=[r["open_exposure_vnd"]], dates_cited=[],
            summary=f"POS báo thành công nhưng giao dịch không được capture; khoản {_v(r['open_exposure_vnd'])} chưa thu được.")

    return base | dict(status="NEEDS_REVIEW", root_cause_code=code or "NONE", confidence="low", evidence_refs=[oid],
                       hypotheses=[dict(code=code or "NONE")], next_record_to_check="Người xem toàn bộ chứng từ",
                       summary="Không đủ căn cứ.")


# ---------------------------------------------------------------- Advisor
def advisor(p: dict) -> dict:
    r = p["RULE_OUTPUT"]
    a = p.get("ACTION") or {}
    shp = (p.get("cod_shipments") or [None])[0]
    code = r["root_cause_code"]
    oid, fid = r["order_id"], r["finding_id"]
    nb = r.get("net_breakdown") or {}
    exp, grace = r.get("expected_payout_date"), r.get("grace_end_date")
    kind = "claim_draft" if a.get("recipient") and a.get("action_type") in ("CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST") \
        else "owner_explanation"
    appr = a.get("required_approvals", 1)
    appr_txt = "1 người duyệt có tên" if appr == 1 else "2 người duyệt có tên khác nhau"
    refs = [x for x in r["evidence_refs"] if not x.startswith("TCK-")][:6]
    partner = (a.get("recipient") or r["provider"] or "").split(" (")[0]
    public = [x for x in refs if x.startswith(("ORD-", "TXN-", "STL-", "CTR-"))]
    amounts: list[int] = []
    dates = [d for d in (exp, grace) if d]

    if code == "COD_NOT_REMITTED":
        cod, fee, net = (shp or {}).get("cod_amount_vnd", nb.get("customer_paid")), nb.get("processing_fee"), r["open_exposure_vnd"]
        amounts = [net, cod, fee]
        day = ((shp or {}).get("delivered_at") or "")[:10]
        track = f", vận đơn {shp['tracking_no']}" if (shp or {}).get("tracking_no") else ""
        sent = f", đã giao ngày {_d(day)}" if day else ""
        if kind == "claim_draft":
            dates += [day] if day else []
            text = (f"Kính gửi {partner},\n\nĐề nghị đối chiếu và chuyển tiền COD "
                    f"cho đơn {oid}{track}{sent}. Số tiền thu hộ {_v(cod)}, phí vận chuyển theo hợp đồng "
                    f"{r['contract_id']} là {_v(fee)}, số cần chuyển {_v(net)}. Hạn chuyển theo hợp đồng {_d(exp)}, "
                    f"ân hạn tới {_d(grace)}. Tới ngày chốt {_d(r['cutoff_date'])} chưa thấy tiền về.\n\n"
                    f"Chứng từ: {', '.join(public)}.")
        else:
            text = (f"Hãng {r['provider']} đã thu hộ {_v(cod)} cho đơn {oid} nhưng chưa chuyển tiền. Sau phí {_v(fee)}, "
                    f"shop cần nhận {_v(net)}, hạn {_d(exp)}, ân hạn {_d(grace)}. Đã quá hạn {r['days_overdue']} ngày. "
                    f"Đề xuất: đề nghị {r['provider']} chuyển tiền, cần {appr_txt}.")
    elif code == "IN_TRANSIT":
        amounts = [r["in_transit_vnd"]]
        dates.append(r["recheck_date"]) if r.get("recheck_date") else None
        text = (f"Đơn {oid}: {_v(r['in_transit_vnd'])} đang về, hạn {_d(exp)}, ân hạn {_d(grace)}. Đây không phải tiền mất. "
                f"Không cần làm gì; nếu tới {_d(r.get('recheck_date'))} tiền chưa về thì hệ thống sẽ kiểm lại.")
    elif code == "DUPLICATE_CAPTURE":
        amounts = [abs(r["open_exposure_vnd"]), r["received_vnd"], r["entitled_net_vnd"], a.get("amount_vnd", 0)]
        text = (f"Khách của đơn {oid} bị thu tiền hai lần. Shop nhận {_v(r['received_vnd'])}, trong khi theo hợp đồng chỉ "
                f"được {_v(r['entitled_net_vnd'])}: đang giữ thừa {_v(abs(r['open_exposure_vnd']))} của khách. "
                + (f"Đề xuất bút toán sửa sổ {_v(a['amount_vnd'])}, cần {appr_txt}." if a.get("action_type") == "LEDGER_FIX" else
                   f"Đề xuất hoàn khách {_v(a.get('amount_vnd', 0))}, cần {appr_txt}. Bút toán sửa sổ là đề xuất riêng, "
                   f"luôn cần 2 người duyệt. Đây là tiền của khách, cần xử lý trước."))
    elif code == "CANCEL_NOT_REFUNDED":
        amounts = [abs(r["open_exposure_vnd"]), a.get("amount_vnd", 0)]
        what = "bút toán sửa sổ" if a.get("action_type") == "LEDGER_FIX" else "hoàn"
        text = (f"Đơn {oid} đã hủy nhưng khách chưa được hoàn tiền. Đề xuất {what} {_v(a.get('amount_vnd', 0))}, "
                f"cần {appr_txt}. Đây là tiền của khách, cần xử lý trước.")
    else:
        amt = abs(r["open_exposure_vnd"]) or a.get("amount_vnd", 0)
        amounts = [amt] if amt else []
        text = (f"Kính gửi {partner},\n\nĐề nghị kiểm tra đơn {oid}, số tiền {_v(amt)}, và phản hồi cho cửa hàng.\n\n"
                f"Chứng từ: {', '.join(public)}." if kind == "claim_draft" else
                f"Đơn {oid} cần xử lý. " + (f"Số tiền liên quan {_v(amt)}. " if amt else "Không lệch tiền. ")
                + f"Đề xuất: {a.get('label', 'xem chứng từ')}, cần {appr_txt}.")
    return dict(finding_id=fid, merchant_id=r["merchant_id"], kind=kind, text=text,
                amounts_cited_vnd=[x for x in amounts if x is not None], dates_cited=dates, evidence_refs=refs,
                recipient=a.get("recipient") if kind == "claim_draft" else None,
                assumptions=[])


def advisor_note(p: dict) -> dict:
    """Tóm tắt kết quả Investigator cho chủ shop, chỉ từ mã, ID và bản ghi có cấu trúc."""
    r, inv = p["RULE_OUTPUT"], p["INVESTIGATION"]
    oid, link = r["order_id"], inv.get("proposed_link") or {}
    bank = next((b for b in p.get("bank_statement", []) if b["bank_line_id"] == link.get("record_id")), None)
    amounts, dates, counter = [], [], r["channel"] == "POS"
    if r["root_cause_code"] == "ORDER_MAPPING_ERROR" and link.get("from_order") and link.get("to_order"):
        a, b = link["from_order"], link["to_order"]
        summary = f"Khoản thanh toán đang gắn vào đơn {a} nhưng có dấu hiệu thuộc đơn {b}. Chưa rõ đơn {a} đã được trả tiền chưa."
        step = (f"Xem nhật ký máy POS để biết khách của đơn {a} đã trả tiền chưa." if counter else
                f"Hỏi cổng thanh toán xem khách của đơn {a} đã trả tiền chưa.")
    elif r["root_cause_code"] == "TRANSFER_UNMATCHED" and bank:
        amounts, dates = [bank["amount_vnd"]], [bank["value_date"]]
        summary = (f"Có {_v(bank['amount_vnd'])} vào ngân hàng ngày {_d(bank['value_date'])}, trùng số tiền với đơn {oid}. "
                   "Khoản này không ghi mã đơn nên chưa chắc là của đơn này.")
        step = "Hỏi khách đã chuyển khoản ngày nào, từ tài khoản nào."
    elif r["root_cause_code"] == "FALSE_PAYMENT_SUCCESS":
        amounts = [r["open_exposure_vnd"]]
        summary = (f"{'Máy POS báo đã thu' if counter else 'Đơn báo đã thanh toán'} {_v(r['open_exposure_vnd'])} nhưng không thấy giao dịch thành công nào. "
                   "Chưa rõ khách đã bị trừ tiền hay chưa.")
        step = "Xem nhật ký máy POS và biên lai của khách." if counter else "Hỏi cổng thanh toán xem giao dịch này có trừ tiền khách không."
    else:
        summary, step = "Chứng từ của đơn này chưa khớp nhau. Chưa đủ căn cứ để biết nguyên nhân.", "Xem lại chứng từ của đơn này."
    return dict(finding_id=r["finding_id"], merchant_id=r["merchant_id"], summary=summary, next_step=step,
                evidence_refs=inv["evidence_refs"] or [oid], amounts_cited_vnd=amounts, dates_cited=dates)


# ---------------------------------------------------------------- Hỏi đáp
def chat(messages: list[dict], tools: set[str]) -> dict:
    """Bước 1 chọn một hàm theo từ khóa, bước 2 viết lại kết quả. Đủ để test luồng, không thay model thật."""
    last = messages[-1]["content"]
    if isinstance(last, list):  # đã có kết quả tra cứu
        r = json.loads(last[0]["content"])
        if r.get("found") and "missing_vnd" in r:
            text = (f"{r['order_id']}: {r['status_label']}. Phải nhận {_v(r['must_receive_vnd'])}, còn thiếu "
                    f"{_v(r['missing_vnd'])}, hạn trả {_d(r['due_date'])}.")
        elif "orders" in r:
            text = f"Có {r['order_count']} đơn, tổng còn thiếu {_v(r['total_missing_vnd'])}.\n" + "\n".join(
                f"- {o['order_id']}: còn thiếu {_v(o['missing_vnd'])}" for o in r["orders"][:5])
        elif "match_rate_pct" in r:
            text = f"Shop có {r['order_count']} đơn, tổng còn thiếu {_v(r['total_missing_vnd'])}."
        else:
            text = r.get("message") or "Hệ thống chưa có dữ liệu này."
        return dict(content=text, text=text, tool_calls=[])
    q = last.split("Câu hỏi:")[-1]
    m = re.search(r"ORD-\d{5}", q.upper()) or re.search(r"ORD-\d{5}", last)
    name, args = ("get_order", {"order_id": m.group(0)}) if m else \
        ("shop_summary", {}) if "tổng quan" in q.lower() else ("search_orders", {"status": "can_xu_ly"})
    if name not in tools:
        text = "Hệ thống chưa có dữ liệu này."
        return dict(content=text, text=text, tool_calls=[])
    call = dict(id="toolu_mock", name=name, input=args)
    return dict(content=[dict(type="tool_use", **call)], text="", tool_calls=[call])
