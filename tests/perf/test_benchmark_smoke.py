"""Smoke tests for the throughput benchmark harness (P6.2)."""

from bondengine.batch.benchmark import run_benchmark


def test_benchmark_runs_and_reconciles_with_environment_metadata() -> None:
    res = run_benchmark(batch_size=50, warmup_runs=1, measured_runs=3, reconcile_sample=20, seed=42)
    assert res.batch_size == 50
    assert res.pack_bonds_per_sec > 0.0
    assert res.price_risk_bonds_per_sec > 0.0
    assert res.yield_solve_bonds_per_sec > 0.0
    assert res.price_risk_latency.p50_ms <= res.price_risk_latency.p95_ms <= res.price_risk_latency.p99_ms
    assert res.reconcile_passed is True
    assert res.reconcile_max_dirty_diff < 1e-9
    assert res.environment.python_version.startswith("3.12")
