"""Unit tests for zero-curve bootstrapping, interpolation, and Z-spread (P4.3, P4.4)."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.calendars import InMemoryCalendar
from bondengine.curves import (
    InterpolationMethod,
    ParQuote,
    ZeroCurve,
    bootstrap_zero_curve,
    price_on_curve,
    solve_z_spread,
)
from bondengine.errors import BondEngineError
from bondengine.pricing import price_from_yield
from bondengine.terms import InstrumentType, TermSheet


def _par_bond_ts(issue: date, maturity: date, rate: Decimal, freq: int = 2) -> TermSheet:
    return TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=issue,
        maturity_date=maturity,
        face_value=Decimal(100),
        coupon_rate=rate,
        frequency=freq,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )


def test_bootstrap_zero_curve_reprices_input_par_bonds_to_par() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    as_of = date(2024, 1, 15)
    quotes = [
        ParQuote(tenor_years=Decimal("0.5"), par_rate=Decimal("0.060"), frequency=2),
        ParQuote(tenor_years=Decimal("1.0"), par_rate=Decimal("0.065"), frequency=2),
        ParQuote(tenor_years=Decimal("2.0"), par_rate=Decimal("0.070"), frequency=2),
    ]
    curve = bootstrap_zero_curve(as_of, quotes, interpolation=InterpolationMethod.LOG_LINEAR)
    assert len(curve.nodes) == 3

    # Discount factors strictly decreasing for positive rates
    dfs = [curve.discount_factor(q.tenor_years) for q in quotes]
    assert Decimal(1) > dfs[0] > dfs[1] > dfs[2] > Decimal(0)

    # Reprice a 2-year 7% par bond on the bootstrapped curve -> dirty/clean = 100
    bond_2y = _par_bond_ts(as_of, date(2026, 1, 15), Decimal("0.07"), freq=2)
    res = price_on_curve(bond_2y, as_of, curve, calendar=cal)
    assert abs(res.dirty_price - Decimal(100)) < Decimal("1e-12")


def test_zero_curve_interpolation_and_forward_rate() -> None:
    curve = ZeroCurve.from_zero_points(
        as_of=date(2024, 1, 15),
        points=[(Decimal(1), Decimal("0.06")), (Decimal(2), Decimal("0.08"))],
        interpolation=InterpolationMethod.LINEAR,
    )
    assert curve.zero_rate(Decimal("1.5")) == Decimal("0.07")
    # Forward rate between 1Y (6%) and 2Y (8%) = (0.08*2 - 0.06*1)/(2-1) = 10%
    assert abs(curve.forward_rate(Decimal(1), Decimal(2)) - Decimal("0.10")) < Decimal("1e-25")


def test_z_spread_round_trip_and_zero_spread_on_par_curve() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    as_of = date(2024, 1, 15)
    quotes = [
        ParQuote(tenor_years=Decimal("0.5"), par_rate=Decimal("0.07"), frequency=2),
        ParQuote(tenor_years=Decimal("1.0"), par_rate=Decimal("0.07"), frequency=2),
        ParQuote(tenor_years=Decimal("2.0"), par_rate=Decimal("0.07"), frequency=2),
    ]
    flat_curve = bootstrap_zero_curve(as_of, quotes)
    bond = _par_bond_ts(as_of, date(2026, 1, 15), Decimal("0.07"), freq=2)

    # Priced at 100 on a flat 7% par curve -> Z-spread == 0
    z0 = solve_z_spread(bond, Decimal(100), as_of, flat_curve, price_type="clean", calendar=cal)
    assert abs(z0.z_spread) < Decimal("1e-12")

    # Price with +150 bps Z-spread -> solve_z_spread recovers +0.0150
    bumped_px = price_on_curve(bond, as_of, flat_curve, spread=Decimal("0.015"), calendar=cal)
    solved = solve_z_spread(
        bond, bumped_px.clean_price, as_of, flat_curve, price_type="clean", calendar=cal
    )
    assert abs(solved.z_spread - Decimal("0.015")) < Decimal("1e-11")
    # Discount price is below 100
    assert bumped_px.clean_price < price_from_yield(bond, Decimal("0.07"), as_of, calendar=cal).clean_price


def test_invalid_curve_inputs_raise_typed_error() -> None:
    with pytest.raises(BondEngineError) as exc:
        ZeroCurve.from_zero_points(
            as_of=date(2024, 1, 15),
            points=[(Decimal(1), Decimal("0.06")), (Decimal(1), Decimal("0.07"))],
        )
    assert exc.value.code == "E_INVALID_INPUT"
