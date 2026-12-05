"""Canonical API request/response schemas and deterministic SHA-256 hashing helpers."""

import hashlib
import json
from datetime import date
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field

from bondengine import __version__
from bondengine.errors import BondEngineError, ErrorCode, WarningItem
from bondengine.marketdata import canonical_decimal_str
from bondengine.terms import (
    AmortizationStep,
    InstrumentType,
    OptionPoint,
    ResetRule,
    StepCoupon,
    TermSheet,
)


def _api_parse_decimal(value: Any) -> Decimal:
    """Parse exact Decimal from str/int/Decimal, or safely stringify JSON numbers at HTTP edge."""
    if isinstance(value, float):
        value = str(value)
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, str)) and not isinstance(value, bool):
        try:
            d = Decimal(value)
        except Exception as exc:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT, f"Invalid numeric value {value!r}."
            ) from exc
        if not d.is_finite():
            raise BondEngineError(ErrorCode.E_INVALID_INPUT, f"Non-finite value {value!r}.")
        return d
    raise BondEngineError(
        ErrorCode.E_INVALID_INPUT, f"Expected numeric value, got {type(value).__name__}."
    )


ApiDecimal = Annotated[Decimal, BeforeValidator(_api_parse_decimal)]


def _to_canonical_json_value(obj: Any) -> Any:
    if isinstance(obj, BaseModel):
        return {k: _to_canonical_json_value(v) for k, v in obj.model_dump().items()}
    if isinstance(obj, Decimal):
        return canonical_decimal_str(obj)
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, Fraction):
        return f"{obj.numerator}/{obj.denominator}"
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {str(k): _to_canonical_json_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_canonical_json_value(v) for v in obj]
    return obj


def canonical_hash(obj: Any) -> str:
    """Compute SHA-256 hex digest over canonical sorted JSON representation."""
    normalized = _to_canonical_json_value(obj)
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def serialize_warnings(items: tuple[WarningItem, ...] | list[WarningItem]) -> list[dict[str, Any]]:
    return [
        {"code": w.code, "message": w.message, "details": w.details or {}}
        for w in items
    ]


class TermSheetInput(BaseModel):
    """HTTP boundary TermSheet accepting strings/ints (and JSON numbers coerced cleanly)."""

    isin: str | None = None
    issuer: str | None = None
    currency: str = "INR"
    instrument_type: InstrumentType = InstrumentType.FIXED
    issue_date: date
    maturity_date: date
    first_coupon_date: date | None = None
    last_coupon_date: date | None = None
    settlement_days: int | None = None
    record_date_days: int | None = None
    face_value: ApiDecimal
    redemption_value: ApiDecimal | None = None
    amortization_schedule: list[dict[str, Any]] = Field(default_factory=list)
    coupon_rate: ApiDecimal | None = None
    step_schedule: list[dict[str, Any]] = Field(default_factory=list)
    benchmark_name: str | None = None
    spread: ApiDecimal | None = None
    reset_rule: ResetRule = ResetRule.IN_ADVANCE
    frequency: int | None = None
    day_count: str | None = None
    business_day_convention: str | None = None
    calendar: str | None = None
    end_of_month: bool = False
    call_schedule: list[dict[str, Any]] = Field(default_factory=list)
    put_schedule: list[dict[str, Any]] = Field(default_factory=list)
    template: str | None = None

    def to_domain(self) -> TermSheet:
        """Convert validated HTTP payload to strict Decimal domain TermSheet."""
        amort = [
            AmortizationStep(
                payment_date=date.fromisoformat(str(a["payment_date"])),
                principal_amount=_api_parse_decimal(a["principal_amount"]),
            )
            for a in self.amortization_schedule
        ]
        steps = [
            StepCoupon(
                effective_date=date.fromisoformat(str(s["effective_date"])),
                coupon_rate=_api_parse_decimal(s["coupon_rate"]),
            )
            for s in self.step_schedule
        ]
        calls = [
            OptionPoint(
                option_date=date.fromisoformat(str(o["option_date"])),
                price=_api_parse_decimal(o["price"]),
            )
            for o in self.call_schedule
        ]
        puts = [
            OptionPoint(
                option_date=date.fromisoformat(str(o["option_date"])),
                price=_api_parse_decimal(o["price"]),
            )
            for o in self.put_schedule
        ]
        return TermSheet(
            isin=self.isin,
            issuer=self.issuer,
            currency=self.currency,
            instrument_type=self.instrument_type,
            issue_date=self.issue_date,
            maturity_date=self.maturity_date,
            first_coupon_date=self.first_coupon_date,
            last_coupon_date=self.last_coupon_date,
            settlement_days=self.settlement_days,
            record_date_days=self.record_date_days,
            face_value=self.face_value,
            redemption_value=self.redemption_value,
            amortization_schedule=amort,
            coupon_rate=self.coupon_rate,
            step_schedule=steps,
            benchmark_name=self.benchmark_name,
            spread=self.spread,
            reset_rule=self.reset_rule,
            frequency=self.frequency,
            day_count=self.day_count,  # type: ignore[arg-type]
            business_day_convention=self.business_day_convention,  # type: ignore[arg-type]
            calendar=self.calendar,
            end_of_month=self.end_of_month,
            call_schedule=calls,
            put_schedule=puts,
            template=self.template,
        )


class ScheduleRequest(BaseModel):
    term_sheet: TermSheetInput


class PriceRequest(BaseModel):
    term_sheet: TermSheetInput
    yield_rate: ApiDecimal
    settlement_date: date
    compounding_frequency: int | None = None
    floating_index_rate: ApiDecimal | None = None
    price_places: int = 6
    include_curve_series: bool = True


class YieldRequest(BaseModel):
    term_sheet: TermSheetInput
    price: ApiDecimal
    settlement_date: date
    price_type: Literal["clean", "dirty"] = "clean"
    compounding_frequency: int | None = None
    floating_index_rate: ApiDecimal | None = None


class RiskRequest(BaseModel):
    term_sheet: TermSheetInput
    yield_rate: ApiDecimal
    settlement_date: date
    shocks_bps: list[ApiDecimal] = Field(
        default_factory=lambda: [
            Decimal(-100),
            Decimal(-50),
            Decimal(-25),
            Decimal(0),
            Decimal(25),
            Decimal(50),
            Decimal(100),
        ]
    )
    compounding_frequency: int | None = None
    floating_index_rate: ApiDecimal | None = None


class MarketDataPointInput(BaseModel):
    tenor_years: ApiDecimal
    rate: ApiDecimal
    frequency: int = 2


class MarketDataValidateRequest(BaseModel):
    snapshot_name: str | None = None
    as_of: date | None = None
    quote_type: Literal["zero", "par"] = "par"
    interpolation: Literal["log_linear", "linear"] = "log_linear"
    source: str = "Uploaded snapshot"
    points: list[MarketDataPointInput] | None = None
    csv_text: str | None = None
    reference_date: date | None = None
    max_age_days: int = 7
    outlier_jump_bps: int = 300


class CurveRequest(MarketDataValidateRequest):
    term_sheet: TermSheetInput | None = None
    settlement_date: date | None = None
    market_price: ApiDecimal | None = None
    price_type: Literal["clean", "dirty"] = "clean"


class BidEntryInput(BaseModel):
    bid_yield: ApiDecimal
    quantity: ApiDecimal
    bidder_id: str = ""


class ElasticityRequest(BaseModel):
    term_sheet: TermSheetInput
    yield_rate: ApiDecimal
    settlement_date: date
    price_basis: Literal["dirty", "clean"] = "dirty"
    demand_mode: Literal["logistic", "empirical", "simulated_book"] = "logistic"
    issue_size: ApiDecimal | None = None
    # Logistic parameters
    d_max: ApiDecimal = Decimal(1000)
    midpoint_yield: ApiDecimal | None = None
    steepness: ApiDecimal = Decimal(150)
    seed: int = 42
    # Empirical / CSV bid book
    bids: list[BidEntryInput] | None = None
    bid_book_csv: str | None = None
    use_sample_bid_book: bool = False


class BatchItemInput(BaseModel):
    term_sheet: TermSheetInput
    settlement_date: date
    yield_rate: ApiDecimal | None = None
    clean_price: ApiDecimal | None = None


class BatchRequest(BaseModel):
    items: list[BatchItemInput] | None = None
    csv_text: str | None = None
    reconcile: bool = True
    reconcile_sample: int = 50


def wrap_response(
    *,
    req_obj: Any,
    payload: dict[str, Any],
    template_name: str | None,
    template_verified: bool | None,
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Attach canonical input_hash, output_hash, engine_version, template metadata, and warnings."""
    body = {
        **payload,
        "engine_version": __version__,
        "template_name": template_name,
        "template_verified": template_verified,
        "warnings": warnings,
    }
    return {
        **body,
        "input_hash": canonical_hash(req_obj),
        "output_hash": canonical_hash(body),
    }
