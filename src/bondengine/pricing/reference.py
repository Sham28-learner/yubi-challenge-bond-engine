"""High-precision Decimal/Fraction reference bond pricing engine (P3.1, P3.2, P3.4)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

from bondengine.calendars import BusinessCalendar
from bondengine.daycount import DayCountConvention, year_fraction
from bondengine.daycount.fractions import dcf_act_act_icma
from bondengine.errors import BondEngineError, ErrorCode, WarningItem
from bondengine.pricing.rounding import RoundingPolicy
from bondengine.schedule import BondSchedule, CashFlowPeriod, generate_schedule
from bondengine.schedule.dates import UnadjustedPeriod, icma_period_fraction
from bondengine.terms import InstrumentType, TermSheet, resolve_term_sheet
from bondengine.terms.schema import _parse_exact_decimal

REF_PRECISION = 34


@dataclass(frozen=True)
class PriceResult:
    """Reference pricing output with exact Decimals and provenance metadata."""

    dirty_price: Decimal
    clean_price: Decimal
    accrued_interest: Decimal
    yield_rate: Decimal
    settlement_date: date
    compounding_frequency: int
    periods_remaining: int
    w_fraction: Fraction
    template_name: str | None
    template_verified: bool | None
    warnings: tuple[WarningItem, ...]
    rounded: dict[str, Decimal] | None = None


@dataclass(frozen=True)
class DiscountedFlow:
    """Single future cash flow with its compounding-period exponent tau_k."""

    amount: Decimal
    tau: Decimal


def _fraction_to_decimal(f: Fraction) -> Decimal:
    return Decimal(f.numerator) / Decimal(f.denominator)


def _accrued_fraction(
    period: CashFlowPeriod,
    settlement_date: date,
    day_count: DayCountConvention,
    frequency: int,
    *,
    end_of_month: bool,
) -> Fraction:
    """Compute accrued day-count fraction from period.accrual_start to settlement_date."""
    if settlement_date <= period.accrual_start:
        return Fraction(0, 1)
    if day_count != DayCountConvention.ACT_ACT_ICMA:
        return year_fraction(period.accrual_start, settlement_date, day_count, is_termination=False)
    if not period.is_stub:
        return dcf_act_act_icma(
            period.accrual_start,
            settlement_date,
            ref_start=period.accrual_start,
            ref_end=period.accrual_end,
            frequency=frequency,
        )
    # Stub period under ACT/ACT ICMA: reuse quasi-period splitting from start to settlement
    stub_sub = UnadjustedPeriod(
        start=period.accrual_start,
        end=settlement_date,
        is_stub=True,
        stub_side="front",
    )
    return icma_period_fraction(stub_sub, frequency, end_of_month=end_of_month)


def _prepare_schedule_and_terms(
    term_sheet: TermSheet,
    settlement_date: date,
    *,
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
) -> tuple[TermSheet, BondSchedule]:
    ts, _, _ = resolve_term_sheet(term_sheet, templates_dir=templates_dir)
    if settlement_date < ts.issue_date or settlement_date >= ts.maturity_date:
        raise BondEngineError(
            ErrorCode.E_DATE_ORDER,
            "settlement_date must lie in [issue_date, maturity_date).",
            {
                "settlement_date": settlement_date.isoformat(),
                "issue_date": ts.issue_date.isoformat(),
                "maturity_date": ts.maturity_date.isoformat(),
            },
        )
    sched = (
        schedule
        if schedule is not None
        else generate_schedule(
            ts, calendar=calendar, calendars_dir=calendars_dir, templates_dir=templates_dir
        )
    )
    return ts, sched


def _period_coupon_amount(
    ts: TermSheet, period: CashFlowPeriod, floating_index_rate: Decimal | None
) -> Decimal:
    if ts.instrument_type == InstrumentType.FLOATING and floating_index_rate is not None:
        rate = floating_index_rate + (ts.spread if ts.spread is not None else Decimal(0))
        return (
            period.principal_outstanding
            * rate
            * Decimal(period.day_count_fraction.numerator)
            / Decimal(period.day_count_fraction.denominator)
        )
    return period.coupon_amount


def build_remaining_flows(
    ts: TermSheet,
    sched: BondSchedule,
    settlement_date: date,
    *,
    compounding_frequency: int | None = None,
    floating_index_rate: Decimal | None = None,
    option_cutoff_date: date | None = None,
    option_redemption_price: Decimal | None = None,
) -> tuple[list[DiscountedFlow], Decimal, Fraction, int]:
    """Build discounted cash flows, accrued interest, current-period w, and compounding f."""
    assert ts.frequency is not None
    assert ts.day_count is not None
    assert ts.redemption_value is not None

    if floating_index_rate is not None:
        floating_index_rate = _parse_exact_decimal(floating_index_rate)
    if option_redemption_price is not None:
        option_redemption_price = _parse_exact_decimal(option_redemption_price)

    comp_f = (
        compounding_frequency
        if compounding_frequency is not None
        else (ts.frequency if ts.frequency > 0 else 1)
    )
    if comp_f <= 0:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "compounding_frequency must be positive.",
            {"compounding_frequency": comp_f},
        )

    effective_end = option_cutoff_date if option_cutoff_date is not None else ts.maturity_date
    if effective_end <= settlement_date:
        raise BondEngineError(
            ErrorCode.E_DATE_ORDER,
            "Option or maturity date must be strictly after settlement_date.",
            {"settlement_date": settlement_date.isoformat(), "end_date": effective_end.isoformat()},
        )

    with localcontext() as ctx:
        ctx.prec = REF_PRECISION

        # Zero-coupon bond: single redemption flow, zero accrued interest
        if ts.frequency == 0:
            t_rem = year_fraction(settlement_date, effective_end, ts.day_count, is_termination=True)
            tau = _fraction_to_decimal(t_rem * comp_f)
            redemption = (
                option_redemption_price
                if option_cutoff_date is not None and option_redemption_price is not None
                else ts.redemption_value
            )
            return [DiscountedFlow(amount=redemption, tau=tau)], Decimal(0), t_rem * comp_f, comp_f

        remaining_periods = [p for p in sched.periods if p.accrual_end > settlement_date]
        if not remaining_periods:
            raise BondEngineError(
                ErrorCode.E_DATE_ORDER,
                "No remaining cash-flow periods after settlement_date.",
                {"settlement_date": settlement_date.isoformat()},
            )

        current = remaining_periods[0]
        dcf_elapsed = _accrued_fraction(
            current, settlement_date, ts.day_count, ts.frequency, end_of_month=ts.end_of_month
        )
        curr_coupon = _period_coupon_amount(ts, current, floating_index_rate)
        accrued = Decimal(0)
        if current.day_count_fraction > 0 and dcf_elapsed > 0:
            curr_rate = (
                (floating_index_rate + (ts.spread or Decimal(0)))
                if (ts.instrument_type == InstrumentType.FLOATING and floating_index_rate is not None)
                else current.coupon_rate
            )
            accrued = current.principal_outstanding * curr_rate * _fraction_to_decimal(dcf_elapsed)

        # Remaining fraction of current period in compounding units
        if current.is_stub:
            w_frac = (current.day_count_fraction - dcf_elapsed) * ts.frequency
        elif current.day_count_fraction > 0:
            w_frac = (current.day_count_fraction - dcf_elapsed) / current.day_count_fraction
        else:
            w_frac = Fraction(1, 1)

        w_dec = _fraction_to_decimal(w_frac)
        flows: list[DiscountedFlow] = []

        for k, p in enumerate(remaining_periods):
            if option_cutoff_date is not None and p.accrual_start >= option_cutoff_date:
                break

            coupon_amt = curr_coupon if k == 0 else _period_coupon_amount(ts, p, floating_index_rate)

            if option_cutoff_date is not None and option_cutoff_date < p.accrual_end:
                # Mid-period option exercise: pay accrued from max(start, settle) to cutoff + call/put price
                cutoff_dcf = _accrued_fraction(
                    p, option_cutoff_date, ts.day_count, ts.frequency, end_of_month=ts.end_of_month
                )
                rem_to_cutoff = (
                    (cutoff_dcf - dcf_elapsed) * ts.frequency
                    if p.is_stub
                    else (cutoff_dcf - dcf_elapsed) / p.day_count_fraction
                )
                tau = _fraction_to_decimal(rem_to_cutoff) if k == 0 else w_dec + Decimal(k - 1) + _fraction_to_decimal(
                    cutoff_dcf / p.day_count_fraction
                )
                rate = (
                    (floating_index_rate + (ts.spread or Decimal(0)))
                    if (
                        ts.instrument_type == InstrumentType.FLOATING
                        and floating_index_rate is not None
                    )
                    else p.coupon_rate
                )
                stub_coupon = p.principal_outstanding * rate * _fraction_to_decimal(cutoff_dcf)
                redemp = option_redemption_price if option_redemption_price is not None else p.principal_outstanding
                flows.append(DiscountedFlow(amount=stub_coupon + redemp, tau=tau))
                break

            if option_cutoff_date is not None and option_cutoff_date == p.accrual_end:
                redemp = option_redemption_price if option_redemption_price is not None else p.principal_outstanding
                flows.append(DiscountedFlow(amount=coupon_amt + redemp, tau=w_dec + Decimal(k)))
                break

            flows.append(
                DiscountedFlow(
                    amount=coupon_amt + p.principal_payment,
                    tau=w_dec + Decimal(k),
                )
            )

    return flows, accrued, w_frac, comp_f


def pv_and_derivatives(
    flows: list[DiscountedFlow],
    yield_rate: Decimal,
    compounding_frequency: int,
) -> tuple[Decimal, Decimal, Decimal]:
    """Compute exact Decimal (dirty_price, dP/dy, d2P/dy2) from discounted cash flows."""
    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        f = Decimal(compounding_frequency)
        base = Decimal(1) + yield_rate / f
        if base <= Decimal(0):
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"Yield {yield_rate} implies non-positive compounding base 1 + y/f.",
                {"yield_rate": str(yield_rate), "frequency": compounding_frequency},
            )

        # Use Horner evaluation for regular unit-spaced exponents tau = w + k
        is_unit_spaced = len(flows) >= 1 and all(
            flows[i].tau - flows[0].tau == Decimal(i) for i in range(len(flows))
        )
        if is_unit_spaced and flows[0].tau == Decimal(1):
            pv = Decimal(0)
            for fl in reversed(flows):
                pv = (pv + fl.amount) / base
        else:
            pv = Decimal(0)
            for fl in flows:
                pv += fl.amount * (base ** (-fl.tau))

        dp_dy = Decimal(0)
        d2p_dy2 = Decimal(0)
        for fl in flows:
            pv_k = fl.amount * (base ** (-fl.tau))
            dp_dy -= fl.tau * pv_k / (f * base)
            d2p_dy2 += fl.tau * (fl.tau + Decimal(1)) * pv_k / (f * f * base * base)

        return pv, dp_dy, d2p_dy2


def accrued_interest(
    term_sheet: TermSheet,
    settlement_date: date,
    *,
    schedule: BondSchedule | None = None,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
    floating_index_rate: Decimal | None = None,
) -> Decimal:
    """Compute exact Decimal accrued interest as of settlement_date."""
    ts, sched = _prepare_schedule_and_terms(
        term_sheet,
        settlement_date,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
    )
    _, accrued, _, _ = build_remaining_flows(
        ts, sched, settlement_date, floating_index_rate=floating_index_rate
    )
    return accrued


def price_from_yield(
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
    rounding_policy: RoundingPolicy | None = None,
    option_cutoff_date: date | None = None,
    option_redemption_price: Decimal | None = None,
) -> PriceResult:
    """Compute dirty price, clean price, and accrued interest for a yield."""
    y_dec = _parse_exact_decimal(yield_rate)
    ts, sched = _prepare_schedule_and_terms(
        term_sheet,
        settlement_date,
        schedule=schedule,
        calendar=calendar,
        calendars_dir=calendars_dir,
        templates_dir=templates_dir,
    )
    flows, accrued, w_frac, comp_f = build_remaining_flows(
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
        dirty, _, _ = pv_and_derivatives(flows, y_dec, comp_f)
        clean = dirty - accrued

    rounded = (
        {
            "dirty_price": rounding_policy.round_price(dirty),
            "clean_price": rounding_policy.round_price(clean),
            "accrued_interest": rounding_policy.round_accrued(accrued),
        }
        if rounding_policy is not None
        else None
    )

    return PriceResult(
        dirty_price=dirty,
        clean_price=clean,
        accrued_interest=accrued,
        yield_rate=y_dec,
        settlement_date=settlement_date,
        compounding_frequency=comp_f,
        periods_remaining=len(flows),
        w_fraction=w_frac,
        template_name=sched.template_name,
        template_verified=sched.template_verified,
        warnings=sched.warnings,
        rounded=rounded,
    )
