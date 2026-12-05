"""Unit tests for Newton+Brent yield solver and YTC/YTP/YTW (P3.3, P3.5)."""

from datetime import date
from decimal import Decimal

import pytest
import QuantLib as ql

from bondengine.calendars import InMemoryCalendar
from bondengine.errors import BondEngineError
from bondengine.pricing import (
    price_from_yield,
    yield_to_call,
    yield_to_maturity,
    yield_to_put,
    yield_to_worst,
)
from bondengine.terms import InstrumentType, OptionPoint, TermSheet


def _bond(
    *,
    coupon_rate: Decimal = Decimal("0.08"),
    day_count: str = "ACT/ACT ICMA",
    call_schedule: list[OptionPoint] | None = None,
    put_schedule: list[OptionPoint] | None = None,
    maturity: date = date(2027, 1, 15),
) -> TermSheet:
    return TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=maturity,
        face_value=Decimal(100),
        coupon_rate=coupon_rate,
        frequency=2,
        day_count=day_count,
        business_day_convention="Unadjusted",
        calendar="weekend_only",
        call_schedule=call_schedule or [],
        put_schedule=put_schedule or [],
    )


def test_par_bond_yield_equals_coupon_on_coupon_date() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _bond()
    res = yield_to_maturity(ts, Decimal(100), date(2024, 7, 15), price_type="clean", calendar=cal)
    assert abs(res.ytm - Decimal("0.08")) < Decimal("1e-12")
    assert res.method in {"newton", "brent"}


def test_mid_period_yield_matches_quantlib_clean_and_dirty() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _bond()
    settle = date(2024, 4, 15)
    clean_px = Decimal("98.5")
    res_clean = yield_to_maturity(ts, clean_px, settle, price_type="clean", calendar=cal)
    res_dirty = yield_to_maturity(
        ts, res_clean.dirty_price, settle, price_type="dirty", calendar=cal
    )
    assert abs(res_clean.ytm - res_dirty.ytm) < Decimal("1e-12")

    ql_sched = ql.Schedule(
        ql.Date(15, 1, 2024),
        ql.Date(15, 1, 2027),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_dc = ql.ActualActual(ql.ActualActual.ISMA, ql_sched)
    ql_bond = ql.FixedRateBond(0, 100.0, ql_sched, [0.08], ql_dc)
    ql_ytm = ql_bond.bondYield(
        ql.BondPrice(98.5, ql.BondPrice.Clean),
        ql_dc,
        ql.Compounded,
        ql.Semiannual,
        ql.Date(15, 4, 2024),
        1e-13,
    )
    assert float(res_clean.ytm) == pytest.approx(ql_ytm, abs=1e-11)


def test_negative_and_extreme_yields_converge() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _bond(coupon_rate=Decimal("0.02"))
    # Trading well above par -> negative yield
    neg_res = yield_to_maturity(ts, Decimal(110), date(2024, 1, 15), price_type="clean", calendar=cal)
    assert neg_res.ytm < Decimal(0)
    round_trip = price_from_yield(ts, neg_res.ytm, date(2024, 1, 15), calendar=cal)
    assert abs(round_trip.clean_price - Decimal(110)) < Decimal("1e-10")

    # Deep discount -> high positive yield
    deep_res = yield_to_maturity(ts, Decimal(25), date(2024, 1, 15), price_type="clean", calendar=cal)
    assert deep_res.ytm > Decimal("0.5")
    rt_deep = price_from_yield(ts, deep_res.ytm, date(2024, 1, 15), calendar=cal)
    assert abs(rt_deep.clean_price - Decimal(25)) < Decimal("1e-10")


def test_zero_coupon_yield_round_trip() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.ZERO,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2025, 1, 14),
        face_value=Decimal(100),
        frequency=0,
        day_count="ACT/365F",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    res = yield_to_maturity(ts, Decimal("90.9090909090909"), date(2024, 1, 15), calendar=cal)
    assert abs(res.ytm - Decimal("0.10")) < Decimal("1e-11")


def test_ytc_ytp_and_ytw_workout_selection() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _bond(
        coupon_rate=Decimal("0.08"),
        call_schedule=[
            OptionPoint(option_date=date(2025, 1, 15), price=Decimal(101)),
            OptionPoint(option_date=date(2026, 1, 15), price=Decimal(100)),
        ],
        put_schedule=[OptionPoint(option_date=date(2025, 7, 15), price=Decimal(99))],
    )
    settle = date(2024, 1, 15)

    # Premium price 105 -> call at 2025-01-15 gives lower yield than holding to 2027
    ytm_prem = yield_to_maturity(ts, Decimal(105), settle, calendar=cal)
    ytc_prem = yield_to_call(ts, Decimal(105), settle, calendar=cal)
    ytw_prem = yield_to_worst(ts, Decimal(105), settle, calendar=cal)
    assert ytc_prem.ytm < ytm_prem.ytm
    assert ytw_prem.workout_type == "call"
    assert ytw_prem.workout_date == date(2025, 1, 15)
    assert ytw_prem.worst_yield == ytc_prem.ytm

    # Discount price 90 -> holding to maturity gives lower yield than call at 101
    ytm_disc = yield_to_maturity(ts, Decimal(90), settle, calendar=cal)
    ytw_disc = yield_to_worst(ts, Decimal(90), settle, calendar=cal)
    assert ytw_disc.workout_type == "maturity"
    assert ytw_disc.workout_date == date(2027, 1, 15)
    assert ytw_disc.worst_yield == ytm_disc.ytm

    # Put yield works cleanly
    ytp = yield_to_put(ts, Decimal(95), settle, calendar=cal)
    assert ytp.workout_date == date(2025, 7, 15)


def test_invalid_price_or_missing_call_raises_typed_error() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _bond()
    with pytest.raises(BondEngineError) as exc1:
        yield_to_maturity(ts, Decimal(0), date(2024, 1, 15), calendar=cal)
    assert exc1.value.code == "E_INVALID_INPUT"

    with pytest.raises(BondEngineError) as exc2:
        yield_to_call(ts, Decimal(100), date(2024, 1, 15), calendar=cal)
    assert exc2.value.code == "E_INVALID_INPUT"
