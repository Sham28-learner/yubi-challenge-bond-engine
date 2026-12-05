"""API integration tests for all 10 FastAPI endpoints (P7.1)."""

from fastapi.testclient import TestClient

from bondengine.api import create_app

client = TestClient(create_app())


def _sample_term_sheet_payload() -> dict:
    return {
        "instrument_type": "fixed",
        "issue_date": "2024-01-15",
        "maturity_date": "2027-01-15",
        "face_value": "100",
        "coupon_rate": "0.08",
        "frequency": 2,
        "day_count": "ACT/ACT ICMA",
        "business_day_convention": "Unadjusted",
        "calendar": "india_nse",
    }


def test_health_and_version_endpoints() -> None:
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    v = client.get("/version")
    assert v.status_code == 200
    data = v.json()
    assert data["engine_version"] == "0.1.0"
    assert len(data["conventions_hash"]) == 64
    assert len(data["calendars_hash"]) == 64
    assert "india_gsec" in [t["name"] for t in data["templates"]]
    assert "india_nse" in data["calendars"]


def test_schedule_endpoint_with_unverified_template_warning() -> None:
    payload = {
        "term_sheet": {
            "issue_date": "2024-01-15",
            "maturity_date": "2026-01-15",
            "face_value": "1000",
            "coupon_rate": "0.0718",
            "template": "india_gsec",
        }
    }
    resp = client.post("/schedule", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["template_name"] == "india_gsec"
    assert body["template_verified"] is False
    assert len(body["periods"]) == 4
    assert len(body["input_hash"]) == 64
    assert len(body["output_hash"]) == 64
    assert any(w["code"] == "W_UNVERIFIED_TEMPLATE" for w in body["warnings"])


def test_price_and_yield_round_trip_endpoints() -> None:
    ts = _sample_term_sheet_payload()
    ts["call_schedule"] = [{"option_date": "2025-01-15", "price": "101"}]

    p_resp = client.post(
        "/price",
        json={"term_sheet": ts, "yield_rate": "0.075", "settlement_date": "2024-04-15"},
    )
    assert p_resp.status_code == 200
    p_data = p_resp.json()
    assert p_data["accrued_interest"] == "2" or p_data["accrued_interest"].startswith("2")
    assert len(p_data["input_hash"]) == 64

    y_resp = client.post(
        "/yield",
        json={
            "term_sheet": ts,
            "price": p_data["clean_price"],
            "settlement_date": "2024-04-15",
            "price_type": "clean",
        },
    )
    assert y_resp.status_code == 200
    y_data = y_resp.json()
    assert abs(float(y_data["ytm"]) - 0.075) < 1e-10
    assert y_data["ytw"] is not None
    assert y_data["ytc"] is not None


def test_risk_endpoint_returns_sensitivities_and_scenarios() -> None:
    resp = client.post(
        "/risk",
        json={
            "term_sheet": _sample_term_sheet_payload(),
            "yield_rate": "0.08",
            "settlement_date": "2024-04-15",
            "shocks_bps": [-50, 0, 50],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert float(data["modified_duration"]) > 0
    assert float(data["convexity"]) > 0
    assert len(data["scenarios"]) == 3


def test_curve_and_marketdata_validate_endpoints() -> None:
    val_resp = client.post("/marketdata/validate", json={"snapshot_name": "sample_par_curve"})
    assert val_resp.status_code == 200
    val_data = val_resp.json()
    assert len(val_data["snapshot_hash"]) == 64

    curve_resp = client.post(
        "/curve",
        json={
            "snapshot_name": "sample_par_curve",
            "term_sheet": _sample_term_sheet_payload(),
            "settlement_date": "2024-04-15",
            "market_price": "100",
        },
    )
    assert curve_resp.status_code == 200
    c_data = curve_resp.json()
    assert len(c_data["nodes"]) == 5
    assert c_data["bond_price"] is not None
    assert c_data["z_spread"] is not None


def test_elasticity_endpoint_simulation_and_empirical() -> None:
    resp = client.post(
        "/elasticity",
        json={
            "term_sheet": _sample_term_sheet_payload(),
            "yield_rate": "0.075",
            "settlement_date": "2024-04-15",
            "demand_mode": "logistic",
            "d_max": "1000",
            "midpoint_yield": "0.075",
            "steepness": "150",
            "issue_size": "600",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_simulation"] is True
    assert float(data["elasticity"]) < 0
    assert data["clearing"]["covered"] is True
    assert data["revenue_peak"] is not None
    assert len(data["curve_series"]) > 5


def test_batch_endpoint_json_and_reconcile() -> None:
    ts = _sample_term_sheet_payload()
    resp = client.post(
        "/batch",
        json={
            "items": [
                {"term_sheet": ts, "settlement_date": "2024-04-15", "yield_rate": "0.075"},
                {"term_sheet": ts, "settlement_date": "2024-04-15", "yield_rate": "0.085"},
            ],
            "reconcile": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 2
    assert len(data["results"]) == 2
    assert data["reconciliation"]["passed"] is True


def test_validation_error_returns_typed_error_code() -> None:
    bad = _sample_term_sheet_payload()
    bad["maturity_date"] = "2023-01-01"
    resp = client.post("/schedule", json={"term_sheet": bad})
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "E_DATE_ORDER"


def test_spa_index_served_at_root() -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Yubi Bond Pricing Engine" in resp.text
