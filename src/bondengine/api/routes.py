"""FastAPI route handlers for all 10 bond-engine endpoints (P7.1)."""

import csv
import hashlib
import io
import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter

from bondengine import __version__
from bondengine.api.schemas import (
    BatchRequest,
    CurveRequest,
    ElasticityRequest,
    MarketDataValidateRequest,
    PriceRequest,
    RiskRequest,
    ScheduleRequest,
    YieldRequest,
    _api_parse_decimal,
    serialize_warnings,
    wrap_response,
)
from bondengine.batch import (
    BatchBondInput,
    batch_price_and_risk,
    batch_solve_yield,
    pack_bond_batch,
    reconcile_batch_vs_reference,
)
from bondengine.calendars.loader import DEFAULT_CALENDARS_DIR, load_calendar
from bondengine.curves import InterpolationMethod, price_on_curve, solve_z_spread
from bondengine.elasticity import (
    BidEntry,
    EmpiricalBidBook,
    LogisticDemandModel,
    compute_elasticity,
    generate_simulated_bid_book,
    layer1_price_sensitivity,
    solve_clearing_yield,
    solve_revenue_peak_yield,
)
from bondengine.errors import BondEngineError, ErrorCode
from bondengine.marketdata import (
    CurvePoint,
    MarketSnapshot,
    compute_snapshot_hash,
    load_market_snapshot,
    snapshot_to_curve,
    validate_market_snapshot,
)
from bondengine.pricing import (
    RoundingPolicy,
    price_from_yield,
    yield_to_call,
    yield_to_maturity,
    yield_to_put,
    yield_to_worst,
)
from bondengine.risk import compute_risk, run_parallel_scenarios
from bondengine.schedule import generate_schedule
from bondengine.terms import InstrumentType, TermSheet, load_convention_template
from bondengine.terms.templates import DEFAULT_CONVENTIONS_DIR

router = APIRouter()

_SAMPLE_BIDBOOK_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "bidbooks" / "sample_bid_book.csv"
)


def _hash_directory_files(directory: Path) -> str:
    h = hashlib.sha256()
    if directory.is_dir():
        for path in sorted(directory.glob("*.yaml")):
            h.update(path.name.encode("utf-8"))
            h.update(path.read_bytes())
    return h.hexdigest()


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness endpoint."""
    return {"status": "ok", "engine_version": __version__}


@router.get("/version")
def version() -> dict[str, Any]:
    """Engine version, rule/convention file hashes, and available templates/calendars."""
    templates = []
    if DEFAULT_CONVENTIONS_DIR.is_dir():
        for path in sorted(DEFAULT_CONVENTIONS_DIR.glob("*.yaml")):
            tpl = load_convention_template(path.stem)
            templates.append(
                {
                    "name": tpl.name,
                    "frequency": tpl.frequency,
                    "day_count": tpl.day_count.value,
                    "business_day_convention": tpl.business_day_convention.value,
                    "calendar": tpl.calendar,
                    "settlement_days": tpl.settlement_days,
                    "record_date_days": tpl.record_date_days,
                    "end_of_month": tpl.end_of_month,
                    "source": tpl.source,
                    "verified": tpl.verified,
                }
            )
    calendars = (
        sorted(p.stem for p in DEFAULT_CALENDARS_DIR.glob("*.yaml"))
        if DEFAULT_CALENDARS_DIR.is_dir()
        else []
    )
    return {
        "engine_version": __version__,
        "conventions_hash": _hash_directory_files(DEFAULT_CONVENTIONS_DIR),
        "calendars_hash": _hash_directory_files(DEFAULT_CALENDARS_DIR),
        "templates": templates,
        "calendars": calendars,
    }


@router.post("/schedule")
def schedule_endpoint(req: ScheduleRequest) -> dict[str, Any]:
    """Generate adjusted cash-flow schedule with day-count fractions and holiday flags."""
    ts = req.term_sheet.to_domain()
    sched = generate_schedule(ts)
    cal = load_calendar(ts.calendar) if ts.calendar else None

    payload = {
        "periods": [
            {
                "period_index": p.period_index,
                "accrual_start": p.accrual_start.isoformat(),
                "accrual_end": p.accrual_end.isoformat(),
                "payment_date": p.payment_date.isoformat(),
                "record_date": p.record_date.isoformat(),
                "ex_date": p.ex_date.isoformat(),
                "day_count_fraction": f"{p.day_count_fraction.numerator}/{p.day_count_fraction.denominator}",
                "day_count_decimal": str(
                    Decimal(p.day_count_fraction.numerator) / Decimal(p.day_count_fraction.denominator)
                ),
                "coupon_rate": str(p.coupon_rate),
                "principal_outstanding": str(p.principal_outstanding),
                "coupon_amount": str(p.coupon_amount),
                "principal_payment": str(p.principal_payment),
                "total_cash_flow": str(p.total_cash_flow),
                "is_stub": p.is_stub,
                "holiday_adjusted": p.holiday_adjusted,
            }
            for p in sched.periods
        ],
        "call_events": [
            {
                "option_type": o.option_type,
                "unadjusted_date": o.unadjusted_date.isoformat(),
                "adjusted_date": o.adjusted_date.isoformat(),
                "price": str(o.price),
            }
            for o in sched.call_events
        ],
        "put_events": [
            {
                "option_type": o.option_type,
                "unadjusted_date": o.unadjusted_date.isoformat(),
                "adjusted_date": o.adjusted_date.isoformat(),
                "price": str(o.price),
            }
            for o in sched.put_events
        ],
        "calendar_metadata": {
            "name": cal.name,
            "covered_years": sorted(cal.covered_years) if cal.covered_years else [],
            "verified": cal.verified,
            "source": cal.source,
            "holidays": sorted(d.isoformat() for d in cal.holidays),
        }
        if cal is not None
        else None,
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=sched.template_name,
        template_verified=sched.template_verified,
        warnings=serialize_warnings(sched.warnings),
    )


@router.post("/price")
def price_endpoint(req: PriceRequest) -> dict[str, Any]:
    """Compute dirty price, clean price, accrued interest, and optional price-yield curve."""
    ts = req.term_sheet.to_domain()
    policy = RoundingPolicy(price_places=req.price_places)
    res = price_from_yield(
        ts,
        req.yield_rate,
        req.settlement_date,
        compounding_frequency=req.compounding_frequency,
        floating_index_rate=req.floating_index_rate,
        rounding_policy=policy,
    )

    curve_series = []
    if req.include_curve_series:
        for bps in range(-200, 225, 25):
            y_pt = req.yield_rate + Decimal(bps) / Decimal(10000)
            if Decimal(1) + y_pt / Decimal(res.compounding_frequency) > Decimal(0):
                pt = price_from_yield(
                    ts,
                    y_pt,
                    req.settlement_date,
                    compounding_frequency=req.compounding_frequency,
                    floating_index_rate=req.floating_index_rate,
                )
                curve_series.append(
                    {
                        "yield_rate": str(y_pt),
                        "dirty_price": str(pt.dirty_price),
                        "clean_price": str(pt.clean_price),
                    }
                )

    payload = {
        "dirty_price": str(res.dirty_price),
        "clean_price": str(res.clean_price),
        "accrued_interest": str(res.accrued_interest),
        "yield_rate": str(res.yield_rate),
        "settlement_date": res.settlement_date.isoformat(),
        "compounding_frequency": res.compounding_frequency,
        "periods_remaining": res.periods_remaining,
        "w_fraction": f"{res.w_fraction.numerator}/{res.w_fraction.denominator}",
        "rounded": {k: str(v) for k, v in (res.rounded or {}).items()},
        "price_yield_curve": curve_series,
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=res.template_name,
        template_verified=res.template_verified,
        warnings=serialize_warnings(res.warnings),
    )


@router.post("/yield")
def yield_endpoint(req: YieldRequest) -> dict[str, Any]:
    """Solve YTM, plus YTC/YTP/YTW when active option dates exist."""
    ts = req.term_sheet.to_domain()
    ytm_res = yield_to_maturity(
        ts,
        req.price,
        req.settlement_date,
        price_type=req.price_type,
        compounding_frequency=req.compounding_frequency,
        floating_index_rate=req.floating_index_rate,
    )

    ytc_payload = None
    if any(o.option_date > req.settlement_date for o in ts.call_schedule):
        try:
            ytc = yield_to_call(
                ts,
                req.price,
                req.settlement_date,
                price_type=req.price_type,
                compounding_frequency=req.compounding_frequency,
                floating_index_rate=req.floating_index_rate,
            )
            ytc_payload = {"ytc": str(ytc.ytm), "workout_date": ytc.workout_date.isoformat()}
        except BondEngineError:
            ytc_payload = None

    ytp_payload = None
    if any(o.option_date > req.settlement_date for o in ts.put_schedule):
        try:
            ytp = yield_to_put(
                ts,
                req.price,
                req.settlement_date,
                price_type=req.price_type,
                compounding_frequency=req.compounding_frequency,
                floating_index_rate=req.floating_index_rate,
            )
            ytp_payload = {"ytp": str(ytp.ytm), "workout_date": ytp.workout_date.isoformat()}
        except BondEngineError:
            ytp_payload = None

    ytw = yield_to_worst(
        ts,
        req.price,
        req.settlement_date,
        price_type=req.price_type,
        compounding_frequency=req.compounding_frequency,
        floating_index_rate=req.floating_index_rate,
    )

    payload = {
        "ytm": str(ytm_res.ytm),
        "method": ytm_res.method,
        "iterations": ytm_res.iterations,
        "dirty_price": str(ytm_res.dirty_price),
        "clean_price": str(ytm_res.clean_price),
        "accrued_interest": str(ytm_res.accrued_interest),
        "ytc": ytc_payload,
        "ytp": ytp_payload,
        "ytw": {
            "worst_yield": str(ytw.worst_yield),
            "workout_date": ytw.workout_date.isoformat(),
            "workout_type": ytw.workout_type,
            "workout_price": str(ytw.workout_price),
        },
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=ytm_res.template_name,
        template_verified=ytm_res.template_verified,
        warnings=serialize_warnings(ytm_res.warnings),
    )


@router.post("/risk")
def risk_endpoint(req: RiskRequest) -> dict[str, Any]:
    """Compute duration, convexity, DV01, and parallel yield-shock scenarios."""
    ts = req.term_sheet.to_domain()
    risk = compute_risk(
        ts,
        req.yield_rate,
        req.settlement_date,
        compounding_frequency=req.compounding_frequency,
        floating_index_rate=req.floating_index_rate,
    )
    scenarios = run_parallel_scenarios(
        ts,
        req.yield_rate,
        req.settlement_date,
        req.shocks_bps,
        compounding_frequency=req.compounding_frequency,
        floating_index_rate=req.floating_index_rate,
    )
    payload = {
        "dirty_price": str(risk.dirty_price),
        "clean_price": str(risk.clean_price),
        "accrued_interest": str(risk.accrued_interest),
        "dp_dy": str(risk.dp_dy),
        "macaulay_duration": str(risk.macaulay_duration),
        "modified_duration": str(risk.modified_duration),
        "convexity": str(risk.convexity),
        "dv01": str(risk.dv01),
        "scenarios": [
            {
                "shock_bps": str(s.shock_bps),
                "shocked_yield": str(s.shocked_yield),
                "dirty_price": str(s.dirty_price),
                "clean_price": str(s.clean_price),
                "price_change": str(s.price_change),
                "pct_change": str(s.pct_change),
                "taylor_approx_change": str(s.taylor_approx_change),
            }
            for s in scenarios
        ],
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=risk.template_name,
        template_verified=risk.template_verified,
        warnings=serialize_warnings(risk.warnings),
    )


def _resolve_snapshot_from_request(req: MarketDataValidateRequest) -> MarketSnapshot:
    if req.snapshot_name:
        return load_market_snapshot(req.snapshot_name)

    interp = InterpolationMethod(req.interpolation)
    if req.csv_text:
        if req.as_of is None:
            raise BondEngineError(
                ErrorCode.E_MISSING_FIELD, "as_of date is required when passing csv_text."
            )
        reader = csv.DictReader(io.StringIO(req.csv_text.strip()))
        pts_list = [
            CurvePoint(
                tenor_years=_api_parse_decimal(row["tenor_years"]),
                rate=_api_parse_decimal(row["rate"]),
                frequency=int(row.get("frequency", 2)),
            )
            for row in reader
        ]
    elif req.points:
        if req.as_of is None:
            raise BondEngineError(
                ErrorCode.E_MISSING_FIELD, "as_of date is required when passing points."
            )
        pts_list = [
            CurvePoint(tenor_years=p.tenor_years, rate=p.rate, frequency=p.frequency)
            for p in req.points
        ]
    else:
        return load_market_snapshot("sample_par_curve")

    pts_list.sort(key=lambda p: p.tenor_years)
    for i in range(1, len(pts_list)):
        if pts_list[i].tenor_years == pts_list[i - 1].tenor_years:
            raise BondEngineError(
                ErrorCode.E_INVALID_INPUT, f"Duplicate tenor_years {pts_list[i].tenor_years}."
            )
    pts = tuple(pts_list)
    assert req.as_of is not None
    snap_hash = compute_snapshot_hash(
        as_of=req.as_of,
        quote_type=req.quote_type,
        interpolation=interp,
        points=pts,
        source=req.source,
    )
    return MarketSnapshot(
        as_of=req.as_of,
        quote_type=req.quote_type,
        interpolation=interp,
        points=pts,
        source=req.source,
        snapshot_hash=snap_hash,
    )


@router.post("/marketdata/validate")
def marketdata_validate_endpoint(req: MarketDataValidateRequest) -> dict[str, Any]:
    """Run stale, outlier, and negative-forward quality checks on a market-data snapshot."""
    snap = _resolve_snapshot_from_request(req)
    warnings = validate_market_snapshot(
        snap,
        reference_date=req.reference_date,
        max_age_days=req.max_age_days,
        outlier_jump_bps=req.outlier_jump_bps,
    )
    payload = {
        "as_of": snap.as_of.isoformat(),
        "quote_type": snap.quote_type,
        "interpolation": snap.interpolation.value,
        "source": snap.source,
        "snapshot_hash": snap.snapshot_hash,
        "points": [
            {"tenor_years": str(p.tenor_years), "rate": str(p.rate), "frequency": p.frequency}
            for p in snap.points
        ],
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=None,
        template_verified=None,
        warnings=serialize_warnings(warnings),
    )


@router.post("/curve")
def curve_endpoint(req: CurveRequest) -> dict[str, Any]:
    """Build ZeroCurve from snapshot and optionally price bond / solve Z-spread."""
    snap = _resolve_snapshot_from_request(req)
    warnings = validate_market_snapshot(
        snap,
        reference_date=req.reference_date,
        max_age_days=req.max_age_days,
        outlier_jump_bps=req.outlier_jump_bps,
    )
    curve = snapshot_to_curve(snap)

    bond_price_out = None
    z_spread_out = None
    tpl_name = None
    tpl_verified = None

    if req.term_sheet is not None and req.settlement_date is not None:
        ts = req.term_sheet.to_domain()
        c_px = price_on_curve(ts, req.settlement_date, curve)
        tpl_name = c_px.template_name
        tpl_verified = c_px.template_verified
        bond_price_out = {
            "dirty_price": str(c_px.dirty_price),
            "clean_price": str(c_px.clean_price),
            "accrued_interest": str(c_px.accrued_interest),
        }
        warnings.extend(c_px.warnings)
        if req.market_price is not None:
            z_res = solve_z_spread(
                ts, req.market_price, req.settlement_date, curve, price_type=req.price_type
            )
            z_spread_out = {
                "z_spread": str(z_res.z_spread),
                "z_spread_bps": str(z_res.z_spread * Decimal(10000)),
                "iterations": z_res.iterations,
            }

    payload = {
        "as_of": curve.as_of.isoformat(),
        "interpolation": curve.interpolation.value,
        "source": curve.source,
        "snapshot_hash": curve.snapshot_hash,
        "nodes": [
            {
                "tenor_years": str(n.tenor_years),
                "zero_rate": str(n.zero_rate),
                "discount_factor": str(n.discount_factor),
            }
            for n in curve.nodes
        ],
        "bond_price": bond_price_out,
        "z_spread": z_spread_out,
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=tpl_name,
        template_verified=tpl_verified,
        warnings=serialize_warnings(warnings),
    )


@router.post("/elasticity")
def elasticity_endpoint(req: ElasticityRequest) -> dict[str, Any]:
    """Compute Layer 1 sensitivity, Layer 2 demand elasticity, clearing yield, and curve series."""
    ts = req.term_sheet.to_domain()
    l1 = layer1_price_sensitivity(
        ts, req.yield_rate, req.settlement_date, price_basis=req.price_basis
    )

    if req.demand_mode == "empirical":
        if req.bid_book_csv:
            reader = csv.DictReader(io.StringIO(req.bid_book_csv.strip()))
            entries = [
                BidEntry(
                    bid_yield=_api_parse_decimal(r["bid_yield"]),
                    quantity=_api_parse_decimal(r["quantity"]),
                    bidder_id=str(r.get("bidder_id", "")),
                )
                for r in reader
            ]
            demand_curve: EmpiricalBidBook | LogisticDemandModel = EmpiricalBidBook.from_bids(
                entries
            )
        elif req.bids:
            entries = [
                BidEntry(bid_yield=b.bid_yield, quantity=b.quantity, bidder_id=b.bidder_id)
                for b in req.bids
            ]
            demand_curve = EmpiricalBidBook.from_bids(entries)
        else:
            demand_curve = EmpiricalBidBook.from_csv(_SAMPLE_BIDBOOK_PATH)
    elif req.demand_mode == "simulated_book":
        center = req.midpoint_yield if req.midpoint_yield is not None else req.yield_rate
        demand_curve = generate_simulated_bid_book(
            seed=req.seed, center_yield=center, total_size=req.d_max
        )
    else:
        mid_y = req.midpoint_yield if req.midpoint_yield is not None else req.yield_rate
        demand_curve = LogisticDemandModel(
            d_max=req.d_max,
            midpoint_yield=mid_y,
            steepness=req.steepness,
            seed=req.seed,
        )

    el_res = compute_elasticity(
        ts,
        req.yield_rate,
        req.settlement_date,
        demand_curve,
        price_basis=req.price_basis,
        issue_size=req.issue_size,
    )

    clearing_out = None
    if req.issue_size is not None:
        clr = solve_clearing_yield(demand_curve, req.issue_size)
        clearing_out = {
            "covered": clr.covered,
            "issue_size": str(clr.issue_size),
            "clearing_yield": str(clr.clearing_yield) if clr.clearing_yield is not None else None,
            "demand_at_clearing": str(clr.demand_at_clearing),
            "shortfall": str(clr.shortfall),
        }

    peak_out = None
    if isinstance(demand_curve, LogisticDemandModel):
        try:
            peak = solve_revenue_peak_yield(
                ts, req.settlement_date, demand_curve, price_basis=req.price_basis
            )
            peak_out = {
                "yield_rate": str(peak.yield_rate),
                "elasticity": str(peak.elasticity),
                "revenue": str(peak.revenue),
                "demand": str(peak.demand),
                "basis_price": str(peak.basis_price),
            }
        except BondEngineError:
            peak_out = None

    series = []
    for bps in range(-150, 175, 25):
        y_pt = req.yield_rate + Decimal(bps) / Decimal(10000)
        d_pt = demand_curve.demand(y_pt)
        if d_pt > Decimal(0):
            try:
                pt = compute_elasticity(
                    ts, y_pt, req.settlement_date, demand_curve, price_basis=req.price_basis
                )
                series.append(
                    {
                        "yield_rate": str(pt.yield_rate),
                        "basis_price": str(pt.basis_price),
                        "demand": str(pt.demand),
                        "elasticity": str(pt.elasticity),
                        "revenue": str(pt.revenue),
                    }
                )
            except BondEngineError:
                continue

    payload = {
        "layer1": {
            "dirty_price": str(l1.dirty_price),
            "clean_price": str(l1.clean_price),
            "dp_dy": str(l1.dp_dy),
            "modified_duration": str(l1.modified_duration),
            "dv01": str(l1.dv01),
            "relative_sensitivity": str(l1.relative_sensitivity),
        },
        "yield_rate": str(el_res.yield_rate),
        "basis_price": str(el_res.basis_price),
        "price_basis": el_res.price_basis,
        "demand": str(el_res.demand),
        "d_demand_dy": str(el_res.d_demand_dy),
        "elasticity": str(el_res.elasticity),
        "revenue": str(el_res.revenue),
        "is_simulation": el_res.is_simulation,
        "demand_label": el_res.demand_label,
        "seed": el_res.seed,
        "headroom": str(el_res.headroom) if el_res.headroom is not None else None,
        "clearing": clearing_out,
        "revenue_peak": peak_out,
        "curve_series": series,
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=None,
        template_verified=None,
        warnings=serialize_warnings(el_res.warnings),
    )


@router.post("/batch")
def batch_endpoint(req: BatchRequest) -> dict[str, Any]:
    """Run vectorized NumPy batch pricing/yield solving with timing and optional reconciliation."""
    bond_inputs: list[BatchBondInput] = []
    yields_dec: list[Decimal] = []
    prices_in: list[float] = []
    mode: str = "yield_to_price"

    if req.csv_text:
        reader = csv.DictReader(io.StringIO(req.csv_text.strip()))
        for row in reader:
            ts = TermSheet(
                instrument_type=InstrumentType(row.get("instrument_type", "fixed")),
                issue_date=date.fromisoformat(row["issue_date"]),
                maturity_date=date.fromisoformat(row["maturity_date"]),
                face_value=_api_parse_decimal(row.get("face_value", "100")),
                coupon_rate=_api_parse_decimal(row["coupon_rate"]) if row.get("coupon_rate") else None,
                frequency=int(row.get("frequency", 2)),
                day_count=row.get("day_count", "ACT/ACT ICMA"),  # type: ignore[arg-type]
                business_day_convention=row.get("business_day_convention", "Following"),  # type: ignore[arg-type]
                calendar=row.get("calendar", "india_nse"),
            )
            settle = date.fromisoformat(row["settlement_date"])
            bond_inputs.append(BatchBondInput(term_sheet=ts, settlement_date=settle))
            if row.get("yield_rate"):
                yields_dec.append(_api_parse_decimal(row["yield_rate"]))
            elif row.get("clean_price"):
                mode = "price_to_yield"
                prices_in.append(float(_api_parse_decimal(row["clean_price"])))
            else:
                raise BondEngineError(
                    ErrorCode.E_MISSING_FIELD, "CSV row must include yield_rate or clean_price."
                )
    elif req.items:
        for item in req.items:
            ts = item.term_sheet.to_domain()
            bond_inputs.append(BatchBondInput(term_sheet=ts, settlement_date=item.settlement_date))
            if item.yield_rate is not None:
                yields_dec.append(item.yield_rate)
            elif item.clean_price is not None:
                mode = "price_to_yield"
                prices_in.append(float(item.clean_price))
            else:
                raise BondEngineError(
                    ErrorCode.E_MISSING_FIELD, "Each batch item needs yield_rate or clean_price."
                )
    else:
        raise BondEngineError(ErrorCode.E_INVALID_INPUT, "Provide items or csv_text for batch.")

    t0 = time.perf_counter()
    packed = pack_bond_batch(bond_inputs)
    pack_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    if mode == "price_to_yield":
        ys = batch_solve_yield(packed, np.asarray(prices_in, dtype=np.float64), price_type="clean")
        pr = batch_price_and_risk(packed, ys.yields)
        used_yields = ys.yields
    else:
        used_yields = np.asarray([float(y) for y in yields_dec], dtype=np.float64)
        pr = batch_price_and_risk(packed, used_yields)
    kernel_ms = (time.perf_counter() - t1) * 1000.0

    reconcile_out = None
    if req.reconcile and len(bond_inputs) == len(yields_dec) and mode == "yield_to_price":
        rec = reconcile_batch_vs_reference(
            bond_inputs, yields_dec, sample_size=min(req.reconcile_sample, len(bond_inputs))
        )
        reconcile_out = {
            "sample_size": rec.count,
            "passed": rec.passed,
            "max_dirty_diff": rec.max_dirty_diff,
            "max_clean_diff": rec.max_clean_diff,
            "max_yield_diff": rec.max_yield_diff,
            "max_mod_dur_diff": rec.max_mod_dur_diff,
        }

    results = [
        {
            "index": i,
            "yield_rate": f"{float(used_yields[i]):.10f}",
            "dirty_price": f"{float(pr.dirty_prices[i]):.8f}",
            "clean_price": f"{float(pr.clean_prices[i]):.8f}",
            "accrued_interest": f"{float(pr.accrued_interest[i]):.8f}",
            "modified_duration": f"{float(pr.modified_duration[i]):.8f}",
            "convexity": f"{float(pr.convexity[i]):.8f}",
            "dv01": f"{float(pr.dv01[i]):.8f}",
        }
        for i in range(packed.count)
    ]

    total_ms = pack_ms + kernel_ms
    payload = {
        "count": packed.count,
        "mode": mode,
        "timing": {
            "pack_ms": pack_ms,
            "kernel_ms": kernel_ms,
            "total_ms": total_ms,
            "kernel_bonds_per_sec": packed.count / max(kernel_ms / 1000.0, 1e-9),
            "end_to_end_bonds_per_sec": packed.count / max(total_ms / 1000.0, 1e-9),
        },
        "reconciliation": reconcile_out,
        "results": results,
    }
    return wrap_response(
        req_obj=req,
        payload=payload,
        template_name=None,
        template_verified=None,
        warnings=[],
    )
