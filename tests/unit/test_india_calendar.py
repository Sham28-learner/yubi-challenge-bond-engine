"""Unit tests for the India NSE holiday calendar data file (P1.4)."""

from datetime import date

from bondengine.calendars import adjust_date, load_calendar


def test_load_india_nse_calendar_metadata_and_years() -> None:
    cal = load_calendar("india_nse")
    assert cal.name == "india_nse"
    assert cal.verified is True
    assert "NSE" in cal.source
    assert cal.covered_years == frozenset({2024, 2025, 2026})


def test_india_nse_known_holidays_across_2024_to_2026() -> None:
    cal = load_calendar("india_nse")
    for hol in (
        date(2024, 1, 26),  # Republic Day
        date(2024, 10, 2),  # Gandhi Jayanti
        date(2025, 8, 15),  # Independence Day
        date(2025, 12, 25),  # Christmas
        date(2026, 4, 3),  # Good Friday
        date(2026, 12, 25),  # Christmas
    ):
        is_bday, warn = cal.is_business_day(hol)
        assert is_bday is False
        assert warn is None


def test_india_nse_adjustment_and_missing_year_warning() -> None:
    cal = load_calendar("india_nse")
    # 2026-04-03 is Good Friday -> Following moves to Monday 2026-04-06
    adj, warnings = adjust_date(date(2026, 4, 3), "Following", cal)
    assert adj == date(2026, 4, 6)
    assert warnings == []

    # 2027 is outside covered_years -> emits W_CALENDAR_YEAR_MISSING
    _, warn_2027 = cal.is_business_day(date(2027, 1, 26))
    assert warn_2027 is not None
    assert warn_2027.code == "W_CALENDAR_YEAR_MISSING"
