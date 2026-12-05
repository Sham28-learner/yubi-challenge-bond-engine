"""Hypothesis property tests for day counts and business-day adjusters (P1.5)."""

from datetime import date, timedelta
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from bondengine.calendars import (
    BusinessDayConvention,
    InMemoryCalendar,
    adjust_date,
)
from bondengine.daycount import DayCountConvention, year_fraction

NON_ICMA_CONVENTIONS = [
    DayCountConvention.THIRTY_360_US,
    DayCountConvention.THIRTY_E_360,
    DayCountConvention.THIRTY_E_360_ISDA,
    DayCountConvention.ACT_360,
    DayCountConvention.ACT_365F,
    DayCountConvention.ACT_ACT_ISDA,
]

ADDITIVE_CONVENTIONS = [
    DayCountConvention.ACT_360,
    DayCountConvention.ACT_365F,
    DayCountConvention.ACT_ACT_ISDA,
]

_DATES = st.dates(min_value=date(1990, 1, 1), max_value=date(2040, 12, 31))


@given(d1=_DATES, d2=_DATES, conv=st.sampled_from(NON_ICMA_CONVENTIONS))
def test_non_icma_returns_exact_non_negative_fraction(
    d1: date, d2: date, conv: DayCountConvention
) -> None:
    start, end = min(d1, d2), max(d1, d2)
    res = year_fraction(start, end, conv)
    assert type(res) is Fraction
    assert res >= Fraction(0, 1)


@given(
    start=_DATES,
    offset1=st.integers(min_value=0, max_value=1000),
    offset2=st.integers(min_value=0, max_value=1000),
    conv=st.sampled_from(ADDITIVE_CONVENTIONS),
)
def test_actual_daycount_exact_fraction_additivity(
    start: date, offset1: int, offset2: int, conv: DayCountConvention
) -> None:
    mid = start + timedelta(days=offset1)
    end = mid + timedelta(days=offset2)
    left = year_fraction(start, mid, conv)
    right = year_fraction(mid, end, conv)
    whole = year_fraction(start, end, conv)
    assert left + right == whole


@given(
    ref_start=st.dates(min_value=date(2000, 1, 1), max_value=date(2035, 1, 1)),
    period_days=st.integers(min_value=30, max_value=366),
    off1=st.integers(min_value=0, max_value=366),
    off2=st.integers(min_value=0, max_value=366),
)
def test_icma_exact_additivity_within_reference_period(
    ref_start: date, period_days: int, off1: int, off2: int
) -> None:
    ref_end = ref_start + timedelta(days=period_days)
    a, b = sorted((min(off1, period_days), min(off2, period_days)))
    d1 = ref_start + timedelta(days=a)
    d2 = ref_start + timedelta(days=b)
    f1 = year_fraction(
        ref_start, d1, "ACT/ACT ICMA", ref_start=ref_start, ref_end=ref_end, frequency=2
    )
    f2 = year_fraction(
        d1, d2, "ACT/ACT ICMA", ref_start=ref_start, ref_end=ref_end, frequency=2
    )
    f_total = year_fraction(
        ref_start, d2, "ACT/ACT ICMA", ref_start=ref_start, ref_end=ref_end, frequency=2
    )
    assert f1 + f2 == f_total


@given(
    d=_DATES,
    conv=st.sampled_from(
        [
            BusinessDayConvention.FOLLOWING,
            BusinessDayConvention.MODIFIED_FOLLOWING,
            BusinessDayConvention.PRECEDING,
        ]
    ),
)
def test_adjusted_date_is_business_day_and_idempotent(
    d: date, conv: BusinessDayConvention
) -> None:
    cal = InMemoryCalendar(name="weekend_only")
    adj1, _ = adjust_date(d, conv, cal)
    is_bday, _ = cal.is_business_day(adj1)
    assert is_bday is True
    adj2, _ = adjust_date(adj1, conv, cal)
    assert adj2 == adj1
