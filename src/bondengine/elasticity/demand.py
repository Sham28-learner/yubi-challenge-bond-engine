"""Empirical bid-book and seeded parametric demand curves in yield space (P5.2, P5.3)."""

import csv
import random
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Protocol

from bondengine.errors import BondEngineError, ErrorCode
from bondengine.pricing.reference import REF_PRECISION
from bondengine.terms.schema import _parse_exact_decimal


class DemandCurve(Protocol):
    """Protocol for yield-space bond demand curves D(y)."""

    is_simulation: bool
    label: str
    seed: int | None

    def demand(self, yield_rate: Decimal) -> Decimal:
        """Return total demand D(y) at yield_rate."""

    def d_demand_dy(self, yield_rate: Decimal) -> Decimal:
        """Return derivative D'(y) >= 0 at yield_rate."""


@dataclass(frozen=True)
class BidEntry:
    """Single investor bid in an empirical auction book."""

    bid_yield: Decimal
    quantity: Decimal
    bidder_id: str = ""


@dataclass(frozen=True)
class EmpiricalBidBook:
    """Piecewise-linear cumulative demand curve built from bid-book entries."""

    bids: tuple[BidEntry, ...]
    cumulative_points: tuple[tuple[Decimal, Decimal], ...]
    total_demand: Decimal
    is_simulation: bool = False
    label: str = "empirical"
    seed: int | None = None

    @classmethod
    def from_bids(
        cls,
        bids: Sequence[BidEntry],
        *,
        is_simulation: bool = False,
        label: str = "empirical",
        seed: int | None = None,
    ) -> "EmpiricalBidBook":
        """Aggregate bids sorted by bid_yield into cumulative demand nodes."""
        if not bids:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                "Empirical bid book requires at least one bid.",
            )
        grouped: dict[Decimal, Decimal] = {}
        cleaned: list[BidEntry] = []
        for b in bids:
            y = _parse_exact_decimal(b.bid_yield)
            q = _parse_exact_decimal(b.quantity)
            if q <= Decimal(0):
                raise BondEngineError(
                    ErrorCode.E_INVALID_INPUT,
                    "Bid quantity must be strictly positive.",
                    {"quantity": str(q)},
                )
            cleaned.append(BidEntry(bid_yield=y, quantity=q, bidder_id=b.bidder_id))
            grouped[y] = grouped.get(y, Decimal(0)) + q

        sorted_yields = sorted(grouped)
        cum = Decimal(0)
        pts: list[tuple[Decimal, Decimal]] = []
        for y in sorted_yields:
            cum += grouped[y]
            pts.append((y, cum))

        cleaned.sort(key=lambda item: (item.bid_yield, item.bidder_id))
        return cls(
            bids=tuple(cleaned),
            cumulative_points=tuple(pts),
            total_demand=cum,
            is_simulation=is_simulation,
            label=label,
            seed=seed,
        )

    @classmethod
    def from_csv(cls, path: Path | str) -> "EmpiricalBidBook":
        """Load bids from a CSV file with columns bid_yield, quantity, and optional bidder_id."""
        csv_path = Path(path)
        if not csv_path.is_file():
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"Bid book CSV file not found: {csv_path}",
            )
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None or not {"bid_yield", "quantity"}.issubset(
                set(reader.fieldnames)
            ):
                raise BondEngineError(
                    ErrorCode.E_INVALID_INPUT,
                    "Bid book CSV must contain 'bid_yield' and 'quantity' columns.",
                )
            bids = [
                BidEntry(
                    bid_yield=_parse_exact_decimal(row["bid_yield"]),
                    quantity=_parse_exact_decimal(row["quantity"]),
                    bidder_id=str(row.get("bidder_id", "")),
                )
                for row in reader
            ]
        return cls.from_bids(bids)

    def step_demand(self, yield_rate: Decimal) -> Decimal:
        """Exact discrete cumulative quantity of bids at or below yield_rate."""
        y = _parse_exact_decimal(yield_rate)
        total = Decimal(0)
        for pt_y, pt_cum in self.cumulative_points:
            if pt_y <= y:
                total = pt_cum
            else:
                break
        return total

    def demand(self, yield_rate: Decimal) -> Decimal:
        """Piecewise-linear cumulative demand D(y) across sorted bid-yield nodes."""
        y = _parse_exact_decimal(yield_rate)
        pts = self.cumulative_points
        if y < pts[0][0]:
            return Decimal(0)
        if y >= pts[-1][0]:
            return pts[-1][1]

        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            for i in range(len(pts) - 1):
                y0, d0 = pts[i]
                y1, d1 = pts[i + 1]
                if y0 <= y <= y1:
                    if y == y0:
                        return d0
                    if y == y1:
                        return d1
                    return d0 + (d1 - d0) * (y - y0) / (y1 - y0)
        return pts[-1][1]

    def d_demand_dy(self, yield_rate: Decimal) -> Decimal:
        """Piecewise-linear derivative D'(y) >= 0."""
        y = _parse_exact_decimal(yield_rate)
        pts = self.cumulative_points
        if y < pts[0][0] or y >= pts[-1][0]:
            return Decimal(0)

        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            for i in range(len(pts) - 1):
                y0, d0 = pts[i]
                y1, d1 = pts[i + 1]
                if y0 <= y < y1:
                    return (d1 - d0) / (y1 - y0)
        return Decimal(0)


@dataclass(frozen=True)
class LogisticDemandModel:
    """Seeded parametric logistic demand D(y) = d_max / (1 + exp(-k * (y - y0))), labeled simulation."""

    d_max: Decimal
    midpoint_yield: Decimal
    steepness: Decimal
    seed: int = 0
    is_simulation: bool = True
    label: str = "simulation"

    def __post_init__(self) -> None:
        d_max = _parse_exact_decimal(self.d_max)
        mid = _parse_exact_decimal(self.midpoint_yield)
        k = _parse_exact_decimal(self.steepness)
        if d_max <= Decimal(0) or k <= Decimal(0):
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                "LogisticDemandModel requires d_max > 0 and steepness > 0.",
                {"d_max": str(d_max), "steepness": str(k)},
            )
        object.__setattr__(self, "d_max", d_max)
        object.__setattr__(self, "midpoint_yield", mid)
        object.__setattr__(self, "steepness", k)

    def demand(self, yield_rate: Decimal) -> Decimal:
        """Compute smooth logistic demand D(y) in pure Decimal."""
        y = _parse_exact_decimal(yield_rate)
        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            arg = -self.steepness * (y - self.midpoint_yield)
            if arg > Decimal(200):
                return Decimal(0)
            if arg < Decimal(-200):
                return self.d_max
            return self.d_max / (Decimal(1) + arg.exp())

    def d_demand_dy(self, yield_rate: Decimal) -> Decimal:
        """Exact analytic derivative D'(y) = k * D(y) * (1 - D(y) / d_max)."""
        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            d = self.demand(yield_rate)
            return self.steepness * d * (Decimal(1) - d / self.d_max)


def generate_simulated_bid_book(
    *,
    seed: int,
    num_bids: int = 20,
    center_yield: Decimal = Decimal("0.0725"),
    spread_bps: int = 40,
    total_size: Decimal = Decimal(1000),
) -> EmpiricalBidBook:
    """Generate a deterministic seeded synthetic bid book labeled 'simulation'."""
    if num_bids <= 0 or spread_bps <= 0 or total_size <= Decimal(0):
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "num_bids, spread_bps, and total_size must be positive.",
        )
    center = _parse_exact_decimal(center_yield)
    total = _parse_exact_decimal(total_size)
    rng = random.Random(seed)

    raw_weights = [Decimal(str(round(rng.uniform(0.5, 2.0), 4))) for _ in range(num_bids)]
    weight_sum = sum(raw_weights)
    bids: list[BidEntry] = []

    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        allocated = Decimal(0)
        for i in range(num_bids):
            offset_bps = rng.randint(-spread_bps, spread_bps)
            bid_y = center + Decimal(offset_bps) / Decimal(10000)
            if i == num_bids - 1:
                qty = total - allocated
            else:
                qty = (total * raw_weights[i] / weight_sum).quantize(Decimal("0.01"))
                allocated += qty
            if qty <= Decimal(0):
                qty = Decimal("0.01")
            bids.append(BidEntry(bid_yield=bid_y, quantity=qty, bidder_id=f"SIM-{i + 1:03d}"))

    return EmpiricalBidBook.from_bids(
        bids,
        is_simulation=True,
        label="simulation",
        seed=seed,
    )
