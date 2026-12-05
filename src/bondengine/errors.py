"""Typed error and warning primitives shared across the bond pricing engine."""

from dataclasses import dataclass
from typing import Any


class BondEngineError(Exception):
    """Domain error carrying a stable machine-readable code and message."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class WarningItem:
    """Non-fatal domain warning surfaced alongside engine outputs."""

    code: str
    message: str
    details: dict[str, Any] | None = None
