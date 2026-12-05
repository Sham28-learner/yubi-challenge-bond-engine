"""Business-day conventions and calendar adjustment rules (P1.2)."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum
from typing import Protocol

from bondengine.errors import BondEngineError, WarningItem

_MAX_ADJUST_STEPS = 366


class BusinessDayConvention(StrEnum):
    """Supported business-day adjustment conventions."""

    FOLLOWING = "Following"
    MODIFIED_FOLLOWING = "Modified Following"
    PRECEDING = "Preceding"
    UNADJUSTED = "Unadjusted"


class BusinessCalendar(Protocol):
    """Minimal protocol required by business-day adjusters."""

    name: str

    def is_business_day(self, d: date) -> tuple[bool, WarningItem | None]:
        """Return (is_business_day, optional warning if date falls in an uncovered year)."""


@dataclass(frozen=True)
class InMemoryCalendar:
    """Immutable calendar backed by explicit holidays, weekend weekdays, and covered years."""

    name: str
    holidays: frozenset[date] = field(default_factory=frozenset)
    covered_years: frozenset[int] | None = None
    weekend_weekdays: frozenset[int] = field(default_factory=lambda: frozenset({5, 6}))

    def is_business_day(self, d: date) -> tuple[bool, WarningItem | None]:
        warning: WarningItem | None = None
        if self.covered_years is not None and d.year not in self.covered_years:
            warning = WarningItem(
                code="W_CALENDAR_YEAR_MISSING",
                message=(
                    f"Calendar '{self.name}' has no holiday coverage for year {d.year}; "
                    "only weekends are excluded."
                ),
                details={"calendar": self.name, "year": d.year},
            )
        is_bday = (d.weekday() not in self.weekend_weekdays) and (d not in self.holidays)
        return is_bday, warning


def parse_business_day_convention(
    convention: str | BusinessDayConvention,
) -> BusinessDayConvention:
    """Resolve a convention string or enum, else raise E_UNKNOWN_CONVENTION."""
    if isinstance(convention, BusinessDayConvention):
        return convention
    try:
        return BusinessDayConvention(convention)
    except ValueError as exc:
        raise BondEngineError(
            "E_UNKNOWN_CONVENTION",
            f"Unknown business-day convention: {convention!r}",
            {"convention": convention},
        ) from exc


def _step_until_business_day(
    start: date, step_days: int, calendar: BusinessCalendar
) -> tuple[date, list[WarningItem]]:
    cursor = start
    seen_years: set[int] = set()
    warnings: list[WarningItem] = []

    for _ in range(_MAX_ADJUST_STEPS):
        is_bday, warn = calendar.is_business_day(cursor)
        if warn is not None and cursor.year not in seen_years:
            seen_years.add(cursor.year)
            warnings.append(warn)
        if is_bday:
            return cursor, warnings
        cursor += timedelta(days=step_days)

    raise BondEngineError(
        "E_CALENDAR_INVALID",
        f"No business day found within {_MAX_ADJUST_STEPS} days from {start.isoformat()}.",
        {"calendar": calendar.name, "start": start.isoformat()},
    )


def adjust_date(
    d: date,
    convention: str | BusinessDayConvention,
    calendar: BusinessCalendar,
) -> tuple[date, list[WarningItem]]:
    """Adjust a date using the given business-day convention and calendar."""
    conv = parse_business_day_convention(convention)
    if conv == BusinessDayConvention.UNADJUSTED:
        return d, []
    if conv == BusinessDayConvention.FOLLOWING:
        return _step_until_business_day(d, 1, calendar)
    if conv == BusinessDayConvention.PRECEDING:
        return _step_until_business_day(d, -1, calendar)

    # Modified Following: step forward, unless month changes, then step backward.
    forward, fwd_warnings = _step_until_business_day(d, 1, calendar)
    if forward.month == d.month:
        return forward, fwd_warnings
    backward, bwd_warnings = _step_until_business_day(d, -1, calendar)
    # Deduplicate warnings by (code, year) if forward and backward crossed the same uncovered year
    combined: list[WarningItem] = []
    seen: set[tuple[str, int | None]] = set()
    for w in [*fwd_warnings, *bwd_warnings]:
        key = (w.code, w.details.get("year") if w.details else None)
        if key not in seen:
            seen.add(key)
            combined.append(w)
    return backward, combined
