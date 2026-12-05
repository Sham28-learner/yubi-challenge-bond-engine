"""Tests for term-sheet schema and typed validation errors (P2.1, P2.2)."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.errors import BondEngineError
from bondengine.terms import (
    AmortizationStep,
    InstrumentType,
    OptionPoint,
    StepCoupon,
    TermSheet,
    validate_term_sheet,
)


def _valid_fixed_kwargs() -> dict:
    return {
        "isin": "IN0020230085",
        "issuer": "Test Issuer",
        "currency": "INR",
        "instrument_type": InstrumentType.FIXED,
        "issue_date": date(2024, 1, 15),
        "maturity_date": date(2026, 1, 15),
        "face_value": Decimal(1000),
        "coupon_rate": Decimal("0.0718"),
        "frequency": 2,
        "day_count": "ACT/ACT ICMA",
        "business_day_convention": "Modified Following",
        "calendar": "india_nse",
    }


def test_valid_fixed_term_sheet_parses_with_decimal_strings() -> None:
    kw = _valid_fixed_kwargs()
    kw["face_value"] = "1000"
    kw["coupon_rate"] = "0.0718"
    ts = validate_term_sheet(TermSheet(**kw))
    assert ts.face_value == Decimal(1000)
    assert ts.redemption_value == Decimal(1000)
    assert ts.coupon_rate == Decimal("0.0718")
    assert ts.instrument_type == InstrumentType.FIXED


def test_binary_float_in_money_or_rate_is_rejected() -> None:
    kw = _valid_fixed_kwargs()
    kw["coupon_rate"] = 0.0718  # binary float forbidden in reference path
    with pytest.raises(BondEngineError) as exc:
        TermSheet(**kw)
    assert exc.value.code == "E_INVALID_INPUT"


def test_maturity_before_or_equal_issue_raises_date_order() -> None:
    kw = _valid_fixed_kwargs()
    kw["maturity_date"] = kw["issue_date"]
    with pytest.raises(BondEngineError) as exc:
        validate_term_sheet(TermSheet(**kw))
    assert exc.value.code == "E_DATE_ORDER"


def test_stub_dates_outside_life_raise_date_order() -> None:
    kw = _valid_fixed_kwargs()
    kw["first_coupon_date"] = date(2023, 12, 15)
    with pytest.raises(BondEngineError) as exc:
        validate_term_sheet(TermSheet(**kw))
    assert exc.value.code == "E_DATE_ORDER"


def test_fixed_bond_without_coupon_rate_raises_missing_field() -> None:
    kw = _valid_fixed_kwargs()
    del kw["coupon_rate"]
    with pytest.raises(BondEngineError) as exc:
        validate_term_sheet(TermSheet(**kw))
    assert exc.value.code == "E_MISSING_FIELD"


def test_zero_coupon_bond_requires_zero_frequency_or_no_coupon() -> None:
    ts = TermSheet(
        instrument_type="zero",
        issue_date=date(2024, 1, 15),
        maturity_date=date(2025, 1, 15),
        face_value=Decimal(100),
        frequency=0,
        day_count="ACT/365F",
        business_day_convention="Following",
        calendar="india_nse",
    )
    validated = validate_term_sheet(ts)
    assert validated.frequency == 0


def test_floating_bond_requires_benchmark_and_spread() -> None:
    ts = TermSheet(
        instrument_type="floating",
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        frequency=4,
        day_count="ACT/365F",
        business_day_convention="Modified Following",
        calendar="india_nse",
    )
    with pytest.raises(BondEngineError) as exc:
        validate_term_sheet(ts)
    assert exc.value.code == "E_MISSING_FIELD"


def test_step_coupon_schedule_validated() -> None:
    ts = TermSheet(
        instrument_type="step",
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        step_schedule=[
            StepCoupon(effective_date=date(2024, 1, 15), coupon_rate=Decimal("0.07")),
            StepCoupon(effective_date=date(2025, 1, 15), coupon_rate=Decimal("0.08")),
        ],
        frequency=2,
        day_count="ACT/365F",
        business_day_convention="Following",
        calendar="india_nse",
    )
    validated = validate_term_sheet(ts)
    assert len(validated.step_schedule) == 2


def test_amortizing_schedule_must_not_exceed_face_value() -> None:
    ts = TermSheet(
        instrument_type="amortizing",
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.08"),
        amortization_schedule=[
            AmortizationStep(payment_date=date(2025, 1, 15), principal_amount=Decimal(600)),
            AmortizationStep(payment_date=date(2026, 1, 15), principal_amount=Decimal(600)),
        ],
        frequency=1,
        day_count="ACT/365F",
        business_day_convention="Following",
        calendar="india_nse",
    )
    with pytest.raises(BondEngineError) as exc:
        validate_term_sheet(ts)
    assert exc.value.code == "E_SCHEDULE_MISMATCH"


def test_call_option_outside_life_raises_schedule_mismatch() -> None:
    kw = _valid_fixed_kwargs()
    kw["call_schedule"] = [OptionPoint(option_date=date(2027, 1, 15), price=Decimal(100))]
    with pytest.raises(BondEngineError) as exc:
        validate_term_sheet(TermSheet(**kw))
    assert exc.value.code == "E_SCHEDULE_MISMATCH"
