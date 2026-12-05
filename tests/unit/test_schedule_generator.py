"""Unit tests for cash-flow schedule generation (P2.4, P2.5, P2.6, P2.7)."""

from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from bondengine.calendars import InMemoryCalendar
from bondengine.schedule import generate_schedule
from bondengine.terms import (
    AmortizationStep,
    InstrumentType,
    OptionPoint,
    StepCoupon,
    TermSheet,
)


def test_regular_semiannual_schedule_with_icma_and_no_holidays() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.08"),
        frequency=2,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
        settlement_days=1,
        record_date_days=15,
    )
    sched = generate_schedule(ts, calendar=cal)
    assert len(sched.periods) == 4
    for i, p in enumerate(sched.periods, start=1):
        assert p.period_index == i
        assert p.is_stub is False
        assert p.day_count_fraction == Fraction(1, 2)
        assert p.coupon_amount == Decimal(40)
        assert p.record_date <= p.payment_date
        assert p.ex_date <= p.record_date
    assert sum(p.principal_payment for p in sched.periods) == Decimal(1000)
    assert sched.periods[-1].principal_payment == Decimal(1000)
    assert sched.periods[-1].total_cash_flow == Decimal(1040)


def test_eom_schedule_preserves_month_ends_including_leap_feb() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        issue_date=date(2023, 8, 31),
        maturity_date=date(2025, 2, 28),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.06"),
        frequency=2,
        day_count="30/360 US",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
        end_of_month=True,
    )
    sched = generate_schedule(ts, calendar=cal)
    ends = [p.accrual_end for p in sched.periods]
    assert ends == [date(2024, 2, 29), date(2024, 8, 31), date(2025, 2, 28)]
    assert all(not p.is_stub for p in sched.periods)


def test_short_front_stub_and_short_back_stub_with_icma() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        issue_date=date(2024, 3, 15),
        first_coupon_date=date(2024, 7, 15),
        last_coupon_date=date(2025, 7, 15),
        maturity_date=date(2025, 9, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.06"),
        frequency=2,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    sched = generate_schedule(ts, calendar=cal)
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in sched.periods] == [
        (date(2024, 3, 15), date(2024, 7, 15), True),
        (date(2024, 7, 15), date(2025, 1, 15), False),
        (date(2025, 1, 15), date(2025, 7, 15), False),
        (date(2025, 7, 15), date(2025, 9, 15), True),
    ]
    # Short front stub: quasi-coupon [2024-01-15, 2024-07-15] is 182 days; 2024-03-15..2024-07-15 is 122 days
    assert sched.periods[0].day_count_fraction == Fraction(122, 2 * 182)
    # Short back stub: quasi-coupon [2025-07-15, 2026-01-15] is 184 days; 2025-07-15..2025-09-15 is 62 days
    assert sched.periods[-1].day_count_fraction == Fraction(62, 2 * 184)


def test_long_front_stub_splits_into_quasi_coupon_periods_for_icma() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        issue_date=date(2024, 1, 1),
        first_coupon_date=date(2024, 10, 1),  # 9 months > 6-month semi-annual period
        maturity_date=date(2025, 10, 1),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.06"),
        frequency=2,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    sched = generate_schedule(ts, calendar=cal)
    assert sched.periods[0].is_stub is True
    # Quasi periods: [2023-10-01, 2024-04-01] (183 days, 91 days in stub) + [2024-04-01, 2024-10-01] (183 days, full)
    expected_dcf = Fraction(91, 2 * 183) + Fraction(1, 2)
    assert sched.periods[0].day_count_fraction == expected_dcf


def test_zero_coupon_schedule_has_single_redemption_flow() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.ZERO,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2025, 1, 15),
        face_value=Decimal(100),
        frequency=0,
        day_count="ACT/365F",
        business_day_convention="Following",
        calendar="weekend_only",
    )
    sched = generate_schedule(ts, calendar=cal)
    assert len(sched.periods) == 1
    p = sched.periods[0]
    assert p.coupon_amount == Decimal(0)
    assert p.principal_payment == Decimal(100)
    assert p.total_cash_flow == Decimal(100)


def test_holiday_adjustment_and_missing_year_warnings_propagated() -> None:
    # 2026-04-03 is Good Friday in india_nse -> Following moves to 2026-04-06
    # 2027 is outside india_nse covered_years -> emits W_CALENDAR_YEAR_MISSING
    ts = TermSheet(
        issue_date=date(2025, 10, 3),
        maturity_date=date(2027, 4, 3),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.07"),
        frequency=2,
        day_count="ACT/365F",
        business_day_convention="Following",
        calendar="india_nse",
    )
    sched = generate_schedule(ts)
    assert sched.periods[0].payment_date == date(2026, 4, 6)
    assert sched.periods[0].holiday_adjusted is True
    assert any(w.code == "W_CALENDAR_YEAR_MISSING" for w in sched.warnings)


def test_step_coupon_amortizing_and_option_schedules() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.AMORTIZING,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.08"),
        amortization_schedule=[
            AmortizationStep(payment_date=date(2025, 1, 15), principal_amount=Decimal(400)),
            AmortizationStep(payment_date=date(2026, 1, 15), principal_amount=Decimal(600)),
        ],
        call_schedule=[OptionPoint(option_date=date(2025, 1, 15), price=Decimal(101))],
        put_schedule=[OptionPoint(option_date=date(2025, 6, 15), price=Decimal(99))],
        frequency=1,
        day_count="30/360 US",
        business_day_convention="Following",
        calendar="weekend_only",
    )
    sched = generate_schedule(ts, calendar=cal)
    assert len(sched.periods) == 2
    assert sched.periods[0].principal_outstanding == Decimal(1000)
    assert sched.periods[0].coupon_amount == Decimal(80)
    assert sched.periods[0].principal_payment == Decimal(400)
    assert sched.periods[0].total_cash_flow == Decimal(480)

    assert sched.periods[1].principal_outstanding == Decimal(600)
    assert sched.periods[1].coupon_amount == Decimal(48)
    assert sched.periods[1].principal_payment == Decimal(600)
    assert sched.periods[1].total_cash_flow == Decimal(648)

    assert len(sched.call_events) == 1
    assert sched.call_events[0].price == Decimal(101)
    assert len(sched.put_events) == 1
    assert sched.put_events[0].adjusted_date == date(2025, 6, 16)  # 2025-06-15 is Sunday

    # Step-up coupon bond check
    step_ts = TermSheet(
        instrument_type=InstrumentType.STEP,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        step_schedule=[
            StepCoupon(effective_date=date(2024, 1, 15), coupon_rate=Decimal("0.06")),
            StepCoupon(effective_date=date(2025, 1, 15), coupon_rate=Decimal("0.08")),
        ],
        frequency=1,
        day_count="30/360 US",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    step_sched = generate_schedule(step_ts, calendar=cal)
    assert [p.coupon_rate for p in step_sched.periods] == [Decimal("0.06"), Decimal("0.08")]
    assert [p.coupon_amount for p in step_sched.periods] == [Decimal(60), Decimal(80)]
    assert pytest.approx(float(sum(p.principal_payment for p in step_sched.periods))) == 1000.0
