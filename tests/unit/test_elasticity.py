"""Unit tests for layered elasticity, empirical bid book, parametric model, and clearing yield (P5.1-P5.5)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from bondengine.calendars import InMemoryCalendar
from bondengine.elasticity import (
    BidEntry,
    EmpiricalBidBook,
    LogisticDemandModel,
    compute_elasticity,
    generate_simulated_bid_book,
    layer1_price_sensitivity,
    solve_clearing_yield,
    solve_revenue_peak_yield,
)
from bondengine.errors import BondEngineError
from bondengine.terms import InstrumentType, TermSheet


def _sample_bond() -> TermSheet:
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


def test_layer1_price_sensitivity_dirty_and_clean() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _sample_bond()
    settle = date(2024, 4, 15)
    l1_dirty = layer1_price_sensitivity(ts, Decimal("0.075"), settle, price_basis="dirty", calendar=cal)
    l1_clean = layer1_price_sensitivity(ts, Decimal("0.075"), settle, price_basis="clean", calendar=cal)

    assert l1_dirty.dp_dy < Decimal(0)
    assert l1_dirty.dp_dy == l1_clean.dp_dy
    assert l1_dirty.relative_sensitivity == l1_dirty.modified_duration.copy_negate()
    # Clean price < dirty price mid-period => |dP/dy / P_clean| > |dP/dy / P_dirty|
    assert abs(l1_clean.relative_sensitivity) > abs(l1_dirty.relative_sensitivity)


def test_empirical_bid_book_csv_and_clearing_yield(tmp_path: Path) -> None:
    csv_file = tmp_path / "bids.csv"
    csv_file.write_text(
        "bidder_id,bid_yield,quantity\n"
        "B1,0.0710,100\n"
        "B2,0.0720,250\n"
        "B3,0.0730,200\n"
        "B4,0.0740,150\n",
        encoding="utf-8",
    )
    book = EmpiricalBidBook.from_csv(csv_file)
    assert book.is_simulation is False
    # Cumulative demand at 0.0720 is 100 + 250 = 350; midpoint 0.0725 -> 450
    assert book.demand(Decimal("0.0720")) == Decimal(350)
    assert book.demand(Decimal("0.0725")) == Decimal(450)
    assert book.d_demand_dy(Decimal("0.0725")) == Decimal(200) / Decimal("0.0010")

    # Clearing yield for issue size 400: 350 at 0.0720 (<400), reaches 550 at 0.0730
    clr = solve_clearing_yield(book, Decimal(400))
    assert clr.covered is True
    assert clr.clearing_yield == Decimal("0.0730")
    assert clr.demand_at_clearing >= Decimal(400)

    # Uncovered when issue size exceeds total book (700)
    uncov = solve_clearing_yield(book, Decimal(800))
    assert uncov.covered is False
    assert uncov.shortfall == Decimal(100)


def test_logistic_parametric_model_and_elasticity_chain_rule() -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = _sample_bond()
    settle = date(2024, 1, 15)
    model = LogisticDemandModel(
        d_max=Decimal(1000),
        midpoint_yield=Decimal("0.075"),
        steepness=Decimal(150),
        seed=42,
    )
    assert model.is_simulation is True
    assert model.label == "simulation"

    res = compute_elasticity(ts, Decimal("0.075"), settle, model, calendar=cal)
    assert res.demand == Decimal(500)
    assert res.elasticity < Decimal(0)  # law of demand: negative elasticity wrt price
    assert res.price_basis == "dirty"

    # Clearing yield for issue_size = 500 equals midpoint_yield = 0.075
    clr = solve_clearing_yield(model, Decimal(500))
    assert clr.covered is True
    assert abs(clr.clearing_yield - Decimal("0.075")) < Decimal("1e-20")

    # Revenue peak satisfies |epsilon| == 1
    peak = solve_revenue_peak_yield(ts, settle, model, calendar=cal)
    assert abs(abs(peak.elasticity) - Decimal(1)) < Decimal("1e-9")


def test_seeded_bid_book_simulation_is_deterministic() -> None:
    b1 = generate_simulated_bid_book(
        seed=123, num_bids=15, center_yield=Decimal("0.072"), total_size=Decimal(1000)
    )
    b2 = generate_simulated_bid_book(
        seed=123, num_bids=15, center_yield=Decimal("0.072"), total_size=Decimal(1000)
    )
    assert b1.is_simulation is True
    assert b1.seed == 123
    assert b1.bids == b2.bids


def test_bad_inputs_raise_typed_errors() -> None:
    with pytest.raises(BondEngineError) as exc1:
        EmpiricalBidBook.from_bids([BidEntry(bid_yield=Decimal("0.07"), quantity=Decimal(0))])
    assert exc1.value.code == "E_INVALID_INPUT"

    with pytest.raises(BondEngineError) as exc2:
        LogisticDemandModel(d_max=Decimal(100), midpoint_yield=Decimal("0.07"), steepness=Decimal(-5))
    assert exc2.value.code == "E_INVALID_INPUT"


def test_sample_bid_book_data_file_loads() -> None:
    sample_path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "bondengine"
        / "data"
        / "bidbooks"
        / "sample_bid_book.csv"
    )
    book = EmpiricalBidBook.from_csv(sample_path)
    assert book.total_demand == Decimal(1250)
    clr = solve_clearing_yield(book, Decimal(600))
    assert clr.covered is True
    assert clr.clearing_yield == Decimal("0.0715")
