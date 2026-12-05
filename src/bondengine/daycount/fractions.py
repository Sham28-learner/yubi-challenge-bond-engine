"""Exact Fraction day-count conventions (ISDA 2006, ICMA Rule 251, SIA US)."""

import calendar
from collections.abc import Callable
from datetime import date
from enum import StrEnum
from fractions import Fraction

from bondengine.errors import BondEngineError


class DayCountConvention(StrEnum):
    """Supported day-count conventions."""

    THIRTY_360_US = "30/360 US"
    THIRTY_E_360 = "30E/360"
    THIRTY_E_360_ISDA = "30E/360 ISDA"
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"


def _is_last_day_of_feb(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1]


def _thirty_360_fraction(y1: int, m1: int, d1: int, y2: int, m2: int, d2: int) -> Fraction:
    days = 360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)
    return Fraction(days, 360)


def dcf_30_360_us(start: date, end: date) -> Fraction:
    """30/360 US (SIA / QuantLib Thirty360.USA) with February EOM adjustment."""
    d1, d2 = start.day, end.day
    if _is_last_day_of_feb(start) and _is_last_day_of_feb(end):
        d2 = 30
    if _is_last_day_of_feb(start):
        d1 = 30
    if d2 == 31 and d1 >= 30:
        d2 = 30
    if d1 == 31:
        d1 = 30
    return _thirty_360_fraction(start.year, start.month, d1, end.year, end.month, d2)


def dcf_30e_360(start: date, end: date) -> Fraction:
    """30E/360 Eurobond Basis (ISDA 2006 Definitions section 4.16(g))."""
    d1 = 30 if start.day == 31 else start.day
    d2 = 30 if end.day == 31 else end.day
    return _thirty_360_fraction(start.year, start.month, d1, end.year, end.month, d2)


def dcf_30e_360_isda(start: date, end: date, *, is_termination: bool = False) -> Fraction:
    """30E/360 ISDA (ISDA 2006 Definitions section 4.16(h))."""
    d1 = 30 if (start.day == 31 or _is_last_day_of_feb(start)) else start.day
    d2 = 30 if (end.day == 31 or (_is_last_day_of_feb(end) and not is_termination)) else end.day
    return _thirty_360_fraction(start.year, start.month, d1, end.year, end.month, d2)


def dcf_act_360(start: date, end: date) -> Fraction:
    """Actual/360 (ISDA 2006 Definitions section 4.16(e))."""
    return Fraction((end - start).days, 360)


def dcf_act_365f(start: date, end: date) -> Fraction:
    """Actual/365 Fixed (ISDA 2006 Definitions section 4.16(d))."""
    return Fraction((end - start).days, 365)


def dcf_act_act_isda(start: date, end: date) -> Fraction:
    """Actual/Actual ISDA (ISDA 2006 Definitions section 4.16(b)), split by calendar year."""
    total = Fraction(0, 1)
    cursor = start
    for year in range(start.year, end.year + 1):
        year_end = min(end, date(year + 1, 1, 1))
        days_in_year = 366 if calendar.isleap(year) else 365
        total += Fraction((year_end - cursor).days, days_in_year)
        cursor = year_end
    return total


def dcf_act_act_icma(
    start: date,
    end: date,
    *,
    ref_start: date | None,
    ref_end: date | None,
    frequency: int | None,
) -> Fraction:
    """Actual/Actual ICMA (ICMA Rule 251 / ISDA 2006 section 4.16(c)) for one coupon period."""
    if ref_start is None or ref_end is None or frequency is None:
        raise BondEngineError(
            "E_MISSING_REFERENCE_PERIOD",
            "ACT/ACT ICMA requires ref_start, ref_end, and frequency.",
        )
    if frequency <= 0:
        raise BondEngineError(
            "E_INVALID_INPUT",
            "Coupon frequency must be positive.",
            {"frequency": frequency},
        )
    if ref_end <= ref_start:
        raise BondEngineError(
            "E_DATE_ORDER",
            "Reference period end must be strictly after reference period start.",
            {"ref_start": ref_start.isoformat(), "ref_end": ref_end.isoformat()},
        )
    if start < ref_start or end > ref_end:
        raise BondEngineError(
            "E_INVALID_INPUT",
            "ACT/ACT ICMA accrual interval must lie within [ref_start, ref_end].",
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "ref_start": ref_start.isoformat(),
                "ref_end": ref_end.isoformat(),
            },
        )
    return Fraction((end - start).days, frequency * (ref_end - ref_start).days)


_SIMPLE_DISPATCH: dict[DayCountConvention, Callable[[date, date], Fraction]] = {
    DayCountConvention.THIRTY_360_US: dcf_30_360_us,
    DayCountConvention.THIRTY_E_360: dcf_30e_360,
    DayCountConvention.ACT_360: dcf_act_360,
    DayCountConvention.ACT_365F: dcf_act_365f,
    DayCountConvention.ACT_ACT_ISDA: dcf_act_act_isda,
}


def parse_day_count(convention: str | DayCountConvention) -> DayCountConvention:
    """Resolve a convention string or enum to DayCountConvention, else raise E_UNKNOWN_CONVENTION."""
    if isinstance(convention, DayCountConvention):
        return convention
    try:
        return DayCountConvention(convention)
    except ValueError as exc:
        raise BondEngineError(
            "E_UNKNOWN_CONVENTION",
            f"Unknown day-count convention: {convention!r}",
            {"convention": convention},
        ) from exc


def year_fraction(
    start: date,
    end: date,
    convention: str | DayCountConvention,
    *,
    ref_start: date | None = None,
    ref_end: date | None = None,
    frequency: int | None = None,
    is_termination: bool = False,
) -> Fraction:
    """Compute exact Fraction year fraction between start and end for the given convention."""
    conv = parse_day_count(convention)
    if end < start:
        raise BondEngineError(
            "E_DATE_ORDER",
            f"End date {end.isoformat()} cannot precede start date {start.isoformat()}.",
            {"start": start.isoformat(), "end": end.isoformat()},
        )
    if end == start:
        return Fraction(0, 1)

    if conv == DayCountConvention.THIRTY_E_360_ISDA:
        return dcf_30e_360_isda(start, end, is_termination=is_termination)
    if conv == DayCountConvention.ACT_ACT_ICMA:
        return dcf_act_act_icma(
            start, end, ref_start=ref_start, ref_end=ref_end, frequency=frequency
        )
    return _SIMPLE_DISPATCH[conv](start, end)
