"""Unit tests for calendar YAML loader and missing-year warnings (P1.3)."""

from datetime import date
from pathlib import Path

import pytest

from bondengine.calendars import adjust_date, load_calendar
from bondengine.errors import BondEngineError


def test_load_calendar_from_yaml_path(tmp_path: Path) -> None:
    cal_file = tmp_path / "sample_cal.yaml"
    cal_file.write_text(
        """
name: sample_cal
source: "Test fixture"
verified: true
covered_years: [2025]
holidays:
  - date: "2025-01-01"
    name: "New Year"
  - "2025-08-15"
""".strip(),
        encoding="utf-8",
    )
    cal = load_calendar(cal_file)
    assert cal.name == "sample_cal"
    assert cal.verified is True
    assert cal.covered_years == frozenset({2025})
    assert date(2025, 1, 1) in cal.holidays
    assert date(2025, 8, 15) in cal.holidays

    # 2025-08-15 is Friday -> Following moves to Monday 2025-08-18 with no warnings
    adj, warnings = adjust_date(date(2025, 8, 15), "Following", cal)
    assert adj == date(2025, 8, 18)
    assert warnings == []


def test_missing_year_in_loaded_calendar_warns(tmp_path: Path) -> None:
    cal_file = tmp_path / "limited.yaml"
    cal_file.write_text(
        """
name: limited
source: "Test fixture"
verified: false
covered_years: [2025]
holidays: []
""".strip(),
        encoding="utf-8",
    )
    cal = load_calendar(cal_file)
    is_bday, warn = cal.is_business_day(date(2026, 1, 2))  # Friday in uncovered 2026
    assert is_bday is True
    assert warn is not None
    assert warn.code == "W_CALENDAR_YEAR_MISSING"
    assert warn.details == {"calendar": "limited", "year": 2026}


def test_empty_covered_years_warns_on_every_year(tmp_path: Path) -> None:
    cal_file = tmp_path / "empty_years.yaml"
    cal_file.write_text(
        """
name: empty_years
source: "Test fixture"
verified: false
covered_years: []
holidays: []
""".strip(),
        encoding="utf-8",
    )
    cal = load_calendar(cal_file)
    _, warn = cal.is_business_day(date(2025, 6, 10))
    assert warn is not None
    assert warn.code == "W_CALENDAR_YEAR_MISSING"


def test_missing_calendar_file_raises_typed_error(tmp_path: Path) -> None:
    with pytest.raises(BondEngineError) as exc:
        load_calendar("nonexistent_calendar_xyz", calendars_dir=tmp_path)
    assert exc.value.code == "E_CALENDAR_NOT_FOUND"


def test_invalid_calendar_yaml_raises_typed_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text(
        """
name: bad
covered_years: [2025]
holidays:
  - "not-a-date"
""".strip(),
        encoding="utf-8",
    )
    with pytest.raises(BondEngineError) as exc:
        load_calendar(bad_file)
    assert exc.value.code == "E_CALENDAR_INVALID"
