"""Hypothesis property tests for schedule invariants (P2.8)."""

from datetime import date
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from bondengine.calendars import BusinessDayConvention, InMemoryCalendar
from bondengine.daycount import DayCountConvention
from bondengine.schedule import generate_schedule
from bondengine.terms import InstrumentType, TermSheet


@given(
    issue_year=st.integers(min_value=2015, max_value=2028),
    issue_month=st.integers(min_value=1, max_value=12),
    issue_day=st.integers(min_value=1, max_value=28),
    tenor_months=st.integers(min_value=6, max_value=60),
    frequency=st.sampled_from([1, 2, 4, 12]),
    day_count=st.sampled_from(list(DayCountConvention)),
    bdc=st.sampled_from(
        [
            BusinessDayConvention.FOLLOWING,
            BusinessDayConvention.MODIFIED_FOLLOWING,
            BusinessDayConvention.PRECEDING,
        ]
    ),
)
def test_schedule_invariants_across_random_fixed_bonds(
    issue_year: int,
    issue_month: int,
    issue_day: int,
    tenor_months: int,
    frequency: int,
    day_count: DayCountConvention,
    bdc: BusinessDayConvention,
) -> None:
    issue = date(issue_year, issue_month, issue_day)
    total_months = (issue_year * 12 + (issue_month - 1)) + tenor_months
    mat_year, mat_month_idx = divmod(total_months, 12)
    maturity = date(mat_year, mat_month_idx + 1, issue_day)

    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=issue,
        maturity_date=maturity,
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.075"),
        frequency=frequency,
        day_count=day_count,
        business_day_convention=bdc,
        calendar="weekend_only",
        settlement_days=1,
        record_date_days=15,
    )
    sched = generate_schedule(ts, calendar=cal)

    assert len(sched.periods) >= 1
    # 1. No cash flow lands on a non-business day
    for p in sched.periods:
        is_bday, _ = cal.is_business_day(p.payment_date)
        assert is_bday is True
        assert p.accrual_start < p.accrual_end
        assert p.day_count_fraction > 0
        assert p.record_date <= p.payment_date
        assert p.ex_date <= p.record_date
        assert p.coupon_amount > Decimal(0)

    # 2. Principal payments sum exactly to face_value
    assert sum(p.principal_payment for p in sched.periods) == Decimal(1000)

    # 3. Strictly deterministic across repeated runs
    assert generate_schedule(ts, calendar=cal) == sched
