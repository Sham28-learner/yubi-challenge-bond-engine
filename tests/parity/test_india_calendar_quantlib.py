"""Oracle inspection test verifying QuantLib India.NSE calendar coverage (F-013)."""

from datetime import date

import QuantLib as ql

from bondengine.calendars import load_calendar


def test_quantlib_india_nse_coverage_drops_after_2026() -> None:
    ql_cal = ql.India(ql.India.NSE)
    hols_2024 = ql_cal.holidayList(ql.Date(1, 1, 2024), ql.Date(31, 12, 2024))
    hols_2025 = ql_cal.holidayList(ql.Date(1, 1, 2025), ql.Date(31, 12, 2025))
    hols_2026 = ql_cal.holidayList(ql.Date(1, 1, 2026), ql.Date(31, 12, 2026))
    hols_2027 = ql_cal.holidayList(ql.Date(1, 1, 2027), ql.Date(31, 12, 2027))

    assert len(hols_2024) == 21
    assert len(hols_2025) == 15
    assert len(hols_2026) == 20
    # Moving/lunar holidays are not populated beyond 2026 in QuantLib 1.44 (only 3 fixed dates)
    assert len(hols_2027) == 3

    # Our data-driven NSE calendar matches all core fixed national holidays with QuantLib
    our_cal = load_calendar("india_nse")
    for fixed_hol in (
        date(2024, 1, 26),
        date(2024, 8, 15),
        date(2024, 10, 2),
        date(2024, 12, 25),
        date(2025, 8, 15),
        date(2025, 10, 2),
        date(2025, 12, 25),
        date(2026, 1, 26),
        date(2026, 10, 2),
        date(2026, 12, 25),
    ):
        assert fixed_hol in our_cal.holidays
        assert ql_cal.isHoliday(ql.Date(fixed_hol.day, fixed_hol.month, fixed_hol.year))
