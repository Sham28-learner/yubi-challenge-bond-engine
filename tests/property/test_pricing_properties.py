"""Hypothesis property tests for pricing round-trip, monotonicity, and par bonds (P3.7, M3)."""

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from bondengine.calendars import InMemoryCalendar
from bondengine.daycount import DayCountConvention
from bondengine.pricing import price_from_yield, yield_to_maturity
from bondengine.terms import InstrumentType, TermSheet


@given(
    coupon_bps=st.integers(min_value=100, max_value=1500),
    yield_bps=st.integers(min_value=-300, max_value=2500),
    tenor_years=st.integers(min_value=1, max_value=10),
    frequency=st.sampled_from([1, 2, 4]),
    day_count=st.sampled_from(list(DayCountConvention)),
    settle_offset_days=st.integers(min_value=0, max_value=300),
)
@settings(max_examples=50, deadline=None)
def test_yield_price_round_trip_and_monotonicity(
    coupon_bps: int,
    yield_bps: int,
    tenor_years: int,
    frequency: int,
    day_count: DayCountConvention,
    settle_offset_days: int,
) -> None:
    issue = date(2024, 1, 15)
    maturity = date(2024 + tenor_years, 1, 15)
    settle = min(issue + timedelta(days=settle_offset_days), maturity - timedelta(days=30))
    coupon = Decimal(coupon_bps) / Decimal(10000)
    y = Decimal(yield_bps) / Decimal(10000)

    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=issue,
        maturity_date=maturity,
        face_value=Decimal(100),
        coupon_rate=coupon,
        frequency=frequency,
        day_count=day_count,
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )

    px = price_from_yield(ts, y, settle, calendar=cal)
    solved = yield_to_maturity(ts, px.clean_price, settle, price_type="clean", calendar=cal)
    assert abs(solved.ytm - y) < Decimal("1e-11")

    # Strict monotonicity: higher yield => lower dirty and clean price
    y_higher = y + Decimal("0.0025")
    px_higher = price_from_yield(ts, y_higher, settle, calendar=cal)
    assert px_higher.dirty_price < px.dirty_price
    assert px_higher.clean_price < px.clean_price


@given(
    coupon_bps=st.integers(min_value=100, max_value=1500),
    tenor_years=st.integers(min_value=1, max_value=10),
    frequency=st.sampled_from([1, 2, 4, 12]),
    day_count=st.sampled_from([DayCountConvention.ACT_ACT_ICMA, DayCountConvention.THIRTY_360_US]),
)
@settings(max_examples=30, deadline=None)
def test_par_bond_prices_at_100_on_issue_date(
    coupon_bps: int,
    tenor_years: int,
    frequency: int,
    day_count: DayCountConvention,
) -> None:
    rate = Decimal(coupon_bps) / Decimal(10000)
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2024 + tenor_years, 1, 15),
        face_value=Decimal(100),
        coupon_rate=rate,
        frequency=frequency,
        day_count=day_count,
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    res = price_from_yield(ts, rate, date(2024, 1, 15), calendar=cal)
    assert abs(res.dirty_price - Decimal(100)) < Decimal("1e-25")
    assert abs(res.clean_price - Decimal(100)) < Decimal("1e-25")
