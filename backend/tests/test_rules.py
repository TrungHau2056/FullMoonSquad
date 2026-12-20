"""Số học hợp đồng và ngày payout theo Phụ lục A, kiểm bằng số tính tay trong docs/project-context.md mục 7."""
from datetime import date, datetime

from app.rules import calendar as cal
from app.rules.money import bps


def test_rounding():
    assert bps(931000, 88) == 8193
    assert bps(134000, 150) == 2010
    assert bps(436000, 150) == 6540


def test_holiday_and_weekend():
    assert not cal.is_business_day(date(2026, 9, 2))
    assert not cal.is_business_day(date(2026, 11, 21))


def test_cod_dates_ord_00047():
    exp = cal.expected_payout(datetime(2026, 9, 2, 14, 20), None, 7)
    assert exp == date(2026, 9, 14)
    assert cal.grace_end(exp) == date(2026, 9, 15)
    assert cal.days_overdue(exp) == 79  # đếm từ hạn trả 14/09


def test_cod_dates_ord_02186_in_window():
    exp = cal.expected_payout(datetime(2026, 11, 21, 18, 58), None, 7)
    assert exp == date(2026, 12, 2)
    assert cal.grace_end(exp) == date(2026, 12, 3)
    assert not cal.is_overdue(exp)
    assert cal.recheck_date(exp) == date(2026, 12, 4)


def test_cutoff_hour_rolls_to_next_day():
    assert cal.anchor_day(datetime(2026, 9, 14, 20, 0), 20) == date(2026, 9, 15)
    assert cal.anchor_day(datetime(2026, 9, 14, 19, 59), 20) == date(2026, 9, 14)
