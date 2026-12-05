"""Vectorized NumPy fast-path pricer and yield solver (P6.1)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

import numpy as np

from bondengine.calendars import BusinessCalendar, load_calendar
from bondengine.errors import BondEngineError, ErrorCode
from bondengine.pricing.reference import _prepare_schedule_and_terms, build_remaining_flows
from bondengine.schedule import BondSchedule
from bondengine.terms import TermSheet


@dataclass(frozen=True)
class BatchBondInput:
    """Single bond specification for batch packing."""

    term_sheet: TermSheet
    settlement_date: date
    schedule: BondSchedule | None = None
    calendar: BusinessCalendar | None = None
    compounding_frequency: int | None = None
    floating_index_rate: Decimal | None = None


@dataclass(frozen=True)
class PackedBondBatch:
    """Padded 2D NumPy cash-flow and exponent tensors ready for vectorized pricing."""

    count: int
    max_flows: int
    amounts: np.ndarray  # shape (N, M), float64
    taus: np.ndarray  # shape (N, M), float64
    mask: np.ndarray  # shape (N, M), bool
    accrued: np.ndarray  # shape (N,), float64
    freqs: np.ndarray  # shape (N,), float64
    initial_yields: np.ndarray  # shape (N,), float64


@dataclass(frozen=True)
class BatchPriceRiskResult:
    """Vectorized price and risk metrics across a PackedBondBatch."""

    dirty_prices: np.ndarray
    clean_prices: np.ndarray
    accrued_interest: np.ndarray
    dp_dy: np.ndarray
    macaulay_duration: np.ndarray
    modified_duration: np.ndarray
    convexity: np.ndarray
    dv01: np.ndarray


@dataclass(frozen=True)
class BatchYieldResult:
    """Vectorized yield-solver output across a PackedBondBatch."""

    yields: np.ndarray
    dirty_prices: np.ndarray
    clean_prices: np.ndarray
    iterations: int
    converged: np.ndarray


def pack_bond_batch(
    items: Sequence[BatchBondInput],
    *,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
) -> PackedBondBatch:
    """Build schedules/remaining flows on the reference engine and pack into padded NumPy arrays."""
    if not items:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "Batch requires at least one bond.",
        )

    cal_cache: dict[str, BusinessCalendar] = {}
    flow_rows: list[list[tuple[float, float]]] = []
    accrued_list: list[float] = []
    freq_list: list[float] = []
    guess_list: list[float] = []
    max_flows = 0

    for item in items:
        cal = item.calendar
        if cal is None and item.term_sheet.calendar is not None:
            cal_name = item.term_sheet.calendar
            if cal_name not in cal_cache:
                cal_cache[cal_name] = load_calendar(cal_name, calendars_dir=calendars_dir)
            cal = cal_cache[cal_name]

        ts, sched = _prepare_schedule_and_terms(
            item.term_sheet,
            item.settlement_date,
            schedule=item.schedule,
            calendar=cal,
            calendars_dir=calendars_dir,
            templates_dir=templates_dir,
        )
        flows, acc, _, comp_f = build_remaining_flows(
            ts,
            sched,
            item.settlement_date,
            compounding_frequency=item.compounding_frequency,
            floating_index_rate=item.floating_index_rate,
        )
        row = [(float(fl.amount), float(fl.tau)) for fl in flows]
        max_flows = max(max_flows, len(row))
        flow_rows.append(row)
        accrued_list.append(float(acc))
        freq_list.append(float(comp_f))
        guess_list.append(float(ts.coupon_rate) if ts.coupon_rate is not None else 0.05)

    n = len(items)
    amounts = np.zeros((n, max_flows), dtype=np.float64)
    taus = np.zeros((n, max_flows), dtype=np.float64)
    mask = np.zeros((n, max_flows), dtype=bool)

    for i, row in enumerate(flow_rows):
        m = len(row)
        if m:
            amounts[i, :m] = [x[0] for x in row]
            taus[i, :m] = [x[1] for x in row]
            mask[i, :m] = True

    return PackedBondBatch(
        count=n,
        max_flows=max_flows,
        amounts=amounts,
        taus=taus,
        mask=mask,
        accrued=np.asarray(accrued_list, dtype=np.float64),
        freqs=np.asarray(freq_list, dtype=np.float64),
        initial_yields=np.asarray(guess_list, dtype=np.float64),
    )


def _eval_pv_and_derivs(
    packed: PackedBondBatch, yields: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    f = packed.freqs
    base = 1.0 + yields / f
    if np.any(base <= 0.0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "One or more yields imply non-positive 1 + y/f.",
        )
    base_2d = base[:, None]
    # Avoid 0**0 or invalid power on masked slots (taus is 0 there, base > 0)
    df = np.power(base_2d, -packed.taus)
    pv_k = np.where(packed.mask, packed.amounts * df, 0.0)
    dirty = pv_k.sum(axis=1)
    inv_f_base = 1.0 / (f * base)
    dp_dy = -(packed.taus * pv_k).sum(axis=1) * inv_f_base
    d2p_dy2 = (packed.taus * (packed.taus + 1.0) * pv_k).sum(axis=1) * (inv_f_base * inv_f_base)
    return dirty, dp_dy, d2p_dy2


def batch_price_and_risk(
    packed: PackedBondBatch,
    yields: np.ndarray | Sequence[float],
) -> BatchPriceRiskResult:
    """Compute vectorized dirty/clean prices, duration, convexity, and DV01."""
    y_arr = np.asarray(yields, dtype=np.float64)
    if y_arr.shape != (packed.count,):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Expected yields shape ({packed.count},), got {y_arr.shape}.",
        )
    dirty, dp_dy, d2p_dy2 = _eval_pv_and_derivs(packed, y_arr)
    clean = dirty - packed.accrued
    mod_dur = -dp_dy / dirty
    mac_dur = mod_dur * (1.0 + y_arr / packed.freqs)
    convexity = d2p_dy2 / dirty
    dv01 = mod_dur * dirty * 1e-4
    return BatchPriceRiskResult(
        dirty_prices=dirty,
        clean_prices=clean,
        accrued_interest=packed.accrued.copy(),
        dp_dy=dp_dy,
        macaulay_duration=mac_dur,
        modified_duration=mod_dur,
        convexity=convexity,
        dv01=dv01,
    )


def batch_solve_yield(
    packed: PackedBondBatch,
    target_prices: np.ndarray | Sequence[float],
    *,
    price_type: Literal["clean", "dirty"] = "clean",
    tol: float = 1e-11,
    max_iter: int = 40,
) -> BatchYieldResult:
    """Vectorized Newton-Raphson yield solver with masked bisection fallback."""
    px = np.asarray(target_prices, dtype=np.float64)
    if px.shape != (packed.count,):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Expected target_prices shape ({packed.count},), got {px.shape}.",
        )
    if np.any(px <= 0.0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "All target prices must be strictly positive.",
        )

    if price_type == "clean":
        clean_target = px
        dirty_target = px + packed.accrued
    elif price_type == "dirty":
        dirty_target = px
        clean_target = px - packed.accrued
    else:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"price_type must be 'clean' or 'dirty', got {price_type!r}.",
        )

    if np.any(dirty_target <= 0.0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "Resulting dirty prices must be strictly positive.",
        )

    f = packed.freqs
    lo = np.maximum(-f + 1e-6, -0.50)
    hi = np.full(packed.count, 1.0, dtype=np.float64)

    # Vectorized bracket expansion
    for _ in range(30):
        pv_lo, _, _ = _eval_pv_and_derivs(packed, lo)
        need_lower = pv_lo < dirty_target
        if not np.any(need_lower):
            break
        lo = np.where(need_lower, np.maximum(-f + 1e-8, 0.5 * (lo - f)), lo)

    for _ in range(30):
        pv_hi, _, _ = _eval_pv_and_derivs(packed, hi)
        need_higher = pv_hi > dirty_target
        if not np.any(need_higher):
            break
        hi = np.where(need_higher, hi * 2.0, hi)

    y = np.where((packed.initial_yields > lo) & (packed.initial_yields < hi), packed.initial_yields, 0.5 * (lo + hi))
    converged = np.zeros(packed.count, dtype=bool)
    iters_used = 0

    for it in range(1, max_iter + 1):
        iters_used = it
        pv, dp_dy, _ = _eval_pv_and_derivs(packed, y)
        err = pv - dirty_target
        lo = np.where(err > 0.0, np.maximum(lo, y), lo)
        hi = np.where(err < 0.0, np.minimum(hi, y), hi)

        safe_dp = np.where(dp_dy != 0.0, dp_dy, 1.0)
        step = np.where(dp_dy != 0.0, err / safe_dp, 0.0)
        newly_done = (np.abs(err) <= tol * np.maximum(1.0, np.abs(dirty_target))) | (
            (np.abs(step) <= tol) & (dp_dy != 0.0)
        )
        converged |= newly_done
        if np.all(converged):
            break

        cand = y - step
        use_newton = (dp_dy != 0.0) & (cand > lo) & (cand < hi)
        y_next = np.where(use_newton, cand, 0.5 * (lo + hi))
        y = np.where(converged, y, y_next)

    return BatchYieldResult(
        yields=y,
        dirty_prices=dirty_target,
        clean_prices=clean_target,
        iterations=iters_used,
        converged=converged,
    )
