"""Parity tests against documented Excel/ODF PRICE formula & Calc CSV export (P6.4)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from bondengine.batch.calc_oracle import (
    CalcParityCase,
    build_calc_verification_csv,
    excel_regular_price,
)
from bondengine.calendars import InMemoryCalendar
from bondengine.daycount import DayCountConvention
from bondengine.pricing import price_from_yield
from bondengine.terms import InstrumentType, TermSheet


@pytest.mark.parametrize(
    ("basis", "conv"),
    [
        (0, DayCountConvention.THIRTY_360_US),
        (1, DayCountConvention.ACT_ACT_ICMA),
    ],
)
def test_regular_price_matches_documented_excel_price_formula(
    basis: int, conv: DayCountConvention
) -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2027, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.08"),
        frequency=2,
        day_count=conv,
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    settle = date(2024, 4, 15)
    ours = price_from_yield(ts, Decimal("0.075"), settle, calendar=cal)
    excel_px = excel_regular_price(
        settlement=settle,
        maturity=date(2027, 1, 15),
        prev_coupon=date(2024, 1, 15),
        next_coupon=date(2024, 7, 15),
        rate=0.08,
        yld=0.075,
        redemption=100.0,
        frequency=2,
        n_coupons=6,
        basis=basis,
    )
    assert float(ours.clean_price) == pytest.approx(excel_px, abs=1e-12)


def test_documented_excel_basis3_coupon_convention_difference() -> None:
    """Excel PRICE(basis=3) uses fixed 100*rate/freq coupons while ACT/365F uses actual_days/365."""
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2027, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.08"),
        frequency=2,
        day_count=DayCountConvention.ACT_365F,
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    settle = date(2024, 4, 15)
    ours = price_from_yield(ts, Decimal("0.075"), settle, calendar=cal)
    excel_px = excel_regular_price(
        settlement=settle,
        maturity=date(2027, 1, 15),
        prev_coupon=date(2024, 1, 15),
        next_coupon=date(2024, 7, 15),
        rate=0.08,
        yld=0.075,
        redemption=100.0,
        frequency=2,
        n_coupons=6,
        basis=3,
    )
    diff = abs(float(ours.clean_price) - excel_px)
    assert 0.02 < diff < 0.03


def test_calc_verification_csv_generation(tmp_path: Path) -> None:
    cases = [
        CalcParityCase(
            settlement=date(2024, 4, 15),
            maturity=date(2027, 1, 15),
            issue=date(2024, 1, 15),
            rate=Decimal("0.08"),
            yld=Decimal("0.075"),
            redemption=Decimal(100),
            frequency=2,
            basis=1,
        )
    ]
    out = build_calc_verification_csv(cases, tmp_path / "calc_parity.csv")
    text = out.read_text(encoding="utf-8")
    assert "=PRICE(A2,B2,C2,D2,E2,F2,G2)" in text
    assert "=YIELD(" in text
    assert "=DURATION(" in text
