"""Leap-year, century-year, and month-end edge-case tests (P1.5)."""

from datetime import date
from fractions import Fraction

import pytest
import QuantLib as ql

from bondengine.calendars import InMemoryCalendar, adjust_date
from bondengine.daycount import year_fraction


def test_century_leap_vs_non_leap_act_act_isda() -> None:
    # 2000 is divisible by 400 -> leap year (366 days)
    assert year_fraction(date(2000, 2, 28), date(2000, 3, 1), "ACT/ACT ISDA") == Fraction(2, 366)
    # 2100 is divisible by 100 but not 400 -> non-leap year (365 days)
    assert year_fraction(date(2100, 2, 28), date(2100, 3, 1), "ACT/ACT ISDA") == Fraction(1, 365)


def test_feb28_in_leap_year_is_not_eom_for_30_360() -> None:
    # 2024 is a leap year, so Feb 28 is NOT last day of Feb
    start, end = date(2024, 2, 28), date(2024, 3, 31)
    assert year_fraction(start, end, "30/360 US") == Fraction(33, 360)
    assert year_fraction(start, end, "30E/360") == Fraction(32, 360)
    assert year_fraction(start, end, "30E/360 ISDA") == Fraction(32, 360)

    # Confirm against QuantLib
    assert float(year_fraction(start, end, "30/360 US")) == pytest.approx(
        ql.Thirty360(ql.Thirty360.USA).yearFraction(ql.Date(28, 2, 2024), ql.Date(31, 3, 2024)),
        abs=1e-15,
    )
    assert float(year_fraction(start, end, "30E/360 ISDA")) == pytest.approx(
        ql.Thirty360(ql.Thirty360.ISDA).yearFraction(ql.Date(28, 2, 2024), ql.Date(31, 3, 2024)),
        abs=1e-15,
    )


def test_feb29_to_mar31_across_30_360_variants() -> None:
    start, end = date(2024, 2, 29), date(2024, 3, 31)
    assert year_fraction(start, end, "30/360 US") == Fraction(30, 360)
    assert year_fraction(start, end, "30E/360") == Fraction(31, 360)
    assert year_fraction(start, end, "30E/360 ISDA") == Fraction(30, 360)


def test_act_act_icma_full_leap_feb_period_is_exact_half() -> None:
    ref_s, ref_e = date(2024, 2, 29), date(2024, 8, 29)
    assert year_fraction(
        ref_s, ref_e, "ACT/ACT ICMA", ref_start=ref_s, ref_end=ref_e, frequency=2
    ) == Fraction(1, 2)


def test_modified_following_at_leap_feb_and_year_end() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    # 2020-02-29 is Saturday -> Following is 2020-03-02 (March), so Modified Following -> 2020-02-28
    adj_feb, _ = adjust_date(date(2020, 2, 29), "Modified Following", cal)
    assert adj_feb == date(2020, 2, 28)

    # 2022-12-31 is Saturday -> Following is 2023-01-02 (January), so Modified Following -> 2022-12-30
    adj_dec, _ = adjust_date(date(2022, 12, 31), "Modified Following", cal)
    assert adj_dec == date(2022, 12, 30)
