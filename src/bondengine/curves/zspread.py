"""Curve-based pricing and Z-spread solver in exact Decimal (P4.4)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Literal

from bondengine.calendars import BusinessCalendar
from bondengine.curves.zero_curve import ZeroCurve
from bondengine.errors import BondEngineError, ErrorCode, WarningItem
from bondengine.pricing.reference import (
    REF_PRECISION,
    DiscountedFlow,
    _prepare_schedule_and_terms,
    build_remaining_flows,
)
from bondengine.schedule import BondSchedule
from bondengine.terms import TermSheet
from bondengine.terms.schema import _parse_exact_decimal


@dataclass(frozen=True)
class CurvePriceResult:
    """Bond price computed by discounting cash flows on a ZeroCurve + constant Z-spread."""

    dirty_price: Decimal
    clean_price: Decimal
    accrued_interest: Decimal
    spread: Decimal
    settlement_date: date
    curve_as_of: date
    snapshot_hash: str
    warnings: tuple[WarningItem, ...]
    template_name: str | None = None
    template_verified: bool | None = None


@dataclass(frozen=True)
class ZSpreadResult:
    """Result of solving constant Z-spread matching a target clean or dirty market price."""

    z_spread: Decimal
    iterations: int
    dirty_price: Decimal
    clean_price: Decimal
    accrued_interest: Decimal
    curve_as_of: date
    snapshot_hash: str
    warnings: tuple[WarningItem, ...]


def _curve_pv_and_deriv(
    flows: list[DiscountedFlow],
    comp_f: int,
    curve: ZeroCurve,
    spread: Decimal,
) -> tuple[Decimal, Decimal]:
    """Return (dirty_price, dP/ds) on curve + constant continuous spread."""
    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        f_dec = Decimal(comp_f)
        pv = Decimal(0)
        dp_ds = Decimal(0)
        for fl in flows:
            t_years = fl.tau / f_dec
            df = curve.discount_factor(t_years) * (-spread * t_years).exp()
            pv_k = fl.amount * df
            pv += pv_k
            dp_ds -= t_years * pv_k
        return pv, dp_ds


def price_on_curve(
    term_sheet: TermSheet,
    settlement_date: date,
    curve: ZeroCurve,
    *,
    spread: Decimal = Decimal(0),
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
) -> CurvePriceResult:
    """Price a bond by discounting remaining cash flows on a ZeroCurve plus spread."""
    s_dec = _parse_exact_decimal(spread)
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
    dirty, _ = _curve_pv_and_deriv(flows, comp_f, curve, s_dec)
    return CurvePriceResult(
        dirty_price=dirty,
        clean_price=dirty - accrued,
        accrued_interest=accrued,
        spread=s_dec,
        settlement_date=settlement_date,
        curve_as_of=curve.as_of,
        snapshot_hash=curve.snapshot_hash,
        warnings=sched.warnings,
        template_name=sched.template_name,
        template_verified=sched.template_verified,
    )


def solve_z_spread(
    term_sheet: TermSheet,
    price: Decimal,
    settlement_date: date,
    curve: ZeroCurve,
    *,
    price_type: Literal["clean", "dirty"] = "clean",
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
    tolerance: Decimal = Decimal("1e-12"),
    max_iterations: int = 100,
) -> ZSpreadResult:
    """Solve constant continuous Z-spread added to ZeroCurve matching target price."""
    px_dec = _parse_exact_decimal(price)
    if px_dec <= Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "Target price for Z-spread must be strictly positive.",
            {"price": str(px_dec)},
        )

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
        dirty_target = px_dec + accrued if price_type == "clean" else px_dec
        clean_target = px_dec if price_type == "clean" else px_dec - accrued
        if dirty_target <= Decimal(0):
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                "Resulting dirty price must be strictly positive.",
            )

        lo, hi = Decimal("-0.50"), Decimal("0.50")
        for _ in range(40):
            if _curve_pv_and_deriv(flows, comp_f, curve, lo)[0] >= dirty_target:
                break
            lo -= Decimal("0.50")
        for _ in range(40):
            if _curve_pv_and_deriv(flows, comp_f, curve, hi)[0] <= dirty_target:
                break
            hi *= Decimal(2)

        if (
            _curve_pv_and_deriv(flows, comp_f, curve, lo)[0] < dirty_target
            or _curve_pv_and_deriv(flows, comp_f, curve, hi)[0] > dirty_target
        ):
            raise BondEngineError(
                ErrorCode.E_NO_CONVERGENCE,
                "Unable to bracket Z-spread for target price.",
            )

        s = Decimal(0) if lo <= Decimal(0) <= hi else (lo + hi) / Decimal(2)
        iters = 0
        for it in range(1, max_iterations + 1):
            iters = it
            pv, dp_ds = _curve_pv_and_deriv(flows, comp_f, curve, s)
            err = pv - dirty_target
            if abs(err) <= tolerance:
                break
            if err > 0:
                lo = s
            else:
                hi = s
            s_next = s - err / dp_ds if dp_ds != 0 else (lo + hi) / Decimal(2)
            if not (lo < s_next < hi):
                s_next = (lo + hi) / Decimal(2)
            if abs(s_next - s) <= tolerance:
                s = s_next
                break
            s = s_next
        else:
            raise BondEngineError(
                ErrorCode.E_NO_CONVERGENCE,
                f"Z-spread failed to converge within {max_iterations} iterations.",
            )

    return ZSpreadResult(
        z_spread=s,
        iterations=iters,
        dirty_price=dirty_target,
        clean_price=clean_target,
        accrued_interest=accrued,
        curve_as_of=curve.as_of,
        snapshot_hash=curve.snapshot_hash,
        warnings=sched.warnings,
    )
