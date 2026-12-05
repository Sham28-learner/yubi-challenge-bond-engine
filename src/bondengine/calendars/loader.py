"""YAML holiday calendar loader with explicit year coverage and source metadata (P1.3)."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from bondengine.calendars.adjusters import InMemoryCalendar
from bondengine.errors import BondEngineError

DEFAULT_CALENDARS_DIR = Path(__file__).resolve().parent.parent / "data" / "calendars"


@dataclass(frozen=True)
class HolidayCalendar(InMemoryCalendar):
    """Calendar loaded from data files with provenance metadata."""

    source: str = ""
    verified: bool = False


def _parse_iso_date(raw: Any, path: Path) -> date:
    if isinstance(raw, date):
        return raw
    if isinstance(raw, dict) and "date" in raw:
        raw = raw["date"]
    if not isinstance(raw, str):
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"Invalid holiday entry {raw!r} in {path.name}.",
            {"path": str(path)},
        )
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"Invalid ISO date {raw!r} in {path.name}.",
            {"path": str(path), "value": raw},
        ) from exc


def _resolve_calendar_path(name_or_path: str | Path, calendars_dir: Path | None) -> Path:
    if isinstance(name_or_path, Path):
        return name_or_path
    candidate = Path(name_or_path)
    if candidate.suffix in {".yaml", ".yml"} or candidate.exists():
        return candidate
    base = calendars_dir if calendars_dir is not None else DEFAULT_CALENDARS_DIR
    return base / f"{name_or_path}.yaml"


def load_calendar(
    name_or_path: str | Path,
    *,
    calendars_dir: Path | None = None,
) -> HolidayCalendar:
    """Load a holiday calendar from a YAML file or calendar identifier."""
    path = _resolve_calendar_path(name_or_path, calendars_dir)
    if not path.is_file():
        raise BondEngineError(
            "E_CALENDAR_NOT_FOUND",
            f"Calendar data file not found: {path}",
            {"calendar": str(name_or_path), "path": str(path)},
        )

    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"Failed to parse YAML calendar {path.name}: {exc}",
            {"path": str(path)},
        ) from exc

    if not isinstance(payload, dict):
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"Calendar YAML must be a mapping in {path.name}.",
            {"path": str(path)},
        )

    if "covered_years" not in payload or not isinstance(payload["covered_years"], list):
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"Calendar {path.name} must define a list 'covered_years'.",
            {"path": str(path)},
        )

    try:
        covered_years = frozenset(int(y) for y in payload["covered_years"])
        weekend_raw = payload.get("weekend_weekdays", [5, 6])
        weekend_weekdays = frozenset(int(w) for w in weekend_raw)
    except (TypeError, ValueError) as exc:
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"Invalid integer in covered_years or weekend_weekdays in {path.name}.",
            {"path": str(path)},
        ) from exc

    if any(w < 0 or w > 6 for w in weekend_weekdays):
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"weekend_weekdays values must be in 0..6 in {path.name}.",
            {"path": str(path)},
        )

    raw_holidays = payload.get("holidays", [])
    if not isinstance(raw_holidays, list):
        raise BondEngineError(
            "E_CALENDAR_INVALID",
            f"'holidays' must be a list in {path.name}.",
            {"path": str(path)},
        )

    holidays = frozenset(_parse_iso_date(item, path) for item in raw_holidays)
    return HolidayCalendar(
        name=str(payload.get("name") or path.stem),
        holidays=holidays,
        covered_years=covered_years,
        weekend_weekdays=weekend_weekdays,
        source=str(payload.get("source", "")),
        verified=bool(payload.get("verified", False)),
    )
