"""Typed error and warning primitives and stable error-code catalog."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    """Canonical machine-readable error codes across all engine modules."""

    E_DATE_ORDER = "E_DATE_ORDER"
    E_UNKNOWN_CONVENTION = "E_UNKNOWN_CONVENTION"
    E_UNKNOWN_TEMPLATE = "E_UNKNOWN_TEMPLATE"
    E_TEMPLATE_INVALID = "E_TEMPLATE_INVALID"
    E_MISSING_FIELD = "E_MISSING_FIELD"
    E_INVALID_INPUT = "E_INVALID_INPUT"
    E_SCHEDULE_MISMATCH = "E_SCHEDULE_MISMATCH"
    E_MISSING_REFERENCE_PERIOD = "E_MISSING_REFERENCE_PERIOD"
    E_CALENDAR_NOT_FOUND = "E_CALENDAR_NOT_FOUND"
    E_CALENDAR_INVALID = "E_CALENDAR_INVALID"
    E_NO_CONVERGENCE = "E_NO_CONVERGENCE"


class WarningCode(StrEnum):
    """Canonical non-fatal warning codes surfaced alongside engine outputs."""

    W_CALENDAR_YEAR_MISSING = "W_CALENDAR_YEAR_MISSING"
    W_UNVERIFIED_TEMPLATE = "W_UNVERIFIED_TEMPLATE"
    W_STALE_MARKET_DATA = "W_STALE_MARKET_DATA"
    W_MARKET_DATA_OUTLIER = "W_MARKET_DATA_OUTLIER"
    W_NEGATIVE_FORWARD = "W_NEGATIVE_FORWARD"


class BondEngineError(Exception):
    """Domain error carrying a stable machine-readable code and message."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = str(code)
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class WarningItem:
    """Non-fatal domain warning surfaced alongside engine outputs."""

    code: str
    message: str
    details: dict[str, Any] | None = None
