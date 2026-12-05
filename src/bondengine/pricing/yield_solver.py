"""Deterministic Decimal yield solvers (Newton with Brent fallback) and YTC/YTP/YTW (P3.3, P3.5)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Literal

from bondengine.calendars import BusinessCalendar
from bondengine.errors import BondEngineError, ErrorCode, WarningItem
from bondengine.pricing.reference import (
    REF_PRECISION,
    DiscountedFlow,
    _prepare_schedule_and_terms,
    build_remaining_flows,
    pv_and_derivatives,
)
from bondengine.pricing.rounding import RoundingPolicy
from bondengine.schedule import BondSchedule
from bondengine.terms import TermSheet
from bondengine.terms.schema import _parse_exact_decimal


@dataclass(frozen=True)
class YieldResult:
    """Result from solving yield for a given clean or dirty price."""

    ytm: Decimal
    iterations: int
    method: Literal["newton", "brent"]
    dirty_price: Decimal
    clean_price: Decimal
    accrued_interest: Decimal
    workout_date: date
    workout_type: Literal["maturity", "call", "put"]
    workout_price: Decimal
    template_name: str | None
    template_verified: bool | None
    warnings: tuple[WarningItem, ...]
    rounded: dict[str, Decimal] | None = None


@dataclass(frozen=True)
class YieldToWorstResult:
    """Result from Yield-to-Worst evaluation across maturity and active call dates."""

    worst_yield: Decimal
    workout_date: date
    workout_type: Literal["maturity", "call"]
    workout_price: Decimal
    candidates: tuple[YieldResult, ...]
    warnings: tuple[WarningItem, ...]


def _bracket_yield(
    flows: list[DiscountedFlow],
    dirty_target: Decimal,
    comp_f: int,
) -> tuple[Decimal, Decimal]:
    min_y = -Decimal(comp_f) + Decimal("1e-9")
    lo = max(min_y, Decimal("-0.50"))
    hi = Decimal("1.0")

    def diff(y: Decimal) -> Decimal:
        pv, _, _ = pv_and_derivatives(flows, y, comp_f)
        return pv - dirty_target

    for _ in range(50):
        if diff(lo) >= Decimal(0):
            break
        lo = (lo - Decimal(comp_f)) / Decimal(2)
        if lo <= min_y:
            lo = min_y
            break
    else:
        raise BondEngineError(
            ErrorCode.E_NO_CONVERGENCE,
            "Unable to bracket lower yield bound for target price.",
            {"dirty_target": str(dirty_target)},
        )

    if diff(lo) < Decimal(0):
        raise BondEngineError(
            ErrorCode.E_NO_CONVERGENCE,
            "Target price exceeds maximum bracketable present value.",
            {"dirty_target": str(dirty_target)},
        )

    for _ in range(50):
        if diff(hi) <= Decimal(0):
            return lo, hi
        hi *= Decimal(2)

    raise BondEngineError(
        ErrorCode.E_NO_CONVERGENCE,
        "Unable to bracket upper yield bound for target price.",
        {"dirty_target": str(dirty_target)},
    )


def _brent_solve_decimal(
    flows: list[DiscountedFlow],
    dirty_target: Decimal,
    comp_f: int,
    a: Decimal,
    b: Decimal,
    tol: Decimal,
    max_iter: int,
) -> tuple[Decimal, int]:
    """Pure-Decimal Brent root finder on [a, b] where f(y) = PV(y) - dirty_target."""

    def f(y: Decimal) -> Decimal:
        pv, _, _ = pv_and_derivatives(flows, y, comp_f)
        return pv - dirty_target

    fa, fb = f(a), f(b)
    if fa == Decimal(0):
        return a, 0
    if fb == Decimal(0):
        return b, 0

    c, fc = a, fa
    d = b - a
    e = d

    for it in range(1, max_iter + 1):
        if (fb > 0 and fc > 0) or (fb < 0 and fc < 0):
            c, fc = a, fa
            d = b - a
            e = d
        if abs(fc) < abs(fb):
            a, b, c = b, c, b
            fa, fb, fc = fb, fc, fb

        tol1 = Decimal(2) * Decimal("1e-28") * abs(b) + tol / Decimal(2)
        xm = (c - b) / Decimal(2)
        if abs(xm) <= tol1 or fb == Decimal(0):
            return b, it

        if abs(e) >= tol1 and abs(fa) > abs(fb):
            s = fb / fa
            if a == c:
                p = Decimal(2) * xm * s
                q = Decimal(1) - s
            else:
                q_val = fa / fc
                r_val = fb / fc
                p = s * (Decimal(2) * xm * q_val * (q_val - r_val) - (b - a) * (r_val - Decimal(1)))
                q = (q_val - Decimal(1)) * (r_val - Decimal(1)) * (s - Decimal(1))
            if p > 0:
                q = -q
            p = abs(p)
            cond1 = Decimal(2) * p < min(Decimal(3) * xm * q - abs(tol1 * q), abs(e * q))
            if cond1:
                e = d
                d = p / q
            else:
                d = xm
                e = d
        else:
            d = xm
            e = d

        a, fa = b, fb
        b = b + d if abs(d) > tol1 else (b + tol1 if xm > 0 else b - tol1)
        fb = f(b)

    raise BondEngineError(
        ErrorCode.E_NO_CONVERGENCE,
        f"Brent solver failed to converge within {max_iter} iterations.",
        {"dirty_target": str(dirty_target)},
    )


def _solve_flows_yield(
    flows: list[DiscountedFlow],
    dirty_target: Decimal,
    comp_f: int,
    initial_guess: Decimal,
    tol: Decimal,
    max_iter: int,
) -> tuple[Decimal, int, Literal["newton", "brent"]]:
    lo, hi = _bracket_yield(flows, dirty_target, comp_f)
    y = initial_guess if lo < initial_guess < hi else (lo + hi) / Decimal(2)

    newton_budget = max(10, max_iter // 2)
    for it in range(1, newton_budget + 1):
        pv, dp_dy, _ = pv_and_derivatives(flows, y, comp_f)
        err = pv - dirty_target
        if err == Decimal(0):
            return y, it, "newton"
        if err > Decimal(0):
            lo = y
        else:
            hi = y

        if dp_dy == Decimal(0):
            break
        step = err / dp_dy
        y_next = y - step
        if abs(step) <= tol and abs(err) <= tol * max(Decimal(1), abs(dp_dy)):
            return y_next if lo <= y_next <= hi else y, it, "newton"
        if not (lo < y_next < hi):
            # Fall back to Brent inside the tightest valid bracket
            y_brent, b_iters = _brent_solve_decimal(
                flows, dirty_target, comp_f, lo, hi, tol, max_iter
            )
            return y_brent, it + b_iters, "brent"
        y = y_next

    y_brent, b_iters = _brent_solve_decimal(flows, dirty_target, comp_f, lo, hi, tol, max_iter)
    return y_brent, newton_budget + b_iters, "brent"


def _solve_for_workout(
    term_sheet: TermSheet,
    price: Decimal,
    settlement_date: date,
    *,
    price_type: Literal["clean", "dirty"] = "clean",
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
    rounding_policy: RoundingPolicy | None = None,
    tolerance: Decimal = Decimal("1e-12"),
    max_iterations: int = 100,
    workout_type: Literal["maturity", "call", "put"] = "maturity",
    option_cutoff_date: date | None = None,
    option_redemption_price: Decimal | None = None,
) -> YieldResult:
    px_dec = _parse_exact_decimal(price)
    if px_dec <= Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "Target bond price must be strictly positive.",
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
    assert ts.redemption_value is not None

    flows, accrued, _, comp_f = build_remaining_flows(
        ts,
        sched,
        settlement_date,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
        option_cutoff_date=option_cutoff_date,
        option_redemption_price=option_redemption_price,
    )

    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        if price_type == "clean":
            clean_px = px_dec
            dirty_px = px_dec + accrued
        elif price_type == "dirty":
            dirty_px = px_dec
            clean_px = px_dec - accrued
        else:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"price_type must be 'clean' or 'dirty', got {price_type!r}.",
            )

        if dirty_px <= Decimal(0):
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                "Resulting dirty price must be strictly positive.",
                {"dirty_price": str(dirty_px)},
            )

        guess = ts.coupon_rate if ts.coupon_rate is not None else Decimal("0.05")
        ytm, iters, method = _solve_flows_yield(
            flows, dirty_px, comp_f, guess, tolerance, max_iterations
        )

    w_date = option_cutoff_date if option_cutoff_date is not None else ts.maturity_date
    w_price = (
        option_redemption_price
        if option_cutoff_date is not None and option_redemption_price is not None
        else ts.redemption_value
    )
    rounded = (
        {
            "ytm": rounding_policy.round_yield(ytm),
            "dirty_price": rounding_policy.round_price(dirty_px),
            "clean_price": rounding_policy.round_price(clean_px),
            "accrued_interest": rounding_policy.round_accrued(accrued),
        }
        if rounding_policy is not None
        else None
    )

    return YieldResult(
        ytm=ytm,
        iterations=iters,
        method=method,
        dirty_price=dirty_px,
        clean_price=clean_px,
        accrued_interest=accrued,
        workout_date=w_date,
        workout_type=workout_type,
        workout_price=w_price,
        template_name=sched.template_name,
        template_verified=sched.template_verified,
        warnings=sched.warnings,
        rounded=rounded,
    )


def yield_to_maturity(
    term_sheet: TermSheet,
    price: Decimal,
    settlement_date: date,
    *,
    price_type: Literal["clean", "dirty"] = "clean",
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
    rounding_policy: RoundingPolicy | None = None,
    tolerance: Decimal = Decimal("1e-12"),
    max_iterations: int = 100,
) -> YieldResult:
    """Solve Yield-to-Maturity (YTM) for a given clean or dirty price."""
    return _solve_for_workout(
        term_sheet,
        price,
        settlement_date,
        price_type=price_type,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
        compounding_frequency=compounding_frequency,
        floating_index_rate=floating_index_rate,
        rounding_policy=rounding_policy,
        tolerance=tolerance,
        max_iterations=max_iterations,
        workout_type="maturity",
    )


def _forward_kwargs(kwargs: dict[str, object]) -> dict[str, object]:
    return {k: v for k, v in kwargs.items() if k != "schedule"}


def yield_to_call(
    term_sheet: TermSheet,
    price: Decimal,
    settlement_date: date,
    **kwargs: object,
) -> YieldResult:
    """Solve minimum Yield-to-Call across all active call dates strictly after settlement_date."""
    ts, sched = _prepare_schedule_and_terms(
        term_sheet,
        settlement_date,
        schedule=kwargs.get("schedule"),  # type: ignore[arg-type]
        calendar=kwargs.get("calendar"),  # type: ignore[arg-type]
        calendars_dir=kwargs.get("calendars_dir"),  # type: ignore[arg-type]
        templates_dir=kwargs.get("templates_dir"),  # type: ignore[arg-type]
    )
    active_calls = [c for c in sched.call_events if c.adjusted_date > settlement_date]
    if not active_calls:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "No active call dates strictly after settlement_date.",
            {"settlement_date": settlement_date.isoformat()},
        )
    fwd = _forward_kwargs(kwargs)
    candidates = [
        _solve_for_workout(
            ts,
            price,
            settlement_date,
            schedule=sched,
            workout_type="call",
            option_cutoff_date=c.adjusted_date,
            option_redemption_price=c.price,
            **fwd,  # type: ignore[arg-type]
        )
        for c in active_calls
    ]
    return min(candidates, key=lambda r: r.ytm)


def yield_to_put(
    term_sheet: TermSheet,
    price: Decimal,
    settlement_date: date,
    **kwargs: object,
) -> YieldResult:
    """Solve Yield-to-Put (highest put yield across active put dates after settlement_date)."""
    ts, sched = _prepare_schedule_and_terms(
        term_sheet,
        settlement_date,
        schedule=kwargs.get("schedule"),  # type: ignore[arg-type]
        calendar=kwargs.get("calendar"),  # type: ignore[arg-type]
        calendars_dir=kwargs.get("calendars_dir"),  # type: ignore[arg-type]
        templates_dir=kwargs.get("templates_dir"),  # type: ignore[arg-type]
    )
    active_puts = [p for p in sched.put_events if p.adjusted_date > settlement_date]
    if not active_puts:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "No active put dates strictly after settlement_date.",
            {"settlement_date": settlement_date.isoformat()},
        )
    fwd = _forward_kwargs(kwargs)
    candidates = [
        _solve_for_workout(
            ts,
            price,
            settlement_date,
            schedule=sched,
            workout_type="put",
            option_cutoff_date=p.adjusted_date,
            option_redemption_price=p.price,
            **fwd,  # type: ignore[arg-type]
        )
        for p in active_puts
    ]
    return max(candidates, key=lambda r: r.ytm)


def yield_to_worst(
    term_sheet: TermSheet,
    price: Decimal,
    settlement_date: date,
    **kwargs: object,
) -> YieldToWorstResult:
    """Evaluate maturity and all active call dates; return minimum yield (Yield-to-Worst)."""
    ts, sched = _prepare_schedule_and_terms(
        term_sheet,
        settlement_date,
        schedule=kwargs.get("schedule"),  # type: ignore[arg-type]
        calendar=kwargs.get("calendar"),  # type: ignore[arg-type]
        calendars_dir=kwargs.get("calendars_dir"),  # type: ignore[arg-type]
        templates_dir=kwargs.get("templates_dir"),  # type: ignore[arg-type]
    )
    fwd = _forward_kwargs(kwargs)
    ytm_res = _solve_for_workout(
        ts, price, settlement_date, schedule=sched, workout_type="maturity", **fwd  # type: ignore[arg-type]
    )
    candidates: list[YieldResult] = [ytm_res]

    for c in sched.call_events:
        if c.adjusted_date > settlement_date:
            candidates.append(
                _solve_for_workout(
                    ts,
                    price,
                    settlement_date,
                    schedule=sched,
                    workout_type="call",
                    option_cutoff_date=c.adjusted_date,
                    option_redemption_price=c.price,
                    **fwd,  # type: ignore[arg-type]
                )
            )

    worst = min(candidates, key=lambda r: r.ytm)
    assert worst.workout_type in {"maturity", "call"}
    return YieldToWorstResult(
        worst_yield=worst.ytm,
        workout_date=worst.workout_date,
        workout_type=worst.workout_type,  # type: ignore[arg-type]
        workout_price=worst.workout_price,
        candidates=tuple(candidates),
        warnings=sched.warnings,
    )
