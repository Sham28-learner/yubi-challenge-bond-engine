"""Calendar-month stepping, stub splitting, ICMA quasi-periods, and record/ex dates."""

import calendar as py_calendar
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

from bondengine.calendars import BusinessCalendar, BusinessDayConvention, adjust_date
from bondengine.daycount.fractions import dcf_act_act_icma
from bondengine.errors import WarningItem


@dataclass(frozen=True)
class UnadjustedPeriod:
    """Raw accrual interval prior to business-day payment adjustment."""

    start: date
    end: date
    is_stub: bool
    stub_side: str | None  # "front", "back", or None


def is_month_end(d: date) -> bool:
    """Return True if d is the last calendar day of its month."""
    return d.day == py_calendar.monthrange(d.year, d.month)[1]


def shift_months(anchor: date, delta_months: int, *, end_of_month: bool) -> date:
    """Shift anchor by delta_months, preserving anchor day or snapping to month-end."""
    total_months = anchor.year * 12 + (anchor.month - 1) + delta_months
    target_year, target_month_idx = divmod(total_months, 12)
    target_month = target_month_idx + 1
    last_day = py_calendar.monthrange(target_year, target_month)[1]
    if end_of_month and is_month_end(anchor):
        target_day = last_day
    else:
        target_day = min(anchor.day, last_day)
    return date(target_year, target_month, target_day)


def _backward_regular_boundaries(
    start: date, end: date, step_months: int, *, end_of_month: bool
) -> list[date]:
    """Generate boundaries stepping backward from end until <= start."""
    boundaries = [end]
    k = 1
    while True:
        prev_dt = shift_months(end, -k * step_months, end_of_month=end_of_month)
        if prev_dt <= start:
            boundaries.append(start)
            break
        boundaries.append(prev_dt)
        k += 1
    boundaries.reverse()
    return boundaries


def build_unadjusted_periods(
    issue_date: date,
    maturity_date: date,
    frequency: int,
    *,
    first_coupon_date: date | None = None,
    last_coupon_date: date | None = None,
    end_of_month: bool = False,
) -> list[UnadjustedPeriod]:
    """Build ordered unadjusted accrual periods handling zero-coupon, EOM, and stubs."""
    if frequency == 0:
        return [UnadjustedPeriod(start=issue_date, end=maturity_date, is_stub=False, stub_side=None)]

    step_months = 12 // frequency
    periods: list[UnadjustedPeriod] = []

    reg_start = first_coupon_date if first_coupon_date is not None else issue_date
    reg_end = last_coupon_date if last_coupon_date is not None else maturity_date

    # Front stub [issue_date, first_coupon_date] when first_coupon_date is given
    if first_coupon_date is not None:
        expected_prev = shift_months(first_coupon_date, -step_months, end_of_month=end_of_month)
        is_front_stub = expected_prev != issue_date
        periods.append(
            UnadjustedPeriod(
                start=issue_date,
                end=first_coupon_date,
                is_stub=is_front_stub,
                stub_side="front" if is_front_stub else None,
            )
        )

    # Regular segment [reg_start, reg_end] (may be empty if first_coupon_date == reg_end)
    if reg_start < reg_end:
        bounds = _backward_regular_boundaries(
            reg_start, reg_end, step_months, end_of_month=end_of_month
        )
        for idx in range(len(bounds) - 1):
            p_start, p_end = bounds[idx], bounds[idx + 1]
            expected_len_start = shift_months(p_end, -step_months, end_of_month=end_of_month)
            is_stub = idx == 0 and first_coupon_date is None and p_start != expected_len_start
            periods.append(
                UnadjustedPeriod(
                    start=p_start,
                    end=p_end,
                    is_stub=is_stub,
                    stub_side="front" if is_stub else None,
                )
            )

    # Back stub [last_coupon_date, maturity_date] when last_coupon_date is given
    if last_coupon_date is not None:
        expected_next = shift_months(last_coupon_date, step_months, end_of_month=end_of_month)
        is_back_stub = expected_next != maturity_date
        periods.append(
            UnadjustedPeriod(
                start=last_coupon_date,
                end=maturity_date,
                is_stub=is_back_stub,
                stub_side="back" if is_back_stub else None,
            )
        )

    return periods


def icma_period_fraction(
    period: UnadjustedPeriod, frequency: int, *, end_of_month: bool
) -> Fraction:
    """Compute exact ACT/ACT ICMA fraction for regular or short/long stub periods."""
    if not period.is_stub:
        return dcf_act_act_icma(
            period.start,
            period.end,
            ref_start=period.start,
            ref_end=period.end,
            frequency=frequency,
        )

    step_months = 12 // frequency
    total = Fraction(0, 1)

    if period.stub_side == "back":
        k = 0
        while True:
            q_lo = shift_months(period.start, k * step_months, end_of_month=end_of_month)
            q_hi = shift_months(period.start, (k + 1) * step_months, end_of_month=end_of_month)
            sub_start = max(period.start, q_lo)
            sub_end = min(period.end, q_hi)
            if sub_start < sub_end:
                total += dcf_act_act_icma(
                    sub_start, sub_end, ref_start=q_lo, ref_end=q_hi, frequency=frequency
                )
            if q_hi >= period.end:
                break
            k += 1
        return total

    # Default / front stub: step quasi-coupon periods backward from period.end
    k = 0
    while True:
        q_hi = shift_months(period.end, -k * step_months, end_of_month=end_of_month)
        q_lo = shift_months(period.end, -(k + 1) * step_months, end_of_month=end_of_month)
        sub_start = max(period.start, q_lo)
        sub_end = min(period.end, q_hi)
        if sub_start < sub_end:
            total += dcf_act_act_icma(
                sub_start, sub_end, ref_start=q_lo, ref_end=q_hi, frequency=frequency
            )
        if q_lo <= period.start:
            break
        k += 1
    return total


def compute_record_and_ex_dates(
    payment_date: date,
    record_date_days: int,
    settlement_days: int,
    calendar: BusinessCalendar,
) -> tuple[date, date, list[WarningItem]]:
    """Compute business-day adjusted record date and ex-date prior to payment_date."""
    warnings: list[WarningItem] = []
    if record_date_days == 0:
        record_date = payment_date
    else:
        raw_record = payment_date - timedelta(days=record_date_days)
        record_date, rec_warns = adjust_date(raw_record, BusinessDayConvention.PRECEDING, calendar)
        warnings.extend(rec_warns)

    ex_date = record_date
    for _ in range(settlement_days):
        prev_day = ex_date - timedelta(days=1)
        ex_date, ex_warns = adjust_date(prev_day, BusinessDayConvention.PRECEDING, calendar)
        warnings.extend(ex_warns)

    return record_date, ex_date, warnings
