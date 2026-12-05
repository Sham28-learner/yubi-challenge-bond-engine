"""Excel / LibreOffice Calc formula parity oracle and headless soffice runner (P6.4)."""

import shutil
import subprocess
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from bondengine.daycount import DayCountConvention, year_fraction


@dataclass(frozen=True)
class CalcParityCase:
    """Single regular-bond case for PRICE/YIELD/ACCRINT/DURATION parity checks."""

    settlement: date
    maturity: date
    issue: date
    rate: Decimal
    yld: Decimal
    redemption: Decimal
    frequency: int
    basis: int  # Excel/ODF basis: 0=30/360 US, 1=ACT/ACT ICMA, 2=ACT/360, 3=ACT/365F, 4=30E/360


EXCEL_BASIS_TO_CONVENTION = {
    0: DayCountConvention.THIRTY_360_US,
    1: DayCountConvention.ACT_ACT_ICMA,
    2: DayCountConvention.ACT_360,
    3: DayCountConvention.ACT_365F,
    4: DayCountConvention.THIRTY_E_360,
}


def excel_regular_price(
    *,
    settlement: date,
    maturity: date,
    prev_coupon: date,
    next_coupon: date,
    rate: float,
    yld: float,
    redemption: float,
    frequency: int,
    n_coupons: int,
    basis: int,
) -> float:
    """Documented Excel/ODF PRICE formula for n > 1 regular remaining coupons."""
    conv = EXCEL_BASIS_TO_CONVENTION[basis]
    if conv == DayCountConvention.ACT_ACT_ICMA:
        e = float((next_coupon - prev_coupon).days)
        a = float((settlement - prev_coupon).days)
        dsc = float((next_coupon - settlement).days)
    else:
        dcf_e = year_fraction(prev_coupon, next_coupon, conv)
        dcf_a = year_fraction(prev_coupon, settlement, conv)
        e = float(dcf_e)
        a = float(dcf_a)
        dsc = e - a

    w = dsc / e
    cpn = 100.0 * rate / frequency
    base = 1.0 + yld / frequency
    pv = redemption / (base ** (n_coupons - 1 + w))
    for k in range(1, n_coupons + 1):
        pv += cpn / (base ** (k - 1 + w))
    accrued = cpn * (a / e)
    return pv - accrued


def build_calc_verification_csv(cases: list[CalcParityCase], output_path: Path) -> Path:
    """Write a CSV/formula sheet for LibreOffice Calc headless verification when soffice is present."""
    lines = ["settlement,maturity,rate,yld,redemption,frequency,basis,PRICE_formula,YIELD_formula,DURATION_formula"]
    for idx, c in enumerate(cases, start=2):
        lines.append(
            f"{c.settlement.isoformat()},{c.maturity.isoformat()},"
            f"{c.rate},{c.yld},{c.redemption},{c.frequency},{c.basis},"
            f'"=PRICE(A{idx},B{idx},C{idx},D{idx},E{idx},F{idx},G{idx})",'
            f'"=YIELD(A{idx},B{idx},C{idx},H{idx},E{idx},F{idx},G{idx})",'
            f'"=DURATION(A{idx},B{idx},C{idx},D{idx},F{idx},G{idx})"'
        )
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def run_libreoffice_headless_convert(input_path: Path, out_dir: Path) -> Path | None:
    """Run soffice --headless conversion if LibreOffice is installed; else return None."""
    soffice = shutil.which("soffice")
    if soffice is None:
        return None
    subprocess.run(
        [soffice, "--headless", "--convert-to", "xlsx", str(input_path), "--outdir", str(out_dir)],
        check=True,
        capture_output=True,
        text=True,
    )
    return out_dir / f"{input_path.stem}.xlsx"
