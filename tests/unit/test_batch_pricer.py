"""Unit tests for the vectorized NumPy batch pricer (P6.1)."""

from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from bondengine.batch import (
    BatchBondInput,
    batch_price_and_risk,
    batch_solve_yield,
    pack_bond_batch,
)
from bondengine.calendars import InMemoryCalendar
from bondengine.errors import BondEngineError
from bondengine.terms import InstrumentType, TermSheet


def _make_bond(coupon: str, maturity_year: int, freq: int = 2) -> TermSheet:
    return TermSheet(
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(maturity_year, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal(coupon),
        frequency=freq,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )


def test_batch_pack_price_risk_and_yield_round_trip() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    items = [
        BatchBondInput(_make_bond("0.06", 2026, 2), date(2024, 4, 15), calendar=cal),
        BatchBondInput(_make_bond("0.08", 2028, 2), date(2024, 4, 15), calendar=cal),
        BatchBondInput(_make_bond("0.075", 2030, 4), date(2024, 5, 1), calendar=cal),
    ]
    packed = pack_bond_batch(items)
    assert packed.count == 3

    yields = np.array([0.065, 0.08, 0.072], dtype=np.float64)
    pr = batch_price_and_risk(packed, yields)
    assert pr.dirty_prices.shape == (3,)
    assert pr.clean_prices.shape == (3,)
    assert np.all(pr.dirty_prices > pr.clean_prices)
    assert np.all(pr.convexity > 0.0)
    assert np.all(pr.modified_duration > 0.0)

    solved = batch_solve_yield(packed, pr.clean_prices, price_type="clean")
    assert np.allclose(solved.yields, yields, atol=1e-11)
    assert bool(np.all(solved.converged))


def test_empty_batch_raises_invalid_input() -> None:
    with pytest.raises(BondEngineError) as exc:
        pack_bond_batch([])
    assert exc.value.code == "E_INVALID_INPUT"
