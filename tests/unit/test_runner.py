"""Unit tests for the end-to-end sample evaluation runner (P8.1)."""

import time

from bondengine.runner import run_end_to_end_sample


def test_end_to_end_sample_runner_passes_invariants_under_budget() -> None:
    t0 = time.perf_counter()
    report = run_end_to_end_sample()
    elapsed = time.perf_counter() - t0

    assert elapsed < 30.0
    assert report["status"] == "ok"
    assert report["invariants"]["par_bond_at_100"] is True
    assert report["invariants"]["yield_price_round_trip_ok"] is True
    assert report["invariants"]["duration_matches_fd"] is True
    assert report["invariants"]["elasticity_negative"] is True
    assert report["invariants"]["revenue_peak_unit_elasticity"] is True
    assert report["invariants"]["batch_reconciliation_passed"] is True
    assert len(report["curve"]["snapshot_hash"]) == 64
