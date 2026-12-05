"""Unit and QuantLib parity tests for duration, convexity, DV01, and scenarios (P4.1, P4.2)."""

from datetime import date
from decimal import Decimal

import pytest
import QuantLib as ql

from bondengine.calendars import InMemoryCalendar
from bondengine.errors import BondEngineError
from bondengine.pricing import price_from_yield
from bondengine.risk import compute_risk, run_parallel_scenarios
from bondengine.terms import InstrumentType, TermSheet


def _semiannual_bond() -> TermSheet:
    return TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.08"),
        frequency=2,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )


def test_analytic_duration_and_convexity_match_finite_difference() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _semiannual_bond()
    settle = date(2024, 4, 15)
    y = Decimal("0.075")
    h = Decimal("0.0001")  # 1 bp

    risk = compute_risk(ts, y, settle, calendar=cal)
    p0 = price_from_yield(ts, y, settle, calendar=cal).dirty_price
    p_up = price_from_yield(ts, y + h, settle, calendar=cal).dirty_price
    p_dn = price_from_yield(ts, y - h, settle, calendar=cal).dirty_price

    fd_mod_dur = (p_dn - p_up) / (Decimal(2) * p0 * h)
    fd_convexity = (p_up + p_dn - Decimal(2) * p0) / (p0 * h * h)
    fd_dv01 = (p_dn - p_up) / Decimal(2)

    assert risk.convexity > Decimal(0)
    assert risk.macaulay_duration > risk.modified_duration > Decimal(0)
    assert abs(risk.modified_duration - fd_mod_dur) < Decimal("1e-5")
    assert abs(risk.convexity - fd_convexity) < Decimal("1e-3")
    assert abs(risk.dv01 - fd_dv01) < Decimal("1e-5")


def test_duration_and_convexity_match_quantlib() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _semiannual_bond()
    settle = date(2024, 4, 15)
    y = Decimal("0.08")
    risk = compute_risk(ts, y, settle, calendar=cal)

    ql_sched = ql.Schedule(
        ql.Date(15, 1, 2024),
        ql.Date(15, 1, 2029),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_dc = ql.ActualActual(ql.ActualActual.ISMA, ql_sched)
    ql_bond = ql.FixedRateBond(0, 100.0, ql_sched, [0.08], ql_dc)
    ql_rate = ql.InterestRate(0.08, ql_dc, ql.Compounded, ql.Semiannual)
    ql_settle = ql.Date(15, 4, 2024)

    ql_mac = ql.BondFunctions.duration(ql_bond, ql_rate, ql.Duration.Macaulay, ql_settle)
    ql_mod = ql.BondFunctions.duration(ql_bond, ql_rate, ql.Duration.Modified, ql_settle)
    ql_conv = ql.BondFunctions.convexity(ql_bond, ql_rate, ql_settle)

    assert float(risk.macaulay_duration) == pytest.approx(ql_mac, abs=1e-10)
    assert float(risk.modified_duration) == pytest.approx(ql_mod, abs=1e-10)
    assert float(risk.convexity) == pytest.approx(ql_conv, abs=1e-9)


def test_parallel_scenario_shocks_and_taylor_approximation() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _semiannual_bond()
    settle = date(2024, 1, 15)
    shocks = [-100, -50, 0, 50, 100]
    scenarios = run_parallel_scenarios(ts, Decimal("0.08"), settle, shocks, calendar=cal)

    assert len(scenarios) == 5
    # Base 0 bps shock has zero price change
    base = scenarios[2]
    assert base.shock_bps == Decimal(0)
    assert base.price_change == Decimal(0)
    # Yield down -> price up; yield up -> price down
    assert scenarios[0].price_change > Decimal(0)
    assert scenarios[-1].price_change < Decimal(0)
    # 50 bps Taylor approximation matches exact repricing closely
    assert abs(scenarios[3].price_change - scenarios[3].taylor_approx_change) < Decimal("0.01")


def test_float_shock_is_rejected() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _semiannual_bond()
    with pytest.raises(BondEngineError) as exc:
        run_parallel_scenarios(ts, Decimal("0.08"), date(2024, 1, 15), [25.0], calendar=cal)  # type: ignore[list-item]
    assert exc.value.code == "E_INVALID_INPUT"
