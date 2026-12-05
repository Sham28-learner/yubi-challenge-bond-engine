"""One-command end-to-end sample evaluation runner (P8.1, R-09)."""

import json
import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np

from bondengine import __version__
from bondengine.batch import (
    batch_price_and_risk,
    pack_bond_batch,
    reconcile_batch_vs_reference,
)
from bondengine.batch.benchmark import generate_benchmark_portfolio
from bondengine.calendars import InMemoryCalendar
from bondengine.curves import price_on_curve, solve_z_spread
from bondengine.elasticity import (
    EmpiricalBidBook,
    LogisticDemandModel,
    compute_elasticity,
    solve_clearing_yield,
    solve_revenue_peak_yield,
)
from bondengine.marketdata import (
    load_market_snapshot,
    snapshot_to_curve,
    validate_market_snapshot,
)
from bondengine.pricing import price_from_yield, yield_to_maturity, yield_to_worst
from bondengine.risk import compute_risk, run_parallel_scenarios
from bondengine.schedule import generate_schedule
from bondengine.terms import InstrumentType, OptionPoint, TermSheet

_SAMPLE_BIDBOOK = (
    Path(__file__).resolve().parent / "data" / "bidbooks" / "sample_bid_book.csv"
)


def run_end_to_end_sample() -> dict[str, Any]:
    """Run an end-to-end deterministic evaluation across all engine modules and invariants."""
    t0 = time.perf_counter()
    cal = InMemoryCalendar(name="weekend_only")

    # 1. Market snapshot -> validation -> bootstrapped zero curve
    snap = load_market_snapshot("sample_par_curve")
    snap_warnings = validate_market_snapshot(snap, reference_date=date(2026, 12, 1))
    curve = snapshot_to_curve(snap)

    # 2. Sample bonds (fixed bullet + callable + zero-coupon)
    settle = date(2025, 4, 15)
    fixed_bond = TermSheet(
        isin="SAMPLE-FIXED-2029",
        instrument_type=InstrumentType.FIXED,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.0750"),
        frequency=2,
        day_count="ACT/ACT ICMA",
        business_day_convention="Following",
        calendar="india_nse",
        call_schedule=[OptionPoint(option_date=date(2027, 1, 15), price=Decimal(101))],
    )
    sched = generate_schedule(fixed_bond)

    par_px = price_from_yield(
        TermSheet(
            instrument_type=InstrumentType.FIXED,
            issue_date=date(2024, 1, 15),
            maturity_date=date(2029, 1, 15),
            face_value=Decimal(100),
            coupon_rate=Decimal("0.08"),
            frequency=2,
            day_count="ACT/ACT ICMA",
            business_day_convention="Unadjusted",
            calendar="weekend_only",
        ),
        Decimal("0.08"),
        date(2024, 7, 15),
        calendar=cal,
    )
    par_at_100 = abs(par_px.dirty_price - Decimal(100)) < Decimal("1e-25")

    y_in = Decimal("0.0725")
    px = price_from_yield(fixed_bond, y_in, settle)
    solved = yield_to_maturity(fixed_bond, px.clean_price, settle, price_type="clean")
    ytw = yield_to_worst(fixed_bond, px.clean_price, settle, price_type="clean")
    round_trip_ok = abs(solved.ytm - y_in) < Decimal("1e-11")

    # 3. Risk sensitivities & finite-difference check
    risk = compute_risk(fixed_bond, y_in, settle)
    h = Decimal("0.0001")
    p_up = price_from_yield(fixed_bond, y_in + h, settle).dirty_price
    p_dn = price_from_yield(fixed_bond, y_in - h, settle).dirty_price
    fd_mod_dur = (p_dn - p_up) / (Decimal(2) * risk.dirty_price * h)
    dur_matches_fd = abs(risk.modified_duration - fd_mod_dur) < Decimal("1e-5")
    scenarios = run_parallel_scenarios(fixed_bond, y_in, settle, [-50, 0, 50])

    # 4. Curve pricing & Z-spread
    curve_px = price_on_curve(fixed_bond, settle, curve)
    z_res = solve_z_spread(fixed_bond, px.clean_price, settle, curve, price_type="clean")

    # 5. Elasticity (empirical CSV + seeded logistic simulation)
    bid_book = EmpiricalBidBook.from_csv(_SAMPLE_BIDBOOK)
    clr = solve_clearing_yield(bid_book, Decimal(600))
    sim_model = LogisticDemandModel(
        d_max=Decimal(1000), midpoint_yield=y_in, steepness=Decimal(150), seed=42
    )
    el_sim = compute_elasticity(fixed_bond, y_in, settle, sim_model)
    peak = solve_revenue_peak_yield(fixed_bond, settle, sim_model)

    # 6. Vectorized NumPy batch + reconciliation
    items, yields_dec = generate_benchmark_portfolio(200, seed=20261205)
    packed = pack_bond_batch(items)

    batch_t0 = time.perf_counter()
    batch_pr = batch_price_and_risk(packed, np.asarray([float(y) for y in yields_dec]))
    batch_ms = (time.perf_counter() - batch_t0) * 1000.0
    rec = reconcile_batch_vs_reference(items, yields_dec, sample_size=40, seed=20261205)

    elapsed_s = time.perf_counter() - t0
    return {
        "status": "ok",
        "engine_version": __version__,
        "elapsed_seconds": round(elapsed_s, 4),
        "curve": {
            "as_of": curve.as_of.isoformat(),
            "nodes": len(curve.nodes),
            "snapshot_hash": snap.snapshot_hash,
            "warnings": [w.code for w in snap_warnings],
        },
        "sample_bond": {
            "periods": len(sched.periods),
            "dirty_price": str(px.dirty_price.quantize(Decimal("0.000001"))),
            "clean_price": str(px.clean_price.quantize(Decimal("0.000001"))),
            "accrued_interest": str(px.accrued_interest.quantize(Decimal("0.000001"))),
            "ytm": str(solved.ytm.quantize(Decimal("0.000001"))),
            "ytw": str(ytw.worst_yield.quantize(Decimal("0.000001"))),
            "ytw_workout": ytw.workout_type,
            "modified_duration": str(risk.modified_duration.quantize(Decimal("0.000001"))),
            "convexity": str(risk.convexity.quantize(Decimal("0.0001"))),
            "dv01": str(risk.dv01.quantize(Decimal("0.000001"))),
            "scenario_50bps_delta": str(scenarios[2].price_change.quantize(Decimal("0.0001"))),
            "curve_clean_price": str(curve_px.clean_price.quantize(Decimal("0.000001"))),
            "z_spread_bps": str((z_res.z_spread * Decimal(10000)).quantize(Decimal("0.01"))),
        },
        "elasticity": {
            "empirical_clearing_yield": str(clr.clearing_yield),
            "simulation_elasticity": str(el_sim.elasticity.quantize(Decimal("0.0001"))),
            "revenue_peak_abs_epsilon": str(abs(peak.elasticity).quantize(Decimal("0.000001"))),
        },
        "batch": {
            "count": int(batch_pr.dirty_prices.shape[0]),
            "kernel_ms": round(batch_ms, 3),
            "reconcile_sample": rec.count,
            "reconcile_max_dirty_diff": rec.max_dirty_diff,
        },
        "invariants": {
            "par_bond_at_100": bool(par_at_100),
            "yield_price_round_trip_ok": bool(round_trip_ok),
            "duration_matches_fd": bool(dur_matches_fd),
            "elasticity_negative": bool(el_sim.elasticity < Decimal(0)),
            "revenue_peak_unit_elasticity": bool(abs(abs(peak.elasticity) - Decimal(1)) < Decimal("1e-8")),
            "batch_reconciliation_passed": bool(rec.passed),
        },
    }


def main() -> None:
    report = run_end_to_end_sample()
    print(json.dumps(report, indent=2))
    if not all(report["invariants"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
