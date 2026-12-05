"""Term-sheet validation raising typed BondEngineError codes (P2.2)."""

from decimal import Decimal

from bondengine.errors import BondEngineError, ErrorCode
from bondengine.terms.schema import InstrumentType, TermSheet

VALID_FREQUENCIES = frozenset({0, 1, 2, 4, 12})


def _validate_dates(ts: TermSheet) -> None:
    if ts.maturity_date <= ts.issue_date:
        raise BondEngineError(
            ErrorCode.E_DATE_ORDER,
            "maturity_date must be strictly after issue_date.",
            {"issue_date": ts.issue_date.isoformat(), "maturity_date": ts.maturity_date.isoformat()},
        )
    if ts.first_coupon_date is not None and not (
        ts.issue_date < ts.first_coupon_date <= ts.maturity_date
    ):
        raise BondEngineError(
            ErrorCode.E_DATE_ORDER,
            "first_coupon_date must lie in (issue_date, maturity_date].",
            {"first_coupon_date": ts.first_coupon_date.isoformat()},
        )
    if ts.last_coupon_date is not None and not (
        ts.issue_date <= ts.last_coupon_date < ts.maturity_date
    ):
        raise BondEngineError(
            ErrorCode.E_DATE_ORDER,
            "last_coupon_date must lie in [issue_date, maturity_date).",
            {"last_coupon_date": ts.last_coupon_date.isoformat()},
        )
    if (
        ts.first_coupon_date is not None
        and ts.last_coupon_date is not None
        and ts.first_coupon_date > ts.last_coupon_date
    ):
        raise BondEngineError(
            ErrorCode.E_DATE_ORDER,
            "first_coupon_date cannot be after last_coupon_date.",
        )


def _validate_conventions_present(ts: TermSheet) -> None:
    required = ("frequency", "day_count", "business_day_convention", "calendar")
    missing = [name for name in required if getattr(ts, name) is None]
    if missing:
        raise BondEngineError(
            ErrorCode.E_MISSING_FIELD,
            f"Missing required convention fields: {', '.join(missing)}.",
            {"missing_fields": missing},
        )
    if ts.frequency not in VALID_FREQUENCIES:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Unsupported coupon frequency {ts.frequency}; expected one of {sorted(VALID_FREQUENCIES)}.",
            {"frequency": ts.frequency},
        )
    if ts.instrument_type == InstrumentType.ZERO and ts.frequency != 0:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "Zero-coupon bonds must have frequency == 0.",
            {"frequency": ts.frequency},
        )
    if ts.instrument_type != InstrumentType.ZERO and ts.frequency == 0:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Instrument type '{ts.instrument_type.value}' requires positive coupon frequency.",
            {"frequency": ts.frequency},
        )


def _validate_money_and_coupons(ts: TermSheet) -> Decimal:
    if ts.face_value <= Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "face_value must be strictly positive.",
            {"face_value": str(ts.face_value)},
        )
    redemption = ts.redemption_value if ts.redemption_value is not None else ts.face_value
    if redemption < Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "redemption_value cannot be negative.",
            {"redemption_value": str(redemption)},
        )

    if ts.instrument_type in {InstrumentType.FIXED, InstrumentType.AMORTIZING}:
        if ts.coupon_rate is None:
            raise BondEngineError(
                ErrorCode.E_MISSING_FIELD,
                f"coupon_rate is required for instrument_type '{ts.instrument_type.value}'.",
                {"missing_fields": ["coupon_rate"]},
            )
    elif ts.instrument_type == InstrumentType.STEP:
        if not ts.step_schedule:
            raise BondEngineError(
                ErrorCode.E_MISSING_FIELD,
                "step_schedule is required for instrument_type 'step'.",
                {"missing_fields": ["step_schedule"]},
            )
        seen_dates = set()
        for step in ts.step_schedule:
            if not (ts.issue_date <= step.effective_date < ts.maturity_date):
                raise BondEngineError(
                    ErrorCode.E_SCHEDULE_MISMATCH,
                    "Step coupon effective_date must lie in [issue_date, maturity_date).",
                    {"effective_date": step.effective_date.isoformat()},
                )
            if step.effective_date in seen_dates:
                raise BondEngineError(
                    ErrorCode.E_SCHEDULE_MISMATCH,
                    "Duplicate effective_date in step_schedule.",
                    {"effective_date": step.effective_date.isoformat()},
                )
            seen_dates.add(step.effective_date)
    elif ts.instrument_type == InstrumentType.FLOATING:
        missing = [
            f
            for f in ("benchmark_name", "spread")
            if getattr(ts, f) is None or getattr(ts, f) == ""
        ]
        if missing:
            raise BondEngineError(
                ErrorCode.E_MISSING_FIELD,
                f"Floating bond requires: {', '.join(missing)}.",
                {"missing_fields": missing},
            )
    return redemption


def _validate_amortization_and_options(ts: TermSheet, redemption: Decimal) -> None:
    if ts.amortization_schedule:
        total_amort = Decimal(0)
        seen_dates = set()
        for step in ts.amortization_schedule:
            if not (ts.issue_date < step.payment_date <= ts.maturity_date):
                raise BondEngineError(
                    ErrorCode.E_SCHEDULE_MISMATCH,
                    "Amortization payment_date must lie in (issue_date, maturity_date].",
                    {"payment_date": step.payment_date.isoformat()},
                )
            if step.payment_date in seen_dates:
                raise BondEngineError(
                    ErrorCode.E_SCHEDULE_MISMATCH,
                    "Duplicate payment_date in amortization_schedule.",
                    {"payment_date": step.payment_date.isoformat()},
                )
            if step.principal_amount <= Decimal(0):
                raise BondEngineError(
                    ErrorCode.E_INVALID_INPUT,
                    "Amortization principal_amount must be positive.",
                )
            seen_dates.add(step.payment_date)
            total_amort += step.principal_amount

        if total_amort > ts.face_value:
            raise BondEngineError(
                ErrorCode.E_SCHEDULE_MISMATCH,
                "Sum of amortization_schedule principal payments exceeds face_value.",
                {"total_amortized": str(total_amort), "face_value": str(ts.face_value)},
            )
        if (
            ts.instrument_type == InstrumentType.AMORTIZING
            and total_amort != ts.face_value
            and (ts.redemption_value is None or (total_amort + ts.redemption_value) != ts.face_value)
        ):
            raise BondEngineError(
                ErrorCode.E_SCHEDULE_MISMATCH,
                "Amortizing principal payments (plus explicit redemption_value) must equal face_value.",
                {"total_amortized": str(total_amort), "face_value": str(ts.face_value)},
            )
    elif ts.instrument_type == InstrumentType.AMORTIZING:
        raise BondEngineError(
            ErrorCode.E_MISSING_FIELD,
            "amortization_schedule is required for instrument_type 'amortizing'.",
            {"missing_fields": ["amortization_schedule"]},
        )

    for label, schedule in (("call_schedule", ts.call_schedule), ("put_schedule", ts.put_schedule)):
        seen = set()
        for opt in schedule:
            if not (ts.issue_date < opt.option_date <= ts.maturity_date):
                raise BondEngineError(
                    ErrorCode.E_SCHEDULE_MISMATCH,
                    f"{label} option_date must lie in (issue_date, maturity_date].",
                    {"option_date": opt.option_date.isoformat()},
                )
            if opt.option_date in seen:
                raise BondEngineError(
                    ErrorCode.E_SCHEDULE_MISMATCH,
                    f"Duplicate option_date in {label}.",
                    {"option_date": opt.option_date.isoformat()},
                )
            if opt.price <= Decimal(0):
                raise BondEngineError(
                    ErrorCode.E_INVALID_INPUT,
                    f"{label} option price must be positive.",
                )
            seen.add(opt.option_date)


def validate_term_sheet(ts: TermSheet) -> TermSheet:
    """Validate all dates, conventions, money fields, and schedules; return normalized TermSheet."""
    _validate_dates(ts)
    _validate_conventions_present(ts)
    redemption = _validate_money_and_coupons(ts)

    settlement_days = 1 if ts.settlement_days is None else ts.settlement_days
    record_date_days = 15 if ts.record_date_days is None else ts.record_date_days
    if settlement_days < 0 or record_date_days < 0:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "settlement_days and record_date_days must be non-negative.",
        )

    _validate_amortization_and_options(ts, redemption)

    return ts.model_copy(
        update={
            "redemption_value": redemption,
            "settlement_days": settlement_days,
            "record_date_days": record_date_days,
            "step_schedule": sorted(ts.step_schedule, key=lambda s: s.effective_date),
            "amortization_schedule": sorted(
                ts.amortization_schedule, key=lambda a: a.payment_date
            ),
            "call_schedule": sorted(ts.call_schedule, key=lambda o: o.option_date),
            "put_schedule": sorted(ts.put_schedule, key=lambda o: o.option_date),
        }
    )
