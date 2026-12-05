"""Data models for generated bond cash-flow schedules."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction

from bondengine.errors import WarningItem


@dataclass(frozen=True)
class CashFlowPeriod:
    """Single accrual and cash-flow period in a bond schedule."""

    period_index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    record_date: date
    ex_date: date
    day_count_fraction: Fraction
    coupon_rate: Decimal
    principal_outstanding: Decimal
    coupon_amount: Decimal
    principal_payment: Decimal
    total_cash_flow: Decimal
    is_stub: bool
    holiday_adjusted: bool


@dataclass(frozen=True)
class AdjustedOptionEvent:
    """Call or put exercise event with business-day adjusted date."""

    option_type: str
    unadjusted_date: date
    adjusted_date: date
    price: Decimal


@dataclass(frozen=True)
class BondSchedule:
    """Complete deterministic schedule for a validated bond term sheet."""

    periods: tuple[CashFlowPeriod, ...]
    call_events: tuple[AdjustedOptionEvent, ...]
    put_events: tuple[AdjustedOptionEvent, ...]
    template_name: str | None
    template_verified: bool | None
    warnings: tuple[WarningItem, ...]
