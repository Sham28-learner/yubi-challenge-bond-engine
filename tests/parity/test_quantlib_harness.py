"""Comprehensive QuantLib parity harness across prices, yields, and risk (P6.3)."""

from datetime import date
from decimal import Decimal

import pytest
import QuantLib as ql

from bondengine.calendars import InMemoryCalendar
from bondengine.daycount import DayCountConvention
from bondengine.pricing import price_from_yield, yield_to_maturity
from bondengine.risk import compute_risk
from bondengine.terms import InstrumentType, TermSheet


@pytest.mark.parametrize("coupon_str", ["0.03", "0.0718", "0.11"])
@pytest.mark.parametrize("yield_str", ["0.04", "0.0718", "0.12"])
@pytest.mark.parametrize("freq", [1, 2, 4])
@pytest.mark.parametrize("tenor_years", [2, 7])
@pytest.mark.parametrize("day_count", [DayCountConvention.ACT_ACT_ICMA, DayCountConvention.THIRTY_360_US])
@pytest.mark.parametrize("settle", [date(2024, 1, 15), date(2024, 4, 15)])
def test_full_bond_parity_with_quantlib(
    coupon_str: str,
    yield_str: str,
    freq: int,
    tenor_years: int,
    day_count: DayCountConvention,
    settle: date,
) -> None:
    cal = InMemoryCalendar(name="weekend_only")
    issue = date(2024, 1, 15)
    maturity = date(2024 + tenor_years, 1, 15)
    coupon_dec = Decimal(coupon_str)
    yield_dec = Decimal(yield_str)

    ts = TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=issue,
        maturity_date=maturity,
        face_value=Decimal(100),
        coupon_rate=coupon_dec,
        frequency=freq,
        day_count=day_count,
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )

    px = price_from_yield(ts, yield_dec, settle, calendar=cal)
    risk = compute_risk(ts, yield_dec, settle, calendar=cal)
    solved = yield_to_maturity(ts, px.clean_price, settle, price_type="clean", calendar=cal)

    ql_freq = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly}[freq]
    ql_sched = ql.Schedule(
        ql.Date(issue.day, issue.month, issue.year),
        ql.Date(maturity.day, maturity.month, maturity.year),
        ql.Period(ql_freq),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_dc = (
        ql.ActualActual(ql.ActualActual.ISMA, ql_sched)
        if day_count == DayCountConvention.ACT_ACT_ICMA
        else ql.Thirty360(ql.Thirty360.USA)
    )
    ql_bond = ql.FixedRateBond(0, 100.0, ql_sched, [float(coupon_dec)], ql_dc)
    ql_settle = ql.Date(settle.day, settle.month, settle.year)
    ql_rate = ql.InterestRate(float(yield_dec), ql_dc, ql.Compounded, ql_freq)

    assert float(px.dirty_price) == pytest.approx(
        ql_bond.dirtyPrice(float(yield_dec), ql_dc, ql.Compounded, ql_freq, ql_settle), abs=1e-11
    )
    assert float(px.clean_price) == pytest.approx(
        ql_bond.cleanPrice(float(yield_dec), ql_dc, ql.Compounded, ql_freq, ql_settle), abs=1e-11
    )
    assert float(px.accrued_interest) == pytest.approx(ql_bond.accruedAmount(ql_settle), abs=1e-12)
    assert float(risk.macaulay_duration) == pytest.approx(
        ql.BondFunctions.duration(ql_bond, ql_rate, ql.Duration.Macaulay, ql_settle), abs=1e-9
    )
    assert float(risk.modified_duration) == pytest.approx(
        ql.BondFunctions.duration(ql_bond, ql_rate, ql.Duration.Modified, ql_settle), abs=1e-9
    )
    assert float(risk.convexity) == pytest.approx(
        ql.BondFunctions.convexity(ql_bond, ql_rate, ql_settle), abs=1e-8
    )
    assert float(solved.ytm) == pytest.approx(float(yield_dec), abs=1e-11)


def test_documented_act_365f_compounding_difference_vs_quantlib() -> None:
    """Document D-019 difference: Street (w+k-1) vs QuantLib (f * ACT/365F yearFraction)."""
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.08"),
        frequency=2,
        day_count="ACT/365F",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    ours = price_from_yield(ts, Decimal("0.08"), date(2024, 4, 15), calendar=cal)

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
    ql_dc = ql.Actual365Fixed()
    ql_bond = ql.FixedRateBond(0, 100.0, ql_sched, [0.08], ql_dc)
    ql_dirty = ql_bond.dirtyPrice(0.08, ql_dc, ql.Compounded, ql.Semiannual, ql.Date(15, 4, 2024))

    # QuantLib compounds using 366/365 in leap 2024 while Street uses period fraction w+k-1
    diff = abs(float(ours.dirty_price) - ql_dirty)
    assert 0.02 < diff < 0.03
