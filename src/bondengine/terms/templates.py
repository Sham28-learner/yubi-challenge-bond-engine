"""Data-driven YAML convention template loader and term-sheet resolver (P2.3)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from bondengine.calendars import BusinessDayConvention, parse_business_day_convention
from bondengine.daycount import DayCountConvention, parse_day_count
from bondengine.errors import BondEngineError, ErrorCode, WarningCode, WarningItem
from bondengine.terms.schema import TermSheet
from bondengine.terms.validation import validate_term_sheet

DEFAULT_CONVENTIONS_DIR = Path(__file__).resolve().parent.parent / "data" / "conventions"


@dataclass(frozen=True)
class ConventionTemplate:
    """Convention defaults loaded from YAML with source and verification status."""

    name: str
    frequency: int
    day_count: DayCountConvention
    business_day_convention: BusinessDayConvention
    calendar: str
    settlement_days: int = 1
    record_date_days: int = 15
    end_of_month: bool = False
    source: str = ""
    verified: bool = False


def load_convention_template(
    name: str,
    *,
    templates_dir: Path | None = None,
) -> ConventionTemplate:
    """Load a convention template YAML by name from data/conventions/."""
    base = templates_dir if templates_dir is not None else DEFAULT_CONVENTIONS_DIR
    path = base / f"{name}.yaml"
    if not path.is_file():
        raise BondEngineError(
            ErrorCode.E_UNKNOWN_TEMPLATE,
            f"Convention template {name!r} not found at {path}.",
            {"template": name, "path": str(path)},
        )
    try:
        payload: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise BondEngineError(
            ErrorCode.E_TEMPLATE_INVALID,
            f"Failed to parse convention template {path.name}: {exc}",
            {"template": name},
        ) from exc

    if not isinstance(payload, dict):
        raise BondEngineError(
            ErrorCode.E_TEMPLATE_INVALID,
            f"Convention template {path.name} must be a YAML mapping.",
            {"template": name},
        )

    required = ("frequency", "day_count", "business_day_convention", "calendar")
    missing = [k for k in required if k not in payload]
    if missing:
        raise BondEngineError(
            ErrorCode.E_TEMPLATE_INVALID,
            f"Template {path.name} missing required fields: {', '.join(missing)}.",
            {"template": name, "missing_fields": missing},
        )

    return ConventionTemplate(
        name=str(payload.get("name") or name),
        frequency=int(payload["frequency"]),
        day_count=parse_day_count(str(payload["day_count"])),
        business_day_convention=parse_business_day_convention(
            str(payload["business_day_convention"])
        ),
        calendar=str(payload["calendar"]),
        settlement_days=int(payload.get("settlement_days", 1)),
        record_date_days=int(payload.get("record_date_days", 15)),
        end_of_month=bool(payload.get("end_of_month", False)),
        source=str(payload.get("source", "")),
        verified=bool(payload.get("verified", False)),
    )


def resolve_term_sheet(
    ts: TermSheet,
    *,
    templates_dir: Path | None = None,
) -> tuple[TermSheet, ConventionTemplate | None, list[WarningItem]]:
    """Apply optional YAML convention template defaults, validate, and emit provenance warnings."""
    warnings: list[WarningItem] = []
    tpl: ConventionTemplate | None = None
    merged = ts

    if ts.template is not None:
        tpl = load_convention_template(ts.template, templates_dir=templates_dir)
        updates: dict[str, Any] = {}
        for field_name in (
            "frequency",
            "day_count",
            "business_day_convention",
            "calendar",
            "settlement_days",
            "record_date_days",
        ):
            if getattr(ts, field_name) is None:
                updates[field_name] = getattr(tpl, field_name)
        if "end_of_month" not in ts.model_fields_set:
            updates["end_of_month"] = tpl.end_of_month
        if updates:
            merged = ts.model_copy(update=updates)

        if not tpl.verified:
            warnings.append(
                WarningItem(
                    code=WarningCode.W_UNVERIFIED_TEMPLATE,
                    message=(
                        f"Convention template '{tpl.name}' is marked verified=false "
                        f"({tpl.source or 'unverified source'})."
                    ),
                    details={"template": tpl.name, "verified": False},
                )
            )

    validated = validate_term_sheet(merged)
    return validated, tpl, warnings
