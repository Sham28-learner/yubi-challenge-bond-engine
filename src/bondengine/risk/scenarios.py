"""Parallel yield-shock scenario engine comparing exact repricing vs Taylor approximation (P4.2)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path

from bondengine.calendars import BusinessCalendar
from bondengine.pricing.reference import (
    REF_PRECISION,
    _prepare_schedule_and_terms,
    build_remaining_flows,
    pv_and_derivatives,
)
from bondengine.risk.metrics import compute_risk
from bondengine.schedule import BondSchedule
from bondengine.terms import TermSheet
from bondengine.terms.schema import _parse_exact_decimal


@dataclass(frozen=True)
class ScenarioPoint:
    """Repriced bond outcome under a single parallel yield shock (in basis points)."""

    shock_bps: Decimal
    shocked_yield: Decimal
    dirty_price: Decimal
    clean_price: Decimal
    price_change: Decimal
    pct_change: Decimal
    taylor_approx_change: Decimal


def run_parallel_scenarios(
    term_sheet: TermSheet,
    base_yield: Decimal,
    settlement_date: date,
    shocks_bps: Sequence[Decimal | int | str],
    *,
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
) -> list[ScenarioPoint]:
    """Reprice a bond across parallel yield shifts and compute duration-convexity estimates."""
    y0 = _parse_exact_decimal(base_yield)
    parsed_shocks = [_parse_exact_decimal(s) for s in shocks_bps]

    ts, sched = _prepare_schedule_and_terms(
        term_sheet,
        settlement_date,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
    )
    base_risk = compute_risk(
        ts,
        y0,
        settlement_date,
        schedule=sched,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
    )
    flows, accrued, _, comp_f = build_remaining_flows(
        ts,
        sched,
        settlement_date,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
    )

    results: list[ScenarioPoint] = []
    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        p0 = base_risk.dirty_price
        for shock in parsed_shocks:
            dy = shock / Decimal(10000)
            y_shocked = y0 + dy
            dirty, _, _ = pv_and_derivatives(flows, y_shocked, comp_f)
            clean = dirty - accrued
            diff = dirty - p0
            pct = (diff / p0) * Decimal(100)
            taylor = (
                -base_risk.modified_duration * p0 * dy
                + Decimal("0.5") * base_risk.convexity * p0 * dy * dy
            )
            results.append(
                ScenarioPoint(
                    shock_bps=shock,
                    shocked_yield=y_shocked,
                    dirty_price=dirty,
                    clean_price=clean,
                    price_change=diff,
                    pct_change=pct,
                    taylor_approx_change=taylor,
                )
            )
    return results
