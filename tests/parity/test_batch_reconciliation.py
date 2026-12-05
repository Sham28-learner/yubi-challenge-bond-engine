"""Fast-vs-reference reconciliation across 2,000 random bonds (P6.5, M6)."""

import random
from datetime import date, timedelta
from decimal import Decimal

import numpy as np

from bondengine.batch import BatchBondInput, reconcile_batch_vs_reference
from bondengine.calendars import InMemoryCalendar
from bondengine.daycount import DayCountConvention
from bondengine.terms import InstrumentType, TermSheet


def test_reconcile_2000_random_bonds_within_tight_tolerance() -> None:
    rng = random.Random(20261205)
    cal = InMemoryCalendar(name="weekend_only")
    day_counts = [
        DayCountConvention.ACT_ACT_ICMA,
        DayCountConvention.THIRTY_360_US,
        DayCountConvention.ACT_365F,
        DayCountConvention.ACT_360,
    ]
    items: list[BatchBondInput] = []
    yields: list[Decimal] = []

    for _ in range(2000):
        tenor_years = rng.randint(1, 10)
        freq = rng.choice([1, 2, 4])
        dc = rng.choice(day_counts)
        coupon_bps = rng.randint(100, 1400)
        yield_bps = rng.randint(-100, 1800)
        offset_days = rng.randint(0, 300)

        issue = date(2024, 1, 15)
        maturity = date(2024 + tenor_years, 1, 15)
        settle = min(issue + timedelta(days=offset_days), maturity - timedelta(days=30))

        ts = TermSheet(
            instrument_type=InstrumentType.FIXED,
            issue_date=issue,
            maturity_date=maturity,
            face_value=Decimal(100),
            coupon_rate=Decimal(coupon_bps) / Decimal(10000),
            frequency=freq,
            day_count=dc,
            business_day_convention="Unadjusted",
            calendar="weekend_only",
        )
        items.append(BatchBondInput(term_sheet=ts, settlement_date=settle, calendar=cal))
        yields.append(Decimal(yield_bps) / Decimal(10000))

    report = reconcile_batch_vs_reference(
        items,
        yields,
        price_tol=1e-9,
        yield_tol=1e-9,
        dur_tol=1e-8,
    )
    assert report.count == 2000
    assert report.passed is True
    assert report.max_dirty_diff < 1e-9
    assert report.max_clean_diff < 1e-9
    assert report.max_yield_diff < 1e-9
    assert report.max_mod_dur_diff < 1e-8
    assert isinstance(np.float64(report.max_dirty_diff), np.float64)
