"""Lịch làm việc theo Phụ lục A.

- Ngày làm việc: thứ Hai đến thứ Sáu, trừ 02/09/2026.
- Ngày chốt: hết ngày 02/12/2026 (23:59:59, giờ Việt Nam).
- Mốc giao dịch tại hoặc sau cutoff_hour, hoặc rơi vào ngày nghỉ, dời sang ngày làm việc kế tiếp.
- Quá hạn khi ngày chốt muộn hơn ngày payout dự kiến + 1 ngày làm việc ân hạn.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

HOLIDAYS: frozenset[date] = frozenset({date(2026, 9, 2)})
FIRST_DATE = date(2026, 9, 1)  # ngày đầu của kỳ dữ liệu
CUTOFF_DATE = date(2026, 12, 2)
GRACE_BUSINESS_DAYS = 1


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def next_business_day(d: date) -> date:
    d += timedelta(days=1)
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def add_business_days(d: date, n: int) -> date:
    for _ in range(n):
        d = next_business_day(d)
    return d


def anchor_day(ts: datetime, cutoff_hour: int | None) -> date:
    """Ngày bắt đầu đếm SLA: dời sang ngày làm việc kế tiếp nếu là ngày nghỉ hoặc sau cutoff."""
    d = ts.date()
    if not is_business_day(d) or (cutoff_hour is not None and ts.hour >= cutoff_hour):
        d = next_business_day(d)
    return d


def expected_payout(ts: datetime, cutoff_hour: int | None, sla_business_days: int) -> date:
    return add_business_days(anchor_day(ts, cutoff_hour), sla_business_days)


def grace_end(expected: date) -> date:
    return add_business_days(expected, GRACE_BUSINESS_DAYS)


def is_overdue(expected: date, cutoff: date = CUTOFF_DATE) -> bool:
    return cutoff > grace_end(expected)


def days_overdue(expected: date, cutoff: date = CUTOFF_DATE) -> int:
    """Số ngày lịch tính từ hạn trả tới ngày chốt. Còn trong ân hạn thì chưa gọi là trễ, trả 0."""
    return (cutoff - expected).days if is_overdue(expected, cutoff) else 0


def recheck_date(expected: date) -> date:
    """Ngày nên kiểm lại nếu tiền chưa về: ngày làm việc sau ngày ân hạn."""
    return next_business_day(grace_end(expected))
