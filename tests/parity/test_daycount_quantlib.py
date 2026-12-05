"""Parity tests comparing all 7 day-count conventions against QuantLib."""

from datetime import date

import pytest
import QuantLib as ql

from bondengine.daycount import year_fraction


def _ql_date(d: date) -> ql.Date:
    return ql.Date(d.day, d.month, d.year)


DATE_PAIRS = [
    (date(2023, 1, 15), date(2023, 7, 15)),
    (date(2023, 1, 31), date(2023, 3, 31)),
    (date(2023, 2, 28), date(2023, 3, 31)),
    (date(2023, 1, 31), date(2023, 2, 28)),
    (date(2024, 1, 1), date(2024, 7, 1)),
    (date(2024, 2, 29), date(2024, 8, 31)),
    (date(2024, 7, 1), date(2025, 7, 1)),
    (date(2023, 11, 15), date(2024, 5, 15)),
]


@pytest.mark.parametrize(("start", "end"), DATE_PAIRS)
def test_parity_with_quantlib_non_icma(start: date, end: date) -> None:
    term_date = date(2030, 12, 31)  # strictly after all test end dates (is_termination=False)
    mapping = [
        ("30/360 US", ql.Thirty360(ql.Thirty360.USA)),
        ("30E/360", ql.Thirty360(ql.Thirty360.EurobondBasis)),
        ("30E/360 ISDA", ql.Thirty360(ql.Thirty360.ISDA, _ql_date(term_date))),
        ("ACT/360", ql.Actual360()),
        ("ACT/365F", ql.Actual365Fixed()),
        ("ACT/ACT ISDA", ql.ActualActual(ql.ActualActual.ISDA)),
    ]
    for name, ql_dc in mapping:
        ours = float(year_fraction(start, end, name))
        theirs = ql_dc.yearFraction(_ql_date(start), _ql_date(end))
        assert ours == pytest.approx(theirs, abs=1e-15), f"{name} mismatch on {start}..{end}"


def test_parity_with_quantlib_act_act_icma() -> None:
    ref_s, ref_e = date(2024, 1, 15), date(2024, 7, 15)
    schedule = ql.Schedule(
        _ql_date(ref_s),
        _ql_date(ref_e),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Forward,
        False,
    )
    ql_icma = ql.ActualActual(ql.ActualActual.ISMA, schedule)
    for sub_start, sub_end in [
        (ref_s, ref_e),
        (ref_s, date(2024, 4, 15)),
        (date(2024, 3, 1), date(2024, 6, 1)),
    ]:
        ours = float(
            year_fraction(
                sub_start,
                sub_end,
                "ACT/ACT ICMA",
                ref_start=ref_s,
                ref_end=ref_e,
                frequency=2,
            )
        )
        theirs = ql_icma.yearFraction(
            _ql_date(sub_start), _ql_date(sub_end), _ql_date(ref_s), _ql_date(ref_e)
        )
        assert ours == pytest.approx(theirs, abs=1e-15)
