"""Zero-rate curve representation, interpolation, and par-curve bootstrapping (P4.3)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from enum import StrEnum

from bondengine.errors import BondEngineError, ErrorCode
from bondengine.pricing.reference import REF_PRECISION
from bondengine.terms.schema import _parse_exact_decimal


class InterpolationMethod(StrEnum):
    """Supported curve interpolation schemes."""

    LOG_LINEAR = "log_linear"
    LINEAR = "linear"


@dataclass(frozen=True)
class ZeroCurveNode:
    """Single tenor point on a continuous-compounded zero curve."""

    tenor_years: Decimal
    zero_rate: Decimal
    discount_factor: Decimal


@dataclass(frozen=True)
class ParQuote:
    """Par coupon quote used to bootstrap a ZeroCurve."""

    tenor_years: Decimal
    par_rate: Decimal
    frequency: int = 2


@dataclass(frozen=True)
class ZeroCurve:
    """Immutable deterministic continuous zero-rate term structure."""

    as_of: date
    nodes: tuple[ZeroCurveNode, ...]
    interpolation: InterpolationMethod = InterpolationMethod.LOG_LINEAR
    source: str = ""
    snapshot_hash: str = ""

    @classmethod
    def from_zero_points(
        cls,
        as_of: date,
        points: Sequence[tuple[Decimal | int | str, Decimal | int | str]],
        *,
        interpolation: InterpolationMethod = InterpolationMethod.LOG_LINEAR,
        source: str = "",
        snapshot_hash: str = "",
    ) -> "ZeroCurve":
        """Build a ZeroCurve from (tenor_years, continuous_zero_rate) pairs."""
        if not points:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                "ZeroCurve requires at least one (tenor_years, zero_rate) node.",
            )
        parsed: list[tuple[Decimal, Decimal]] = []
        for t_raw, z_raw in points:
            t = _parse_exact_decimal(t_raw)
            z = _parse_exact_decimal(z_raw)
            if t <= Decimal(0):
                raise BondEngineError(
                    ErrorCode.E_INVALID_INPUT,
                    f"Curve tenor_years must be positive, got {t}.",
                )
            parsed.append((t, z))

        parsed.sort(key=lambda item: item[0])
        nodes: list[ZeroCurveNode] = []
        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            for idx, (t, z) in enumerate(parsed):
                if idx > 0 and t == parsed[idx - 1][0]:
                    raise BondEngineError(
                        ErrorCode.E_INVALID_INPUT,
                        f"Duplicate tenor_years {t} in ZeroCurve.",
                    )
                df = (-z * t).exp()
                nodes.append(ZeroCurveNode(tenor_years=t, zero_rate=z, discount_factor=df))

        return cls(
            as_of=as_of,
            nodes=tuple(nodes),
            interpolation=interpolation,
            source=source,
            snapshot_hash=snapshot_hash,
        )

    def zero_rate(self, tenor_years: Decimal | int | str) -> Decimal:
        """Interpolate continuous zero rate at tenor_years (flat extrapolation at ends)."""
        t = _parse_exact_decimal(tenor_years)
        if t < Decimal(0):
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT,
                f"Tenor must be non-negative, got {t}.",
            )
        if t == Decimal(0) or t <= self.nodes[0].tenor_years:
            return self.nodes[0].zero_rate
        if t >= self.nodes[-1].tenor_years:
            return self.nodes[-1].zero_rate

        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            for i in range(len(self.nodes) - 1):
                n0, n1 = self.nodes[i], self.nodes[i + 1]
                if n0.tenor_years <= t <= n1.tenor_years:
                    if t == n0.tenor_years:
                        return n0.zero_rate
                    if t == n1.tenor_years:
                        return n1.zero_rate
                    alpha = (t - n0.tenor_years) / (n1.tenor_years - n0.tenor_years)
                    if self.interpolation == InterpolationMethod.LINEAR:
                        return n0.zero_rate + alpha * (n1.zero_rate - n0.zero_rate)
                    # Log-linear on discount factors == linear on z(t) * t
                    zt0 = n0.zero_rate * n0.tenor_years
                    zt1 = n1.zero_rate * n1.tenor_years
                    return (zt0 + alpha * (zt1 - zt0)) / t

        return self.nodes[-1].zero_rate

    def discount_factor(self, tenor_years: Decimal | int | str) -> Decimal:
        """Return continuous discount factor exp(-z(t) * t)."""
        t = _parse_exact_decimal(tenor_years)
        if t == Decimal(0):
            return Decimal(1)
        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            z = self.zero_rate(t)
            return (-z * t).exp()

    def forward_rate(
        self, t1: Decimal | int | str, t2: Decimal | int | str
    ) -> Decimal:
        """Compute implied continuous forward rate between t1 and t2 (t1 < t2)."""
        d1 = _parse_exact_decimal(t1)
        d2 = _parse_exact_decimal(t2)
        if d2 <= d1 or d1 < Decimal(0):
            raise BondEngineError(
                ErrorCode.E_DATE_ORDER,
                "Forward rate requires 0 <= t1 < t2.",
                {"t1": str(d1), "t2": str(d2)},
            )
        with localcontext() as ctx:
            ctx.prec = REF_PRECISION
            z2 = self.zero_rate(d2)
            if d1 == Decimal(0):
                return z2
            z1 = self.zero_rate(d1)
            return (z2 * d2 - z1 * d1) / (d2 - d1)


def _par_coupon_times(tenor_years: Decimal, frequency: int) -> list[Decimal]:
    """Build ascending coupon times (in years) up to tenor_years."""
    step = Decimal(1) / Decimal(frequency)
    times: list[Decimal] = []
    t = tenor_years
    while t > Decimal(0):
        times.append(t)
        t -= step
    times.reverse()
    return times


def bootstrap_zero_curve(
    as_of: date,
    par_quotes: Sequence[ParQuote],
    *,
    interpolation: InterpolationMethod = InterpolationMethod.LOG_LINEAR,
    source: str = "",
) -> ZeroCurve:
    """Bootstrap a continuous ZeroCurve sequentially from par bond quotes in pure Decimal."""
    if not par_quotes:
        raise BondEngineError(
            ErrorCode.E_INVALID_INPUT,
            "At least one ParQuote is required to bootstrap a ZeroCurve.",
        )

    sorted_quotes = sorted(par_quotes, key=lambda q: _parse_exact_decimal(q.tenor_years))
    built_points: list[tuple[Decimal, Decimal]] = []

    with localcontext() as ctx:
        ctx.prec = REF_PRECISION
        for q in sorted_quotes:
            t_mat = _parse_exact_decimal(q.tenor_years)
            par_rate = _parse_exact_decimal(q.par_rate)
            if t_mat <= Decimal(0) or q.frequency <= 0:
                raise BondEngineError(
                    ErrorCode.E_INVALID_INPUT,
                    "ParQuote requires positive tenor_years and frequency.",
                )
            if built_points and t_mat == built_points[-1][0]:
                raise BondEngineError(
                    ErrorCode.E_INVALID_INPUT,
                    f"Duplicate tenor_years {t_mat} in par_quotes.",
                )

            cpn_times = _par_coupon_times(t_mat, q.frequency)
            cpn = par_rate / Decimal(q.frequency)

            def par_error(z_guess: Decimal, _times=cpn_times, _cpn=cpn, _t=t_mat) -> Decimal:
                candidate = ZeroCurve.from_zero_points(
                    as_of, [*built_points, (_t, z_guess)], interpolation=interpolation
                )
                pv = Decimal(0)
                for idx, tj in enumerate(_times):
                    cf = _cpn + (Decimal(1) if idx == len(_times) - 1 else Decimal(0))
                    pv += cf * candidate.discount_factor(tj)
                return pv - Decimal(1)

            # Bracket and bisection + secant/Newton for the new node zero rate z_n
            lo, hi = Decimal("-0.20"), Decimal("1.00")
            while par_error(lo) < Decimal(0):
                lo -= Decimal("0.20")
            while par_error(hi) > Decimal(0):
                hi *= Decimal(2)

            f_lo = par_error(lo)
            for _ in range(120):
                mid = (lo + hi) / Decimal(2)
                f_mid = par_error(mid)
                if abs(f_mid) < Decimal("1e-26") or (hi - lo) < Decimal("1e-24"):
                    lo = hi = mid
                    break
                if (f_mid > 0 and f_lo > 0) or (f_mid < 0 and f_lo < 0):
                    lo, f_lo = mid, f_mid
                else:
                    hi = mid
            z_sol = (lo + hi) / Decimal(2)
            built_points.append((t_mat, z_sol))

    return ZeroCurve.from_zero_points(
        as_of, built_points, interpolation=interpolation, source=source
    )
