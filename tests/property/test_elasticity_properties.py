"""Hypothesis property tests for elasticity (P5.6)."""

from datetime import date
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from bondengine.calendars import InMemoryCalendar
from bondengine.elasticity import (
    LogisticDemandModel,
    compute_elasticity,
    solve_revenue_peak_yield,
)
from bondengine.pricing import price_from_yield
from bondengine.terms import InstrumentType, TermSheet


def _bond() -> TermSheet:
    return TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.075"),
        frequency=2,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )


@given(
    y_bps=st.integers(min_value=300, max_value=1400),
    steepness=st.integers(min_value=40, max_value=250),
)
@settings(max_examples=30, deadline=None)
def test_elasticity_finite_difference_monotonic_and_negative_sign(
    y_bps: int, steepness: int
) -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _bond()
    settle = date(2024, 1, 15)
    y = Decimal(y_bps) / Decimal(10000)
    h = Decimal("1e-5")

    model = LogisticDemandModel(
        d_max=Decimal(1000),
        midpoint_yield=Decimal("0.075"),
        steepness=Decimal(steepness),
        seed=7,
    )
    res = compute_elasticity(ts, y, settle, model, calendar=cal)

    # 1. Negative sign (law of demand)
    assert res.elasticity < Decimal(0)

    # 2. Monotonic demand: higher yield -> higher demand; higher price -> lower demand
    d_up = model.demand(y + h)
    d_dn = model.demand(y - h)
    p_up = price_from_yield(ts, y + h, settle, calendar=cal).dirty_price
    p_dn = price_from_yield(ts, y - h, settle, calendar=cal).dirty_price
    assert d_up > d_dn
    assert p_up < p_dn

    # 3. Finite-difference elasticity matches analytic chain-rule elasticity
    fd_eps = ((d_up - d_dn) / res.demand) / ((p_up - p_dn) / res.basis_price)
    assert abs(res.elasticity - fd_eps) < Decimal("1e-4")


@given(steepness=st.integers(min_value=50, max_value=250))
@settings(max_examples=15, deadline=None)
def test_revenue_peak_satisfies_unit_elasticity(steepness: int) -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _bond()
    settle = date(2024, 1, 15)
    model = LogisticDemandModel(
        d_max=Decimal(1000),
        midpoint_yield=Decimal("0.075"),
        steepness=Decimal(steepness),
        seed=1,
    )
    peak = solve_revenue_peak_yield(ts, settle, model, calendar=cal)
    assert abs(abs(peak.elasticity) - Decimal(1)) < Decimal("1e-8")
    # Revenue at peak >= nearby points
    eps_y = Decimal("0.001")
    rev_left = compute_elasticity(ts, peak.yield_rate - eps_y, settle, model, calendar=cal).revenue
    rev_right = compute_elasticity(ts, peak.yield_rate + eps_y, settle, model, calendar=cal).revenue
    assert peak.revenue >= rev_left
    assert peak.revenue >= rev_right
