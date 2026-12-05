"""Configurable Decimal rounding policy for prices, accrued interest, yields, and cash flows."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class RoundingPolicy:
    """Explicit rounding policy applied at presentation/output boundaries (P3.6)."""

    price_places: int = 6
    accrued_places: int = 6
    yield_places: int = 6
    cash_flow_places: int = 4
    rounding_mode: str = ROUND_HALF_UP

    def _quantize(self, value: Decimal, places: int) -> Decimal:
        quantum = Decimal(10) ** (-places)
        return value.quantize(quantum, rounding=self.rounding_mode)

    def round_price(self, value: Decimal) -> Decimal:
        """Round a clean or dirty price according to price_places."""
        return self._quantize(value, self.price_places)

    def round_accrued(self, value: Decimal) -> Decimal:
        """Round accrued interest according to accrued_places."""
        return self._quantize(value, self.accrued_places)

    def round_yield(self, value: Decimal) -> Decimal:
        """Round yield according to yield_places."""
        return self._quantize(value, self.yield_places)

    def round_cash_flow(self, value: Decimal) -> Decimal:
        """Round a cash-flow amount according to cash_flow_places."""
        return self._quantize(value, self.cash_flow_places)
