"""Analytic Macaulay duration, modified duration, convexity, and DV01 (P4.1)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path

from bondengine.calendars import BusinessCalendar
from bondengine.errors import WarningItem
from bondengine.pricing.reference import (
    REF_PRECISION,
    _prepare_schedule_and_terms,
    build_remaining_flows,
    pv_and_derivatives,
)
from bondengine.schedule import BondSchedule
from bondengine.terms import TermSheet
from bondengine.terms.schema import _parse_exact_decimal


@dataclass(frozen=True)
class RiskMetrics:
    """Exact Decimal fixed-income sensitivity metrics for a bond at a yield."""

    dirty_price: Decimal
    clean_price: Decimal
    accrued_interest: Decimal
    yield_rate: Decimal
    dp_dy: Decimal
    d2p_dy2: Decimal
    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal
    compounding_frequency: int
    template_name: str | None
    template_verified: bool | None
    warnings: tuple[WarningItem, ...]


def compute_risk(
    term_sheet: TermSheet,
    yield_rate: Decimal,
    settlement_date: date,
    *,
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
) -> RiskMetrics:
    """Compute dirty/clean price, dP/dy, Macaulay/modified duration, convexity, and DV01."""
    y_dec = _parse_exact_decimal(yield_rate)
    ts, sched = _prepare_schedule_and_terms(
        term_sheet,
        settlement_date,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
    )
    flows, accrued, _, comp_f = build_remaining_flows(
        ts,
        sched,
        settlement_date,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
    )

    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        dirty, dp_dy, d2p_dy2 = pv_and_derivatives(flows, y_dec, comp_f)
        clean = dirty - accrued
        mod_dur = -dp_dy / dirty
        mac_dur = mod_dur * (Decimal(1) + y_dec / Decimal(comp_f))
        convexity = d2p_dy2 / dirty
        dv01 = mod_dur * dirty * Decimal("0.0001")

    return RiskMetrics(
        dirty_price=dirty,
        clean_price=clean,
        accrued_interest=accrued,
        yield_rate=y_dec,
        dp_dy=dp_dy,
        d2p_dy2=d2p_dy2,
        macaulay_duration=mac_dur,
        modified_duration=mod_dur,
        convexity=convexity,
        dv01=dv01,
        compounding_frequency=comp_f,
        template_name=sched.template_name,
        template_verified=sched.template_verified,
        warnings=sched.warnings,
    )
