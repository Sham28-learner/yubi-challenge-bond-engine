"""Layered price elasticity of demand, clearing yield, and revenue-peak solver (P5.1, P5.4, P5.5)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Literal

from bondengine.calendars import BusinessCalendar
from bondengine.elasticity.demand import DemandCurve, EmpiricalBidBook, LogisticDemandModel
from bondengine.errors import BondEngineError, ErrorCode, WarningItem
from bondengine.pricing.reference import REF_PRECISION
from bondengine.risk import compute_risk
from bondengine.schedule import BondSchedule
from bondengine.terms import TermSheet
from bondengine.terms.schema import _parse_exact_decimal


@dataclass(frozen=True)
class PriceSensitivityLayer1:
    """Layer 1 exact price-yield sensitivity from the deterministic pricing engine."""

    yield_rate: Decimal
    dirty_price: Decimal
    clean_price: Decimal
    basis_price: Decimal
    price_basis: Literal["dirty", "clean"]
    dp_dy: Decimal
    relative_sensitivity: Decimal  # (dP/dy) / basis_price
    modified_duration: Decimal
    dv01: Decimal
    warnings: tuple[WarningItem, ...]


@dataclass(frozen=True)
class ElasticityResult:
    """Combined Layer 1 + Layer 2 elasticity output."""

    yield_rate: Decimal
    basis_price: Decimal
    price_basis: Literal["dirty", "clean"]
    dp_dy: Decimal
    demand: Decimal
    d_demand_dy: Decimal
    elasticity: Decimal
    revenue: Decimal
    is_simulation: bool
    demand_label: str
    seed: int | None
    headroom: Decimal | None
    warnings: tuple[WarningItem, ...]


@dataclass(frozen=True)
class ClearingYieldResult:
    """Lowest yield at which cumulative demand covers issue_size."""

    covered: bool
    issue_size: Decimal
    clearing_yield: Decimal | None
    demand_at_clearing: Decimal
    shortfall: Decimal
    is_simulation: bool
    demand_label: str


def layer1_price_sensitivity(
    term_sheet: TermSheet,
    yield_rate: Decimal,
    settlement_date: date,
    *,
    price_basis: Literal["dirty", "clean"] = "dirty",
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
) -> PriceSensitivityLayer1:
    """Compute Layer 1 dP/dy and relative price sensitivity from the pricing engine."""
    if price_basis not in {"dirty", "clean"}:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"price_basis must be 'dirty' or 'clean', got {price_basis!r}.",
        )
    risk = compute_risk(
        term_sheet,
        yield_rate,
        settlement_date,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
    )
    basis_px = risk.dirty_price if price_basis == "dirty" else risk.clean_price
    if basis_px <= Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "Basis price must be positive to compute relative sensitivity.",
        )
    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        rel_sens = (
            risk.modified_duration.copy_negate()
            if price_basis == "dirty"
            else risk.dp_dy / basis_px
        )

    return PriceSensitivityLayer1(
        yield_rate=risk.yield_rate,
        dirty_price=risk.dirty_price,
        clean_price=risk.clean_price,
        basis_price=basis_px,
        price_basis=price_basis,
        dp_dy=risk.dp_dy,
        relative_sensitivity=rel_sens,
        modified_duration=risk.modified_duration,
        dv01=risk.dv01,
        warnings=risk.warnings,
    )


def compute_elasticity(
    term_sheet: TermSheet,
    yield_rate: Decimal,
    settlement_date: date,
    demand_curve: DemandCurve,
    *,
    price_basis: Literal["dirty", "clean"] = "dirty",
    issue_size: Decimal | None = None,
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
) -> ElasticityResult:
    """Compute chain-rule price elasticity of demand: eps = (D'(y)/D(y)) / (P'(y)/P(y))."""
    l1 = layer1_price_sensitivity(
        term_sheet,
        yield_rate,
        settlement_date,
        price_basis=price_basis,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
    )
    y_dec = l1.yield_rate
    d_val = demand_curve.demand(y_dec)
    if d_val <= Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Demand is zero at yield {y_dec}; elasticity is undefined.",
            {"yield_rate": str(y_dec)},
        )
    d_prime = demand_curve.d_demand_dy(y_dec)

    headroom: Decimal | None = None
    if issue_size is not None:
        size_dec = _parse_exact_decimal(issue_size)
        headroom = d_val - size_dec

    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        rel_d = d_prime / d_val
        eps = rel_d / l1.relative_sensitivity
        revenue = l1.basis_price * d_val

    return ElasticityResult(
        yield_rate=y_dec,
        basis_price=l1.basis_price,
        price_basis=price_basis,
        dp_dy=l1.dp_dy,
        demand=d_val,
        d_demand_dy=d_prime,
        elasticity=eps,
        revenue=revenue,
        is_simulation=demand_curve.is_simulation,
        demand_label=demand_curve.label,
        seed=demand_curve.seed,
        headroom=headroom,
        warnings=l1.warnings,
    )


def solve_clearing_yield(
    demand_curve: DemandCurve,
    issue_size: Decimal,
) -> ClearingYieldResult:
    """Find the lowest yield at which demand covers issue_size."""
    size_dec = _parse_exact_decimal(issue_size)
    if size_dec <= Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "issue_size must be strictly positive.",
            {"issue_size": str(size_dec)},
        )

    if isinstance(demand_curve, EmpiricalBidBook):
        for pt_y, pt_cum in demand_curve.cumulative_points:
            if pt_cum >= size_dec:
                return ClearingYieldResult(
                    covered=True,
                    issue_size=size_dec,
                    clearing_yield=pt_y,
                    demand_at_clearing=pt_cum,
                    shortfall=Decimal(0),
                    is_simulation=demand_curve.is_simulation,
                    demand_label=demand_curve.label,
                )
        return ClearingYieldResult(
            covered=False,
            issue_size=size_dec,
            clearing_yield=None,
            demand_at_clearing=demand_curve.total_demand,
            shortfall=size_dec - demand_curve.total_demand,
            is_simulation=demand_curve.is_simulation,
            demand_label=demand_curve.label,
        )

    if isinstance(demand_curve, LogisticDemandModel):
        if size_dec >= demand_curve.d_max:
            return ClearingYieldResult(
                covered=False,
                issue_size=size_dec,
                clearing_yield=None,
                demand_at_clearing=demand_curve.d_max,
                shortfall=size_dec - demand_curve.d_max,
                is_simulation=demand_curve.is_simulation,
                demand_label=demand_curve.label,
            )
        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            ratio = demand_curve.d_max / size_dec - Decimal(1)
            y_clear = demand_curve.midpoint_yield - ratio.ln() / demand_curve.steepness
        return ClearingYieldResult(
            covered=True,
            issue_size=size_dec,
            clearing_yield=y_clear,
            demand_at_clearing=demand_curve.demand(y_clear),
            shortfall=Decimal(0),
            is_simulation=demand_curve.is_simulation,
            demand_label=demand_curve.label,
        )

    raise BondEngineError(
        ErrorCode.E_INVALID_INPUT,
        f"Unsupported demand curve type: {type(demand_curve).__name__}",
    )


def solve_revenue_peak_yield(
    term_sheet: TermSheet,
    settlement_date: date,
    demand_curve: LogisticDemandModel,
    *,
    price_basis: Literal["dirty", "clean"] = "dirty",
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
) -> ElasticityResult:
    """Solve yield maximizing issuer proceeds R(y) = P(y) * D(y), where |elasticity| == 1."""

    def g(y: Decimal) -> Decimal:
        # g(y) = R'(y) / R(y) = P'(y)/P(y) + D'(y)/D(y), strictly decreasing in y near peak
        l1 = layer1_price_sensitivity(
            term_sheet,
            y,
            settlement_date,
            price_basis=price_basis,
            schedule=schedule,
            calendar=calendar,
            calendars_dir=calendars_dir,
            templates_dir=templates_dir,
            compounding_frequency=compounding_frequency,
            floating_index_rate=floating_index_rate,
        )
        d_val = demand_curve.demand(y)
        d_prime = demand_curve.d_demand_dy(y)
        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            return l1.relative_sensitivity + d_prime / d_val

    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        lo = demand_curve.midpoint_yield - Decimal("0.20")
        hi = demand_curve.midpoint_yield + Decimal("0.20")
        for _ in range(20):
            if g(lo) > Decimal(0):
                break
            lo -= Decimal("0.10")
        for _ in range(20):
            if g(hi) < Decimal(0):
                break
            hi += Decimal("0.10")

        if g(lo) <= Decimal(0) or g(hi) >= Decimal(0):
            raise BondEngineError(
                ErrorCode.E_NO_CONVERGENCE,
                "No interior revenue peak exists for this steepness/duration pair.",
            )

        for _ in range(100):
            mid = (lo + hi) / Decimal(2)
            g_mid = g(mid)
            if abs(g_mid) < Decimal("1e-18") or (hi - lo) < Decimal("1e-16"):
                break
            if g_mid > Decimal(0):
                lo = mid
            else:
                hi = mid

        y_star = (lo + hi) / Decimal(2)

    return compute_elasticity(
        term_sheet,
        y_star,
        settlement_date,
        demand_curve,
        price_basis=price_basis,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
    )
