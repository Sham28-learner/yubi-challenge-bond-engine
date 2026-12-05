"""Unit tests for business-day adjusters (P1.2)."""

from datetime import date

import pytest

from bondengine.calendars.adjusters import (
    BusinessDayConvention,
    InMemoryCalendar,
    adjust_date,
)
from bondengine.errors import BondEngineError


def test_weekday_not_holiday_is_unchanged() -> None:
    cal = InMemoryCalendar(name="test", holidays=frozenset(), covered_years=frozenset({2024}))
    d = date(2024, 6, 12)  # Wednesday
    adjusted, warnings = adjust_date(d, "Following", cal)
    assert adjusted == d
    assert warnings == []


def test_following_skips_weekend_and_holiday() -> None:
    # 2024-06-15 is Saturday, 2024-06-16 is Sunday, 2024-06-17 is Monday holiday
    cal = InMemoryCalendar(
        name="test",
        holidays=frozenset({date(2024, 6, 17)}),
        covered_years=frozenset({2024}),
    )
    adjusted, warnings = adjust_date(date(2024, 6, 15), "Following", cal)
    assert adjusted == date(2024, 6, 18)
    assert warnings == []


def test_preceding_moves_backward_past_weekend_and_holiday() -> None:
    # 2024-06-14 is Friday holiday, 2024-06-15 is Saturday, 2024-06-16 is Sunday
    cal = InMemoryCalendar(
        name="test",
        holidays=frozenset({date(2024, 6, 14)}),
        covered_years=frozenset({2024}),
    )
    adjusted, warnings = adjust_date(date(2024, 6, 16), "Preceding", cal)
    assert adjusted == date(2024, 6, 13)
    assert warnings == []


def test_modified_following_stays_in_month_when_possible() -> None:
    # 2024-06-15 is Saturday -> Monday 2024-06-17 is still in June
    cal = InMemoryCalendar(name="test", holidays=frozenset(), covered_years=frozenset({2024}))
    adjusted, warnings = adjust_date(date(2024, 6, 15), "Modified Following", cal)
    assert adjusted == date(2024, 6, 17)
    assert warnings == []


def test_modified_following_falls_back_to_preceding_at_month_end() -> None:
    # 2024-08-31 is Saturday; Following would be 2024-09-02 (next month), so Preceding -> 2024-08-30
    cal = InMemoryCalendar(name="test", holidays=frozenset(), covered_years=frozenset({2024}))
    adjusted, warnings = adjust_date(date(2024, 8, 31), "Modified Following", cal)
    assert adjusted == date(2024, 8, 30)
    assert warnings == []


def test_unadjusted_leaves_weekend_and_holiday_unchanged() -> None:
    d = date(2024, 8, 31)  # Saturday
    cal = InMemoryCalendar(name="test", holidays=frozenset({d}), covered_years=frozenset({2024}))
    adjusted, warnings = adjust_date(d, BusinessDayConvention.UNADJUSTED, cal)
    assert adjusted == d
    assert warnings == []


def test_missing_calendar_year_emits_warning_never_silent() -> None:
    cal = InMemoryCalendar(name="test", holidays=frozenset(), covered_years=frozenset({2024}))
    adjusted, warnings = adjust_date(date(2028, 1, 1), "Following", cal)  # Saturday in 2028
    assert adjusted == date(2028, 1, 3)  # Monday
    assert len(warnings) == 1
    assert warnings[0].code == "W_CALENDAR_YEAR_MISSING"
    assert warnings[0].details == {"calendar": "test", "year": 2028}


def test_unknown_business_day_convention_raises_error() -> None:
    cal = InMemoryCalendar(name="test", holidays=frozenset(), covered_years=frozenset({2024}))
    with pytest.raises(BondEngineError) as exc:
        adjust_date(date(2024, 6, 12), "Modified Preceding", cal)
    assert exc.value.code == "E_UNKNOWN_CONVENTION"
