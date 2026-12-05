"""Deterministic cash-flow schedule generator for fixed, zero, floating, step, amortizing."""

from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path

from bondengine.calendars import BusinessCalendar, adjust_date, load_calendar
from bondengine.daycount import DayCountConvention, year_fraction
from bondengine.errors import WarningItem
from bondengine.schedule.dates import (
    build_unadjusted_periods,
    compute_record_and_ex_dates,
    icma_period_fraction,
)
from bondengine.schedule.models import AdjustedOptionEvent, BondSchedule, CashFlowPeriod
from bondengine.terms import InstrumentType, TermSheet, resolve_term_sheet

_PRECISION = 28


def _dedupe_warnings(items: list[WarningItem]) -> tuple[WarningItem, ...]:
    seen: set[tuple[str, str]] = set()
    unique: list[WarningItem] = []
    for item in items:
        key = (item.code, item.message)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return tuple(unique)


def _resolve_period_coupon_rate(ts: TermSheet, accrual_start: date) -> Decimal:
    if ts.instrument_type == InstrumentType.ZERO:
        return Decimal(0)
    if ts.instrument_type == InstrumentType.STEP:
        applicable = [s for s in ts.step_schedule if s.effective_date <= accrual_start]
        if applicable:
            return applicable[-1].coupon_rate
        return ts.coupon_rate if ts.coupon_rate is not None else Decimal(0)
    if ts.instrument_type == InstrumentType.FLOATING:
        # Spread-only baseline rate when no floating forward index snapshot is supplied
        return ts.spread if ts.spread is not None else Decimal(0)
    return ts.coupon_rate if ts.coupon_rate is not None else Decimal(0)


def generate_schedule(
    term_sheet: TermSheet,
    *,
    calendar: BusinessCalendar | None = None,
    calendars_dir: Path | None = None,
    templates_dir: Path | None = None,
) -> BondSchedule:
    """Generate a deterministic cash-flow schedule for a TermSheet."""
    ts, tpl, all_warnings = resolve_term_sheet(term_sheet, templates_dir=templates_dir)
    assert ts.frequency is not None
    assert ts.day_count is not None
    assert ts.business_day_convention is not None
    assert ts.calendar is not None
    assert ts.settlement_days is not None
    assert ts.record_date_days is not None
    assert ts.redemption_value is not None

    cal = (
        calendar
        if calendar is not None
        else load_calendar(ts.calendar, calendars_dir=calendars_dir)
    )
    raw_periods = build_unadjusted_periods(
        ts.issue_date,
        ts.maturity_date,
        ts.frequency,
        first_coupon_date=ts.first_coupon_date,
        last_coupon_date=ts.last_coupon_date,
        end_of_month=ts.end_of_month,
    )

    outstanding = ts.face_value
    built_periods: list[CashFlowPeriod] = []
    total_periods = len(raw_periods)

    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for idx, raw in enumerate(raw_periods, start=1):
            pay_date, pay_warns = adjust_date(raw.end, ts.business_day_convention, cal)
            all_warnings.extend(pay_warns)

            rec_date, ex_date, rec_warns = compute_record_and_ex_dates(
                pay_date, ts.record_date_days, ts.settlement_days, cal
            )
            all_warnings.extend(rec_warns)

            if ts.day_count == DayCountConvention.ACT_ACT_ICMA:
                dcf = icma_period_fraction(raw, ts.frequency, end_of_month=ts.end_of_month)
            else:
                dcf = year_fraction(
                    raw.start,
                    raw.end,
                    ts.day_count,
                    is_termination=(idx == total_periods),
                )

            rate = _resolve_period_coupon_rate(ts, raw.start)
            coupon_amt = (
                outstanding * rate * Decimal(dcf.numerator) / Decimal(dcf.denominator)
            )

            principal_pay = Decimal(0)
            if ts.amortization_schedule:
                for step in ts.amortization_schedule:
                    if raw.start < step.payment_date <= raw.end:
                        principal_pay += step.principal_amount
            if idx == total_periods:
                if ts.amortization_schedule:
                    # Pay any remaining unamortized balance (or explicit redemption_value)
                    remaining = outstanding - principal_pay
                    if remaining > Decimal(0):
                        principal_pay += remaining
                else:
                    principal_pay = ts.redemption_value

            built_periods.append(
                CashFlowPeriod(
                    period_index=idx,
                    accrual_start=raw.start,
                    accrual_end=raw.end,
                    payment_date=pay_date,
                    record_date=rec_date,
                    ex_date=ex_date,
                    day_count_fraction=dcf,
                    coupon_rate=rate,
                    principal_outstanding=outstanding,
                    coupon_amount=coupon_amt,
                    principal_payment=principal_pay,
                    total_cash_flow=coupon_amt + principal_pay,
                    is_stub=raw.is_stub,
                    holiday_adjusted=(pay_date != raw.end),
                )
            )
            outstanding -= principal_pay

    call_events: list[AdjustedOptionEvent] = []
    for opt in ts.call_schedule:
        adj_dt, opt_warns = adjust_date(opt.option_date, ts.business_day_convention, cal)
        all_warnings.extend(opt_warns)
        call_events.append(
            AdjustedOptionEvent(
                option_type="call",
                unadjusted_date=opt.option_date,
                adjusted_date=adj_dt,
                price=opt.price,
            )
        )

    put_events: list[AdjustedOptionEvent] = []
    for opt in ts.put_schedule:
        adj_dt, opt_warns = adjust_date(opt.option_date, ts.business_day_convention, cal)
        all_warnings.extend(opt_warns)
        put_events.append(
            AdjustedOptionEvent(
                option_type="put",
                unadjusted_date=opt.option_date,
                adjusted_date=adj_dt,
                price=opt.price,
            )
        )

    return BondSchedule(
        periods=tuple(built_periods),
        call_events=tuple(call_events),
        put_events=tuple(put_events),
        template_name=tpl.name if tpl is not None else None,
        template_verified=tpl.verified if tpl is not None else None,
        warnings=_dedupe_warnings(all_warnings),
    )
