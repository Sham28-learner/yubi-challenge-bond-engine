"""Unit tests for market-data loader, quality checks, and content-hashed snapshots (P4.5, P4.6)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from bondengine.calendars import InMemoryCalendar
from bondengine.curves import price_on_curve
from bondengine.errors import BondEngineError
from bondengine.marketdata import (
    load_market_snapshot,
    snapshot_to_curve,
    validate_market_snapshot,
)
from bondengine.terms import TermSheet


def test_load_json_and_csv_snapshots_produce_identical_hash_and_output(tmp_path: Path) -> None:
    json_path = tmp_path / "curve.json"
    json_path.write_text(
        """
{
  "as_of": "2025-01-15",
  "quote_type": "par",
  "interpolation": "log_linear",
  "source": "Sample test curve",
  "points": [
    {"tenor_years": "2.0", "rate": "0.070", "frequency": 2},
    {"tenor_years": "0.5", "rate": "0.060", "frequency": 2},
    {"tenor_years": "1.0", "rate": "0.0650", "frequency": 2}
  ]
}
""".strip(),
        encoding="utf-8",
    )

    csv_path = tmp_path / "curve.csv"
    csv_path.write_text(
        "tenor_years,rate,frequency\n0.5,0.06,2\n1,0.065,2\n2,0.07,2\n",
        encoding="utf-8",
    )

    snap_json = load_market_snapshot(json_path)
    snap_csv = load_market_snapshot(
        csv_path, as_of=date(2025, 1, 15), quote_type="par", source="Sample test curve"
    )
    assert len(snap_json.snapshot_hash) == 64
    assert snap_json.snapshot_hash == snap_csv.snapshot_hash

    curve_a = snapshot_to_curve(snap_json)
    curve_b = snapshot_to_curve(snap_csv)
    assert curve_a.snapshot_hash == curve_b.snapshot_hash

    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        issue_date=date(2025, 1, 15),
        maturity_date=date(2027, 1, 15),
        face_value=Decimal(100),
        coupon_rate=Decimal("0.07"),
        frequency=2,
        day_count="ACT/ACT ICMA",
        business_day_convention="Unadjusted",
        calendar="weekend_only",
    )
    px_a = price_on_curve(ts, date(2025, 1, 15), curve_a, calendar=cal)
    px_b = price_on_curve(ts, date(2025, 1, 15), curve_b, calendar=cal)
    assert str(px_a.dirty_price) == str(px_b.dirty_price)
    assert px_a.snapshot_hash == px_b.snapshot_hash


def test_quality_checks_warn_on_stale_outlier_and_negative_forward(tmp_path: Path) -> None:
    snap_file = tmp_path / "noisy.json"
    snap_file.write_text(
        """
{
  "as_of": "2024-01-01",
  "quote_type": "zero",
  "interpolation": "linear",
  "points": [
    {"tenor_years": "1", "rate": "0.10"},
    {"tenor_years": "2", "rate": "0.02"}
  ]
}
""".strip(),
        encoding="utf-8",
    )
    snap = load_market_snapshot(snap_file)
    warnings = validate_market_snapshot(
        snap, reference_date=date(2024, 2, 1), max_age_days=7, outlier_jump_bps=300
    )
    codes = {w.code for w in warnings}
    # 1Y=10%, 2Y=2% -> jump = 800 bps (>300), implied fwd = (0.04 - 0.10)/1 = -6% (<0), age=31d (>7)
    assert "W_STALE_MARKET_DATA" in codes
    assert "W_MARKET_DATA_OUTLIER" in codes
    assert "W_NEGATIVE_FORWARD" in codes


def test_sample_curve_data_file_loads_cleanly() -> None:
    snap = load_market_snapshot("sample_par_curve")
    curve = snapshot_to_curve(snap)
    assert len(curve.nodes) >= 4
    assert curve.snapshot_hash == snap.snapshot_hash


def test_duplicate_tenor_in_snapshot_raises_invalid_input(tmp_path: Path) -> None:
    bad = tmp_path / "dup.json"
    bad.write_text(
        """
{
  "as_of": "2025-01-15",
  "quote_type": "zero",
  "points": [
    {"tenor_years": "1", "rate": "0.06"},
    {"tenor_years": "1.0", "rate": "0.065"}
  ]
}
""".strip(),
        encoding="utf-8",
    )
    with pytest.raises(BondEngineError) as exc:
        load_market_snapshot(bad)
    assert exc.value.code == "E_INVALID_INPUT"
