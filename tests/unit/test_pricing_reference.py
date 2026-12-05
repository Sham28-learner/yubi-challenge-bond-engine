"""Unit tests for reference PV pricing, dirty/clean/accrued, zero/floating, and rounding (P3.1, P3.2, P3.4, P3.6)."""

from datetime import date
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

import pytest
import QuantLib as ql

from bondengine.calendars import InMemoryCalendar
from bondengine.errors import BondEngineError
from bondengine.pricing import RoundingPolicy, accrued_interest, price_from_yield
from bondengine.terms import InstrumentType, TermSheet


def _par_semiannual_ts(day_count: str = "ACT/ACT ICMA") -> TermSheet:
    return TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.08"),
        frequency=2,
        day_count=day_count,
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )


def test_par_bond_prices_at_100_on_issue_and_coupon_dates() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _par_semiannual_ts("ACT/ACT ICMA")
    for settle in (date(2024, 1, 15), date(2024, 7, 15), date(2025, 1, 15), date(2025, 7, 15)):
        res = price_from_yield(ts, Decimal("0.08"), settle, calendar=cal)
        assert res.accrued_interest == Decimal(0)
        assert res.dirty_price == Decimal(100)
        assert res.clean_price == Decimal(100)


def test_mid_period_dirty_clean_accrued_matches_quantlib() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _par_semiannual_ts("ACT/ACT ICMA")
    settle = date(2024, 4, 15)  # 91 of 182 days -> accrued = 2.00
    res = price_from_yield(ts, Decimal("0.08"), settle, calendar=cal)

    # Compare against QuantLib on ACT/ACT ICMA
    ql_sched = ql.Schedule(
        ql.Date(15, 1, 2024),
        ql.Date(15, 1, 2026),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_dc = ql.ActualActual(ql.ActualActual.ISMA, ql_sched)
    ql_bond = ql.FixedRateBond(0, 100.0, ql_sched, [0.08], ql_dc)
    ql_settle = ql.Date(15, 4, 2024)

    assert res.accrued_interest == Decimal(2)
    assert float(res.dirty_price) == pytest.approx(
        ql_bond.dirtyPrice(0.08, ql_dc, ql.Compounded, ql.Semiannual, ql_settle),
        abs=1e-12,
    )
    assert float(res.clean_price) == pytest.approx(
        ql_bond.cleanPrice(0.08, ql_dc, ql.Compounded, ql.Semiannual, ql_settle),
        abs=1e-12,
    )


def test_accrued_interest_never_exceeds_one_coupon() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _par_semiannual_ts("ACT/365F")
    acc = accrued_interest(ts, date(2024, 7, 14), calendar=cal)
    assert Decimal(0) < acc < Decimal(4)


def test_zero_coupon_bond_pricing() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.ZERO,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2025, 1, 14),  # 365 days under ACT/365F -> exact 1 year
        face_value=Decimal(100),
        frequency=0,
        day_count="ACT/365F",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    res = price_from_yield(ts, Decimal("0.10"), date(2024, 1, 15), calendar=cal)
    assert res.accrued_interest == Decimal(0)
    assert abs(res.dirty_price - (Decimal(100) / Decimal("1.10"))) < Decimal("1e-25")


def test_floating_bond_pricing_with_index_rate() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.FLOATING,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2025, 1, 15),
        face_value=Decimal(100),
        benchmark_name="MIBOR",
        spread=Decimal("0.01"),
        frequency=2,
        day_count="30/360 US",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    # Benchmark 6% + spread 1% = 7% coupon; priced at 7% yield -> par 100
    res = price_from_yield(
        ts,
        Decimal("0.07"),
        date(2024, 1, 15),
        calendar=cal,
        floating_index_rate=Decimal("0.06"),
    )
    assert res.dirty_price == Decimal(100)


def test_settlement_out_of_bounds_or_float_yield_raises_typed_error() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _par_semiannual_ts()
    with pytest.raises(BondEngineError) as exc1:
        price_from_yield(ts, Decimal("0.08"), date(2026, 1, 15), calendar=cal)
    assert exc1.value.code == "E_DATE_ORDER"

    with pytest.raises(BondEngineError) as exc2:
        price_from_yield(ts, 0.08, date(2024, 1, 15), calendar=cal)  # type: ignore[arg-type]
    assert exc2.value.code == "E_INVALID_INPUT"


def test_rounding_policy_modes() -> None:
    policy_up = RoundingPolicy(price_places=2, rounding_mode=ROUND_HALF_UP)
    policy_even = RoundingPolicy(price_places=2, rounding_mode=ROUND_HALF_EVEN)
    assert policy_up.round_price(Decimal("100.125")) == Decimal("100.13")
    assert policy_even.round_price(Decimal("100.125")) == Decimal("100.12")
