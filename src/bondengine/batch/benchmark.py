"""Throughput benchmark harness recording environment, latency percentiles, and parity (P6.2)."""

import argparse
import json
import os
import platform
import random
import sys
import time
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import Decimal

import numpy as np

from bondengine.batch.pricer import (
    BatchBondInput,
    batch_price_and_risk,
    batch_solve_yield,
    pack_bond_batch,
)
from bondengine.batch.reconcile import reconcile_batch_vs_reference
from bondengine.calendars import InMemoryCalendar
from bondengine.daycount import DayCountConvention
from bondengine.terms import InstrumentType, TermSheet


@dataclass(frozen=True)
class EnvironmentInfo:
    """Recorded hardware and runtime software parameters for benchmark reproducibility."""

    os: str
    machine: str
    processor: str
    cpu_count: int | None
    python_version: str
    numpy_version: str


@dataclass(frozen=True)
class LatencyStats:
    """Latency percentiles in milliseconds across measured batch runs."""

    p50_ms: float
    p95_ms: float
    p99_ms: float
    mean_ms: float


@dataclass(frozen=True)
class BenchmarkResult:
    """Complete measured benchmark output with environment and reconciliation stats."""

    environment: EnvironmentInfo
    seed: int
    batch_size: int
    warmup_runs: int
    measured_runs: int
    pack_ms: float
    pack_bonds_per_sec: float
    price_risk_latency: LatencyStats
    price_risk_bonds_per_sec: float
    yield_solve_latency: LatencyStats
    yield_solve_bonds_per_sec: float
    end_to_end_bonds_per_sec: float
    reconcile_sample_size: int
    reconcile_passed: bool
    reconcile_max_dirty_diff: float
    reconcile_max_yield_diff: float


def _percentile_stats(samples_ms: list[float]) -> LatencyStats:
    arr = np.asarray(samples_ms, dtype=np.float64)
    return LatencyStats(
        p50_ms=float(np.percentile(arr, 50)),
        p95_ms=float(np.percentile(arr, 95)),
        p99_ms=float(np.percentile(arr, 99)),
        mean_ms=float(np.mean(arr)),
    )


def generate_benchmark_portfolio(
    count: int, *, seed: int = 20261205
) -> tuple[list[BatchBondInput], list[Decimal]]:
    """Generate a deterministic diverse fixed-rate bond portfolio for benchmarking."""
    rng = random.Random(seed)
    cal = InMemoryCalendar(name="weekend_only")
    day_counts = [
        DayCountConvention.ACT_ACT_ICMA,
        DayCountConvention.THIRTY_360_US,
        DayCountConvention.ACT_365F,
        DayCountConvention.ACT_360,
    ]
    items: list[BatchBondInput] = []
    yields: list[Decimal] = []

    for _ in range(count):
        tenor_years = rng.randint(1, 15)
        freq = rng.choice([1, 2, 4])
        dc = rng.choice(day_counts)
        coupon_bps = rng.randint(200, 1200)
        yield_bps = rng.randint(100, 1400)
        offset_days = rng.randint(0, 300)

        issue = date(2024, 1, 15)
        maturity = date(2024 + tenor_years, 1, 15)
        settle = min(issue + timedelta(days=offset_days), maturity - timedelta(days=30))

        ts = TermSheet(
            instrument_type=InstrumentType.FIXED,
            issue_date=issue,
            maturity_date=maturity,
            face_value=Decimal(100),
            coupon_rate=Decimal(coupon_bps) / Decimal(10000),
            frequency=freq,
            day_count=dc,
            business_day_convention="Unadjusted",
            calendar="weekend_only",
        )
        items.append(BatchBondInput(term_sheet=ts, settlement_date=settle, calendar=cal))
        yields.append(Decimal(yield_bps) / Decimal(10000))

    return items, yields


def run_benchmark(
    *,
    batch_size: int = 2000,
    warmup_runs: int = 2,
    measured_runs: int = 10,
    reconcile_sample: int = 100,
    seed: int = 20261205,
) -> BenchmarkResult:
    """Execute warm-up, timed packing + NumPy kernel runs, and reference reconciliation."""
    items, yields_dec = generate_benchmark_portfolio(batch_size, seed=seed)
    yields_np = np.asarray([float(y) for y in yields_dec], dtype=np.float64)

    t0 = time.perf_counter()
    packed = pack_bond_batch(items)
    pack_ms = (time.perf_counter() - t0) * 1000.0
    pack_bps = batch_size / (pack_ms / 1000.0)

    pr_out = batch_price_and_risk(packed, yields_np)
    clean_prices = pr_out.clean_prices

    for _ in range(warmup_runs):
        batch_price_and_risk(packed, yields_np)
        batch_solve_yield(packed, clean_prices, price_type="clean")

    pr_times_ms: list[float] = []
    ys_times_ms: list[float] = []
    for _ in range(measured_runs):
        t_a = time.perf_counter()
        batch_price_and_risk(packed, yields_np)
        pr_times_ms.append((time.perf_counter() - t_a) * 1000.0)

        t_b = time.perf_counter()
        batch_solve_yield(packed, clean_prices, price_type="clean")
        ys_times_ms.append((time.perf_counter() - t_b) * 1000.0)

    pr_stats = _percentile_stats(pr_times_ms)
    ys_stats = _percentile_stats(ys_times_ms)

    rec = reconcile_batch_vs_reference(
        items,
        yields_dec,
        sample_size=min(reconcile_sample, batch_size),
        seed=seed,
    )

    env = EnvironmentInfo(
        os=platform.platform(),
        machine=platform.machine(),
        processor=platform.processor() or "unknown",
        cpu_count=os.cpu_count(),
        python_version=sys.version.split()[0],
        numpy_version=np.__version__,
    )

    return BenchmarkResult(
        environment=env,
        seed=seed,
        batch_size=batch_size,
        warmup_runs=warmup_runs,
        measured_runs=measured_runs,
        pack_ms=pack_ms,
        pack_bonds_per_sec=pack_bps,
        price_risk_latency=pr_stats,
        price_risk_bonds_per_sec=batch_size / (pr_stats.mean_ms / 1000.0),
        yield_solve_latency=ys_stats,
        yield_solve_bonds_per_sec=batch_size / (ys_stats.mean_ms / 1000.0),
        end_to_end_bonds_per_sec=batch_size / ((pack_ms + pr_stats.mean_ms) / 1000.0),
        reconcile_sample_size=rec.count,
        reconcile_passed=rec.passed,
        reconcile_max_dirty_diff=rec.max_dirty_diff,
        reconcile_max_yield_diff=rec.max_yield_diff,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Yubi bond pricing batch benchmark.")
    parser.add_argument("--batch-size", type=int, default=2000)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--reconcile-sample", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20261205)
    args = parser.parse_args()

    result = run_benchmark(
        batch_size=args.batch_size,
        measured_runs=args.runs,
        reconcile_sample=args.reconcile_sample,
        seed=args.seed,
    )
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
