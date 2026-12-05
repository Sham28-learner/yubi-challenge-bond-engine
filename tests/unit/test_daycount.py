"""Hand-checked unit tests for the 7 day-count conventions (P1.1)."""

from datetime import date
from fractions import Fraction

import pytest

from bondengine.daycount import DayCountConvention, year_fraction
from bondengine.errors import BondEngineError


def test_same_date_returns_zero_fraction_for_all_conventions() -> None:
    d = date(2024, 6, 15)
    for conv in DayCountConvention:
        kwargs = (
            {"ref_start": date(2024, 1, 15), "ref_end": date(2024, 7, 15), "frequency": 2}
            if conv == DayCountConvention.ACT_ACT_ICMA
            else {}
        )
        result = year_fraction(d, d, conv, **kwargs)
        assert type(result) is Fraction
        assert result == Fraction(0, 1)


def test_end_before_start_raises_typed_error() -> None:
    with pytest.raises(BondEngineError) as exc:
        year_fraction(date(2024, 5, 2), date(2024, 5, 1), "ACT/365F")
    assert exc.value.code == "E_DATE_ORDER"


def test_unknown_convention_raises_typed_error() -> None:
    with pytest.raises(BondEngineError) as exc:
        year_fraction(date(2024, 1, 1), date(2024, 7, 1), "ACT/999")
    assert exc.value.code == "E_UNKNOWN_CONVENTION"


def test_act_360() -> None:
    # 2024 is leap year: Jan(31)+Feb(29)+Mar(31)+Apr(30)+May(31)+Jun(30) = 182 days
    res = year_fraction(date(2024, 1, 1), date(2024, 7, 1), "ACT/360")
    assert type(res) is Fraction
    assert res == Fraction(182, 360)


def test_act_365f() -> None:
    # Denominator stays 365 even in leap year 2024
    res = year_fraction(date(2024, 1, 1), date(2024, 7, 1), "ACT/365F")
    assert type(res) is Fraction
    assert res == Fraction(182, 365)


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (date(2023, 1, 31), date(2023, 3, 31), Fraction(60, 360)),
        (date(2023, 2, 28), date(2023, 3, 31), Fraction(30, 360)),
        (date(2023, 2, 28), date(2023, 3, 30), Fraction(30, 360)),
        (date(2023, 1, 30), date(2023, 2, 28), Fraction(28, 360)),
        (date(2023, 1, 31), date(2023, 2, 28), Fraction(28, 360)),
        (date(2023, 2, 28), date(2024, 2, 29), Fraction(360, 360)),
        (date(2024, 2, 29), date(2024, 3, 31), Fraction(30, 360)),
    ],
)
def test_30_360_us(start: date, end: date, expected: Fraction) -> None:
    res = year_fraction(start, end, "30/360 US")
    assert type(res) is Fraction
    assert res == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (date(2023, 1, 31), date(2023, 3, 31), Fraction(60, 360)),
        (date(2023, 2, 28), date(2023, 3, 31), Fraction(32, 360)),
        (date(2023, 4, 30), date(2023, 5, 31), Fraction(30, 360)),
        (date(2024, 2, 29), date(2024, 3, 31), Fraction(31, 360)),
    ],
)
def test_30e_360(start: date, end: date, expected: Fraction) -> None:
    res = year_fraction(start, end, "30E/360")
    assert type(res) is Fraction
    assert res == expected


@pytest.mark.parametrize(
    ("start", "end", "is_term", "expected"),
    [
        (date(2024, 2, 29), date(2024, 8, 31), False, Fraction(180, 360)),
        (date(2024, 1, 31), date(2024, 2, 29), False, Fraction(30, 360)),
        (date(2024, 1, 31), date(2024, 2, 29), True, Fraction(29, 360)),
        (date(2023, 2, 28), date(2023, 3, 31), False, Fraction(30, 360)),
    ],
)
def test_30e_360_isda(start: date, end: date, is_term: bool, expected: Fraction) -> None:
    res = year_fraction(start, end, "30E/360 ISDA", is_termination=is_term)
    assert type(res) is Fraction
    assert res == expected


def test_act_act_isda() -> None:
    # Full non-leap year and full leap year both equal exactly 1
    assert year_fraction(date(2023, 1, 1), date(2024, 1, 1), "ACT/ACT ISDA") == Fraction(1, 1)
    assert year_fraction(date(2024, 1, 1), date(2025, 1, 1), "ACT/ACT ISDA") == Fraction(1, 1)

    # Straddling leap 2024 (184 days / 366) and non-leap 2025 (181 days / 365)
    res = year_fraction(date(2024, 7, 1), date(2025, 7, 1), "ACT/ACT ISDA")
    assert type(res) is Fraction
    assert res == Fraction(184, 366) + Fraction(181, 365)


def test_act_act_icma() -> None:
    ref_s, ref_e = date(2024, 1, 15), date(2024, 7, 15)  # 182 actual days
    assert year_fraction(
        ref_s, ref_e, "ACT/ACT ICMA", ref_start=ref_s, ref_end=ref_e, frequency=2
    ) == Fraction(1, 2)
    assert year_fraction(
        ref_s, date(2024, 4, 15), "ACT/ACT ICMA", ref_start=ref_s, ref_end=ref_e, frequency=2
    ) == Fraction(91, 364)
    assert year_fraction(
        date(2024, 5, 15), ref_e, "ACT/ACT ICMA", ref_start=ref_s, ref_end=ref_e, frequency=2
    ) == Fraction(61, 364)


def test_act_act_icma_requires_reference_period_and_frequency() -> None:
    with pytest.raises(BondEngineError) as exc:
        year_fraction(date(2024, 1, 15), date(2024, 4, 15), "ACT/ACT ICMA")
    assert exc.value.code == "E_MISSING_REFERENCE_PERIOD"
