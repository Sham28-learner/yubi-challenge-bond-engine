"""Tests for YAML convention templates and term-sheet resolution (P2.3)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from bondengine.errors import BondEngineError
from bondengine.terms import (
    InstrumentType,
    TermSheet,
    load_convention_template,
    resolve_term_sheet,
)


def test_india_templates_exist_and_are_tagged_unverified() -> None:
    for name in ("india_gsec", "india_tbill", "india_corporate"):
        tpl = load_convention_template(name)
        assert tpl.name == name
        assert tpl.verified is False


def test_resolve_term_sheet_applies_template_defaults_and_emits_warning() -> None:
    ts = TermSheet(
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.0718"),
        template="india_gsec",
    )
    resolved, tpl, warnings = resolve_term_sheet(ts)
    assert tpl is not None
    assert tpl.name == "india_gsec"
    assert resolved.frequency == 2
    assert resolved.calendar == "india_nse"
    assert any(w.code == "W_UNVERIFIED_TEMPLATE" for w in warnings)


def test_explicit_term_sheet_fields_override_template_defaults() -> None:
    ts = TermSheet(
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.0825"),
        frequency=4,
        day_count="ACT/365F",
        template="india_corporate",
    )
    resolved, _, _ = resolve_term_sheet(ts)
    assert resolved.frequency == 4
    assert resolved.day_count == "ACT/365F"


def test_tbill_template_sets_zero_coupon_defaults() -> None:
    ts = TermSheet(
        instrument_type=InstrumentType.ZERO,
        issue_date=date(2025, 1, 10),
        maturity_date=date(2025, 4, 11),
        face_value=Decimal(100),
        template="india_tbill",
    )
    resolved, _, warnings = resolve_term_sheet(ts)
    assert resolved.frequency == 0
    assert resolved.day_count == "ACT/365F"
    assert any(w.code == "W_UNVERIFIED_TEMPLATE" for w in warnings)


def test_unknown_template_raises_typed_error(tmp_path: Path) -> None:
    ts = TermSheet(
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.07"),
        template="does_not_exist",
    )
    with pytest.raises(BondEngineError) as exc:
        resolve_term_sheet(ts, templates_dir=tmp_path)
    assert exc.value.code == "E_UNKNOWN_TEMPLATE"


def test_verified_template_emits_no_unverified_warning(tmp_path: Path) -> None:
    (tmp_path / "verified_custom.yaml").write_text(
        """
name: verified_custom
frequency: 2
day_count: "ACT/ACT ICMA"
business_day_convention: "Following"
calendar: "india_nse"
settlement_days: 1
record_date_days: 15
end_of_month: false
source: "Verified test fixture"
verified: true
""".strip(),
        encoding="utf-8",
    )
    ts = TermSheet(
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.07"),
        template="verified_custom",
    )
    resolved, tpl, warnings = resolve_term_sheet(ts, templates_dir=tmp_path)
    assert tpl is not None and tpl.verified is True
    assert resolved.frequency == 2
    assert warnings == []
