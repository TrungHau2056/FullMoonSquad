"""Analyze: chỉ số theo merchant và theo kênh. Tách doanh thu bán hàng khỏi khoản có không phải doanh thu."""
from __future__ import annotations

from collections import defaultdict

from .routing import PRIORITY_ORDER


def _ageing_bucket(f: dict) -> str | None:
    if f["open_exposure_vnd"] <= 0 or not f["is_exception"]:
        return None
    if f["root_cause_code"] == "CHARGEBACK":
        return "tranh chấp thẻ, không tính ngày trễ"
    if not f["expected_payout_date"]:
        return "không có ngày kỳ vọng"
    d = f["days_overdue"]
    if d <= 3:
        return "0–3 ngày"
    if d <= 7:
        return "4–7 ngày"
    if d <= 14:
        return "8–14 ngày"
    return ">14 ngày"


def _count_issues(findings: list[dict]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for f in findings:
        for i in f.get("data_issues", []):
            out[i] += 1
    return out


def merchant_summary(findings: list[dict], non_revenue: list[dict], batch_checks: list[dict]) -> dict:
    money = [f for f in findings if f["contractual_net_vnd"] is not None]
    exc = [f for f in findings if f["is_exception"]]
    ageing: dict[str, dict] = defaultdict(lambda: {"orders": 0, "shortage_vnd": 0})
    for f in findings:
        b = _ageing_bucket(f)
        if b:
            ageing[b]["orders"] += 1
            ageing[b]["shortage_vnd"] += f["open_exposure_vnd"]
    by_code: dict[str, dict] = defaultdict(lambda: {"orders": 0, "exposure_vnd": 0})
    for f in exc:
        by_code[f["root_cause_code"] or "NEEDS_REVIEW"]["orders"] += 1
        by_code[f["root_cause_code"] or "NEEDS_REVIEW"]["exposure_vnd"] += f["open_exposure_vnd"]
    return dict(
        orders=len(findings),
        gmv_vnd=sum(f["gmv_vnd"] for f in findings),
        expected_net_vnd=sum(f["contractual_net_vnd"] for f in money),
        received_vnd=sum(f["received_vnd"] for f in findings),
        in_transit_vnd=sum(f["in_transit_vnd"] for f in findings),
        in_transit_orders=sum(1 for f in findings if f["root_cause_code"] == "IN_TRANSIT"),
        shortage_vnd=sum(f["open_exposure_vnd"] for f in exc if f["open_exposure_vnd"] > 0),
        excess_vnd=sum(f["open_exposure_vnd"] for f in exc if f["open_exposure_vnd"] < 0),
        exceptions=len(exc),
        customer_money_orders=sum(1 for f in exc if f["money_state"] == "CUSTOMER_MONEY"),
        bookkeeping_only=sum(1 for f in exc if f["open_exposure_vnd"] == 0),
        needs_ai=sum(1 for f in exc if f["needs_ai"]),
        matched=sum(1 for f in findings if f["root_cause_code"] == "NONE" and f["money_state"] == "MATCHED"),
        status_counts={k: sum(1 for f in findings if f.get("status") == k)
                       for k in ("MATCHED", "WAIT", "OPEN", "NEEDS_REVIEW", "DATA_MISSING")},
        match_rate=round(sum(1 for f in money if f["root_cause_code"] == "NONE") / len(money), 3) if money else None,
        ageing=dict(ageing), by_code=dict(by_code),
        # Báo có chưa gắn đơn có thể là doanh thu đang chờ liên kết: tách khỏi khoản không phải doanh thu.
        non_revenue_vnd=sum(x["amount_vnd"] for x in non_revenue if x["kind"] != "UNLINKED_TRANSFER" and x["amount_vnd"] > 0),
        non_sales_debit_vnd=sum(x["amount_vnd"] for x in non_revenue if x["amount_vnd"] < 0),
        unlinked_transfer_vnd=sum(x["amount_vnd"] for x in non_revenue if x["kind"] == "UNLINKED_TRANSFER"),
        non_revenue=non_revenue,
        data_issue_counts=dict(sorted(_count_issues(findings).items())),
        batch_issues=[b for b in batch_checks if not (b["lines_match"] and b["bank_match"])],
    )


def overview(findings: list[dict], handled: set[str] = frozenset()) -> dict:
    """Số liệu Tổng quan của một nhóm đơn: cả shop, một kênh, một đối tác hoặc một khoảng ngày.

    handled: đơn người dùng đã xử lý xong, đang chờ dữ liệu nguồn mới xác nhận; không tính vào "cần xử lý"."""
    done = sum(1 for f in findings if f["order_id"] in handled)
    s = merchant_summary(findings, [], [])
    n = s["status_counts"]
    late = [f for f in findings if (f.get("days_overdue") or 0) > 0 and f["open_exposure_vnd"] > 0]
    return dict(orders=s["orders"], matched=n["MATCHED"], waiting=n["WAIT"], handled=done,
                need_action=n["OPEN"] + n["NEEDS_REVIEW"] + n["DATA_MISSING"] - done,
                match_rate=round(n["MATCHED"] / s["orders"], 3) if findings else None, gmv_vnd=s["gmv_vnd"],
                expected_net_vnd=s["expected_net_vnd"], received_vnd=s["received_vnd"], in_transit_vnd=s["in_transit_vnd"],
                missing_vnd=s["shortage_vnd"], overdue_orders=len(late), overdue_vnd=sum(f["open_exposure_vnd"] for f in late),
                by_channel=by_channel(findings))


def by_channel(findings: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for f in findings:
        groups[(f["channel"], f["provider"])].append(f)
    out = []
    for (channel, provider), fs in sorted(groups.items()):
        money = [f for f in fs if f["contractual_net_vnd"] is not None]
        paid_base = sum((f["net_breakdown"] or {}).get("customer_paid", 0) for f in money)
        fees = sum(((f["net_breakdown"] or {}).get("processing_fee", 0) + (f["net_breakdown"] or {}).get("commission", 0)
                    + (f["net_breakdown"] or {}).get("withholding", 0)) for f in money)
        exc = [f for f in fs if f["is_exception"]]
        out.append(dict(
            channel=channel, provider=provider, method=fs[0]["method"], orders=len(fs),
            gmv_vnd=sum(f["gmv_vnd"] for f in fs),
            match_rate=round(sum(1 for f in money if f["root_cause_code"] == "NONE") / len(money), 3) if money else None,
            effective_fee_pct=round(100 * fees / paid_base, 2) if paid_base else None,
            sla_business_days=max((f.get("sla_business_days") or 0) for f in fs),
            exceptions=len(exc),
            overdue_exposure_vnd=sum(f["open_exposure_vnd"] for f in exc if f["open_exposure_vnd"] > 0 and f["days_overdue"] > 0),
            excess_vnd=sum(f["open_exposure_vnd"] for f in exc if f["open_exposure_vnd"] < 0),
            in_transit_vnd=sum(f["in_transit_vnd"] for f in fs),
            order_level_evidence=all(bool(f["evidence_refs"]) for f in fs),
            codes=sorted({f["root_cause_code"] for f in exc if f["root_cause_code"]}),
        ))
    return out


def sort_queue(findings: list[dict]) -> list[dict]:
    """Hàng đợi: tiền của khách (P0) lên đầu, rồi theo |exposure|."""
    return sorted((f for f in findings if f["is_exception"] or f["root_cause_code"] == "IN_TRANSIT"),
                  key=lambda f: (PRIORITY_ORDER.get(f["priority"], 9), -abs(f["open_exposure_vnd"]), f["order_id"]))
