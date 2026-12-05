"""Parity tests comparing schedule payment dates against QuantLib.Schedule."""

from datetime import date
from decimal import Decimal

import pytest
import QuantLib as ql

from bondengine.calendars import InMemoryCalendar
from bondengine.schedule import generate_schedule
from bondengine.terms import TermSheet


@pytest.mark.parametrize(
    ("issue", "maturity", "freq", "eom"),
    [
        (date(2024, 1, 15), date(2026, 1, 15), 2, False),
        (date(2023, 8, 31), date(2025, 2, 28), 2, True),
        (date(2024, 3, 15), date(2026, 1, 15), 2, False),  # short front stub
        (date(2024, 1, 31), date(2025, 1, 31), 4, True),
    ],
)
def test_schedule_dates_match_quantlib_weekend_only(
    issue: date, maturity: date, freq: int, eom: bool
) -> None:
    cal = InMemoryCalendar(name="weekend_only")
    ts = TermSheet(
        issue_date=issue,
        maturity_date=maturity,
        face_value=Decimal(1000),
        coupon_rate=Decimal("0.07"),
        frequency=freq,
        day_count="ACT/ACT ICMA",
        business_day_convention="Modified Following",
        calendar="weekend_only",
        end_of_month=eom,
    )
    ours = generate_schedule(ts, calendar=cal)
    our_pay_dates = [p.payment_date for p in ours.periods]

    ql_period = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}[freq]
    ql_sched = ql.Schedule(
        ql.Date(issue.day, issue.month, issue.year),
        ql.Date(maturity.day, maturity.month, maturity.year),
        ql.Period(ql_period),
        ql.WeekendsOnly(),
        ql.ModifiedFollowing,
        ql.ModifiedFollowing,
        ql.DateGeneration.Backward,
        eom,
    )
    ql_pay_dates = [date(d.year(), d.month(), d.dayOfMonth()) for d in list(ql_sched)[1:]]
    assert our_pay_dates == ql_pay_dates
