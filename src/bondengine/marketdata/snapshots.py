"""Market-data snapshot loader, quality validation, and SHA-256 content hashing (P4.5, P4.6)."""

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from bondengine.curves import (
    InterpolationMethod,
    ParQuote,
    ZeroCurve,
    bootstrap_zero_curve,
)
from bondengine.errors import BondEngineError, ErrorCode, WarningCode, WarningItem
from bondengine.terms.schema import _parse_exact_decimal

DEFAULT_CURVES_DIR = Path(__file__).resolve().parent.parent / "data" / "curves"


@dataclass(frozen=True)
class CurvePoint:
    """Single canonical market quote on a curve snapshot."""

    tenor_years: Decimal
    rate: Decimal
    frequency: int = 2


@dataclass(frozen=True)
class MarketSnapshot:
    """Content-hashed immutable market-data snapshot."""

    as_of: date
    quote_type: Literal["zero", "par"]
    interpolation: InterpolationMethod
    points: tuple[CurvePoint, ...]
    source: str
    snapshot_hash: str


def canonical_decimal_str(value: Decimal) -> str:
    """Normalize Decimal to a stable non-scientific canonical string for hashing."""
    if value == Decimal(0):
        return "0"
    norm = value.normalize()
    text = format(norm, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def compute_snapshot_hash(
    *,
    as_of: date,
    quote_type: str,
    interpolation: InterpolationMethod,
    points: tuple[CurvePoint, ...],
    source: str,
) -> str:
    """Compute deterministic SHA-256 hex digest over canonical snapshot JSON."""
    payload = {
        "as_of": as_of.isoformat(),
        "quote_type": quote_type,
        "interpolation": interpolation.value,
        "source": source,
        "points": [
            {
                "tenor_years": canonical_decimal_str(p.tenor_years),
                "rate": canonical_decimal_str(p.rate),
                "frequency": p.frequency,
            }
            for p in points
        ],
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _normalize_points(raw_points: list[dict[str, Any]]) -> tuple[CurvePoint, ...]:
    if not raw_points:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "Market snapshot must contain at least one curve point.",
        )
    parsed: list[CurvePoint] = []
    for item in raw_points:
        tenor = _parse_exact_decimal(item["tenor_years"])
        rate = _parse_exact_decimal(item["rate"])
        freq = int(item.get("frequency", 2))
        if tenor <= Decimal(0) or freq <= 0:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                "Curve point tenor_years and frequency must be positive.",
                {"tenor_years": str(tenor), "frequency": freq},
            )
        parsed.append(CurvePoint(tenor_years=tenor, rate=rate, frequency=freq))

    parsed.sort(key=lambda p: p.tenor_years)
    for i in range(1, len(parsed)):
        if parsed[i].tenor_years == parsed[i - 1].tenor_years:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"Duplicate tenor_years {parsed[i].tenor_years} in market snapshot.",
            )
    return tuple(parsed)


def _resolve_snapshot_path(name_or_path: str | Path, curves_dir: Path | None) -> Path:
    if isinstance(name_or_path, Path):
        return name_or_path
    candidate = Path(name_or_path)
    if candidate.suffix.lower() in {".json", ".csv"} or candidate.exists():
        return candidate
    base = curves_dir if curves_dir is not None else DEFAULT_CURVES_DIR
    return base / f"{name_or_path}.json"


def load_market_snapshot(
    name_or_path: str | Path,
    *,
    as_of: date | None = None,
    quote_type: Literal["zero", "par"] = "zero",
    interpolation: InterpolationMethod = InterpolationMethod.LOG_LINEAR,
    source: str = "",
    curves_dir: Path | None = None,
) -> MarketSnapshot:
    """Load and content-hash a market-data curve snapshot from JSON or CSV."""
    path = _resolve_snapshot_path(name_or_path, curves_dir)
    if not path.is_file():
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Market snapshot file not found: {path}",
            {"path": str(path)},
        )

    suffix = path.suffix.lower()
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        snap_as_of = date.fromisoformat(data["as_of"])
        snap_qt = data.get("quote_type", quote_type)
        snap_interp = InterpolationMethod(data.get("interpolation", interpolation.value))
        snap_source = str(data.get("source", source))
        points = _normalize_points(list(data["points"]))
    elif suffix == ".csv":
        if as_of is None:
            raise BondEngineError(
                ErrorCode.E_MISSING_FIELD,
                "as_of date is required when loading CSV curve snapshots without metadata.",
            )
        with path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            rows = [dict(row) for row in reader]
        snap_as_of = as_of
        snap_qt = quote_type
        snap_interp = interpolation
        snap_source = source
        points = _normalize_points(rows)
    else:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"Unsupported market snapshot extension {suffix!r}; expected .json or .csv.",
        )

    if snap_qt not in {"zero", "par"}:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            f"quote_type must be 'zero' or 'par', got {snap_qt!r}.",
        )

    snap_hash = compute_snapshot_hash(
        as_of=snap_as_of,
        quote_type=snap_qt,
        interpolation=snap_interp,
        points=points,
        source=snap_source,
    )
    return MarketSnapshot(
        as_of=snap_as_of,
        quote_type=snap_qt,
        interpolation=snap_interp,
        points=points,
        source=snap_source,
        snapshot_hash=snap_hash,
    )


def snapshot_to_curve(snapshot: MarketSnapshot) -> ZeroCurve:
    """Convert a validated MarketSnapshot into a ZeroCurve preserving snapshot_hash."""
    if snapshot.quote_type == "par":
        quotes = [
            ParQuote(tenor_years=p.tenor_years, par_rate=p.rate, frequency=p.frequency)
            for p in snapshot.points
        ]
        curve = bootstrap_zero_curve(
            snapshot.as_of,
            quotes,
            interpolation=snapshot.interpolation,
            source=snapshot.source,
        )
        return ZeroCurve(
            as_of=curve.as_of,
            nodes=curve.nodes,
            interpolation=curve.interpolation,
            source=curve.source,
            snapshot_hash=snapshot.snapshot_hash,
        )

    return ZeroCurve.from_zero_points(
        as_of=snapshot.as_of,
        points=[(p.tenor_years, p.rate) for p in snapshot.points],
        interpolation=snapshot.interpolation,
        source=snapshot.source,
        snapshot_hash=snapshot.snapshot_hash,
    )


def validate_market_snapshot(
    snapshot: MarketSnapshot,
    *,
    reference_date: date | None = None,
    max_age_days: int = 7,
    outlier_jump_bps: int = 300,
) -> list[WarningItem]:
    """Run stale-date, outlier jump, and negative-forward quality checks on a snapshot."""
    warnings: list[WarningItem] = []

    if reference_date is not None:
        age_days = (reference_date - snapshot.as_of).days
        if age_days > max_age_days:
            warnings.append(
                WarningItem(
                    code=WarningCode.W_STALE_MARKET_DATA,
                    message=(
                        f"Market snapshot as_of {snapshot.as_of.isoformat()} is {age_days} days "
                        f"older than reference date {reference_date.isoformat()}."
                    ),
                    details={"as_of": snapshot.as_of.isoformat(), "age_days": age_days},
                )
            )

    jump_threshold = Decimal(outlier_jump_bps) / Decimal(10000)
    for i, pt in enumerate(snapshot.points):
        if pt.rate < Decimal("-0.05") or pt.rate > Decimal("0.50"):
            warnings.append(
                WarningItem(
                    code=WarningCode.W_MARKET_DATA_OUTLIER,
                    message=f"Rate {pt.rate} at {pt.tenor_years}Y is outside [-5%, 50%].",
                    details={"tenor_years": str(pt.tenor_years), "rate": str(pt.rate)},
                )
            )
        if i > 0:
            prev = snapshot.points[i - 1]
            if abs(pt.rate - prev.rate) > jump_threshold:
                warnings.append(
                    WarningItem(
                        code=WarningCode.W_MARKET_DATA_OUTLIER,
                        message=(
                            f"Adjacent tenor jump of {abs(pt.rate - prev.rate)} between "
                            f"{prev.tenor_years}Y and {pt.tenor_years}Y exceeds {outlier_jump_bps} bps."
                        ),
                        details={
                            "from_tenor": str(prev.tenor_years),
                            "to_tenor": str(pt.tenor_years),
                        },
                    )
                )

    curve = snapshot_to_curve(snapshot)
    for i in range(1, len(curve.nodes)):
        t_prev = curve.nodes[i - 1].tenor_years
        t_curr = curve.nodes[i].tenor_years
        fwd = curve.forward_rate(t_prev, t_curr)
        if fwd < Decimal(0):
            warnings.append(
                WarningItem(
                    code=WarningCode.W_NEGATIVE_FORWARD,
                    message=(
                        f"Negative implied forward rate {fwd:.6f} between "
                        f"{t_prev}Y and {t_curr}Y."
                    ),
                    details={"t1": str(t_prev), "t2": str(t_curr), "forward_rate": str(fwd)},
                )
            )

    return warnings
