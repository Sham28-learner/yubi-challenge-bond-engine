"""Fast-vs-reference reconciliation comparing NumPy float64 against Decimal (P6.5)."""

import random
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

import numpy as np

from bondengine.batch.pricer import (
    BatchBondInput,
    batch_price_and_risk,
    batch_solve_yield,
    pack_bond_batch,
)
from bondengine.errors import BondEngineError, ErrorCode
from bondengine.pricing import yield_to_maturity
from bondengine.pricing.reference import _prepare_schedule_and_terms
from bondengine.risk import compute_risk


@dataclass(frozen=True)
class ReconciliationReport:
    """Summary of maximum discrepancies between fast NumPy and Decimal reference paths."""

    count: int
    max_dirty_diff: float
    max_clean_diff: float
    max_yield_diff: float
    max_mod_dur_diff: float
    price_tol: float
    yield_tol: float
    dur_tol: float
    passed: bool
    failures: tuple[dict[str, float | int], ...]


def reconcile_batch_vs_reference(
    items: Sequence[BatchBondInput],
    yields: Sequence[Decimal],
    *,
    sample_size: int | None = None,
    seed: int = 0,
    price_tol: float = 1e-9,
    yield_tol: float = 1e-9,
    dur_tol: float = 1e-8,
) -> ReconciliationReport:
    """Reconcile vectorized NumPy price/yield/duration against exact Decimal reference outputs."""
    if len(items) != len(yields):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "items and yields must have equal length.",
        )

    if sample_size is not None and sample_size < len(items):
        rng = random.Random(seed)
        indices = sorted(rng.sample(range(len(items)), sample_size))
        sub_items = [items[i] for i in indices]
        sub_yields = [yields[i] for i in indices]
    else:
        sub_items = list(items)
        sub_yields = list(yields)

    prepared_items: list[BatchBondInput] = []
    for item in sub_items:
        if item.schedule is not None:
            prepared_items.append(item)
        else:
            _, sched = _prepare_schedule_and_terms(
                item.term_sheet,
                item.settlement_date,
                calendar=item.calendar,
            )
            prepared_items.append(
                BatchBondInput(
                    term_sheet=item.term_sheet,
                    settlement_date=item.settlement_date,
                    schedule=sched,
                    calendar=item.calendar,
                    compounding_frequency=item.compounding_frequency,
                    floating_index_rate=item.floating_index_rate,
                )
            )

    packed = pack_bond_batch(prepared_items)
    y_float = np.asarray([float(y) for y in sub_yields], dtype=np.float64)
    fast_pr = batch_price_and_risk(packed, y_float)
    fast_y = batch_solve_yield(packed, fast_pr.clean_prices, price_type="clean")

    max_dirty = 0.0
    max_clean = 0.0
    max_ytm = 0.0
    max_dur = 0.0
    failures: list[dict[str, float | int]] = []

    for i, (item, y_dec) in enumerate(zip(prepared_items, sub_yields, strict=True)):
        ref_risk = compute_risk(
            item.term_sheet,
            y_dec,
            item.settlement_date,
            schedule=item.schedule,
            calendar=item.calendar,
            compounding_frequency=item.compounding_frequency,
            floating_index_rate=item.floating_index_rate,
        )
        ref_ytm = yield_to_maturity(
            item.term_sheet,
            ref_risk.clean_price,
            item.settlement_date,
            price_type="clean",
            schedule=item.schedule,
            calendar=item.calendar,
            compounding_frequency=item.compounding_frequency,
            floating_index_rate=item.floating_index_rate,
        )

        d_dirty = abs(float(fast_pr.dirty_prices[i]) - float(ref_risk.dirty_price))
        d_clean = abs(float(fast_pr.clean_prices[i]) - float(ref_risk.clean_price))
        d_ytm = abs(float(fast_y.yields[i]) - float(ref_ytm.ytm))
        d_dur = abs(float(fast_pr.modified_duration[i]) - float(ref_risk.modified_duration))

        max_dirty = max(max_dirty, d_dirty)
        max_clean = max(max_clean, d_clean)
        max_ytm = max(max_ytm, d_ytm)
        max_dur = max(max_dur, d_dur)

        if (
            d_dirty > price_tol
            or d_clean > price_tol
            or d_ytm > yield_tol
            or d_dur > dur_tol
            or not bool(fast_y.converged[i])
        ):
            failures.append(
                {
                    "index": i,
                    "dirty_diff": d_dirty,
                    "clean_diff": d_clean,
                    "yield_diff": d_ytm,
                    "dur_diff": d_dur,
                }
            )

    return ReconciliationReport(
        count=len(sub_items),
        max_dirty_diff=max_dirty,
        max_clean_diff=max_clean,
        max_yield_diff=max_ytm,
        max_mod_dur_diff=max_dur,
        price_tol=price_tol,
        yield_tol=yield_tol,
        dur_tol=dur_tol,
        passed=(len(failures) == 0),
        failures=tuple(failures),
    )
