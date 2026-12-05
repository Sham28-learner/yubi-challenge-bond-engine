"""Term-sheet domain models using exact Decimals (no binary floats)."""

from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from bondengine.calendars import BusinessDayConvention
from bondengine.daycount import DayCountConvention
from bondengine.errors import BondEngineError, ErrorCode


def _parse_exact_decimal(value: Any) -> Decimal:
    """Parse Decimal from Decimal, str, or int; reject binary floats."""
    if isinstance(value, float):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Binary float {value!r} is forbidden in the reference path; use Decimal or str.",
            {"value": repr(value)},
        )
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"Non-finite Decimal {value!r} is not allowed.",
            )
        return value
    if isinstance(value, (int, str)) and not isinstance(value, bool):
        try:
            parsed = Decimal(value)
        except InvalidOperation as exc:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"Invalid decimal string {value!r}.",
                {"value": repr(value)},
            ) from exc
        if not parsed.is_finite():
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"Non-finite Decimal {value!r} is not allowed.",
            )
        return parsed
    raise BondEngineError(
        ErrorCode.E_INVALID_INPUT,
        f"Expected Decimal, int, or numeric string; got {type(value).__name__}.",
    )


ExactDecimal = Annotated[Decimal, BeforeValidator(_parse_exact_decimal)]


class InstrumentType(StrEnum):
    """Supported bond instrument types."""

    FIXED = "fixed"
    ZERO = "zero"
    FLOATING = "floating"
    STEP = "step"
    AMORTIZING = "amortizing"


class ResetRule(StrEnum):
    """Floating-rate coupon reset timing."""

    IN_ADVANCE = "in_advance"
    IN_ARREARS = "in_arrears"


class OptionPoint(BaseModel):
    """Call or put option exercise date and redemption price (per 100 face or absolute)."""

    model_config = ConfigDict(frozen=True)

    option_date: date
    price: ExactDecimal


class AmortizationStep(BaseModel):
    """Scheduled principal repayment on an amortizing bond."""

    model_config = ConfigDict(frozen=True)

    payment_date: date
    principal_amount: ExactDecimal


class StepCoupon(BaseModel):
    """Step-up or step-down coupon rate effective from a given date."""

    model_config = ConfigDict(frozen=True)

    effective_date: date
    coupon_rate: ExactDecimal


class TermSheet(BaseModel):
    """Canonical bond term sheet; convention fields may be omitted when template is supplied."""

    model_config = ConfigDict(frozen=True)

    # Identity
    isin: str | None = None
    issuer: str | None = None
    currency: str = "INR"
    instrument_type: InstrumentType = InstrumentType.FIXED

    # Dates
    issue_date: date
    maturity_date: date
    first_coupon_date: date | None = None
    last_coupon_date: date | None = None
    settlement_days: int | None = None
    record_date_days: int | None = None

    # Money
    face_value: ExactDecimal
    redemption_value: ExactDecimal | None = None
    amortization_schedule: list[AmortizationStep] = Field(default_factory=list)

    # Coupon
    coupon_rate: ExactDecimal | None = None
    step_schedule: list[StepCoupon] = Field(default_factory=list)
    benchmark_name: str | None = None
    spread: ExactDecimal | None = None
    reset_rule: ResetRule = ResetRule.IN_ADVANCE

    # Conventions (optional if resolved via template)
    frequency: int | None = None
    day_count: DayCountConvention | None = None
    business_day_convention: BusinessDayConvention | None = None
    calendar: str | None = None
    end_of_month: bool = False

    # Options
    call_schedule: list[OptionPoint] = Field(default_factory=list)
    put_schedule: list[OptionPoint] = Field(default_factory=list)

    # Optional convention template name
    template: str | None = None
