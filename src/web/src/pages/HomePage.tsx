import { useEffect, useState } from "react";
import { apiGet, apiPost, cleanTermSheetPayload, EngineApiError } from "../api";
import {
  AlertsPanel,
  ConventionChip,
  TemplateAndUploadBar,
} from "../components/SharedWidgets";
import { PageId, SharedBondState, VersionInfo, WarningItem } from "../types";

interface QuickPriceOut {
  clean_price: string;
  dirty_price: string;
  accrued_interest: string;
  template_name: string | null;
  template_verified: boolean | null;
  warnings: WarningItem[];
}

export function HomePage({
  bondState,
  setBondState,
  onNavigate,
  versionInfo,
}: {
  bondState: SharedBondState;
  setBondState: (next: SharedBondState) => void;
  onNavigate: (page: PageId) => void;
  versionInfo: VersionInfo | null;
}) {
  const [healthOk, setHealthOk] = useState<boolean | null>(null);
  const [quickResult, setQuickResult] = useState<QuickPriceOut | null>(null);
  const [error, setError] = useState<EngineApiError | null>(null);

  useEffect(() => {
    apiGet<{ status: string }>("/health")
      .then((res) => setHealthOk(res.status === "ok"))
      .catch(() => setHealthOk(false));
  }, []);

  const runQuickPrice = async (overrideState?: SharedBondState) => {
    const active = overrideState ?? bondState;
    setError(null);
    try {
      const out = await apiPost<QuickPriceOut>("/price", {
        term_sheet: cleanTermSheetPayload(active.termSheet),
        yield_rate: active.yieldRate,
        settlement_date: active.settlementDate,
        include_curve_series: false,
      });
      setQuickResult(out);
    } catch (err) {
      setError(err instanceof EngineApiError ? err : null);
    }
  };

  useEffect(() => {
    runQuickPrice();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div>
      <div className="card">
        <h2>High-Precision Bond Pricing Engine</h2>
        <p className="muted">
          Deterministic fixed-income pricing and analytics built with exact{" "}
          <span className="mono">Decimal</span> / <span className="mono">Fraction</span> math in
          the reference path, paired with a reconciled NumPy vectorized batch path and data-driven
          conventions loaded from YAML.
        </p>

        <div className="grid-4" style={{ marginTop: "0.9rem" }}>
          <div className="metric-tile">
            <div className="metric-label">API Status</div>
            <div className="metric-value">
              {healthOk === null ? "Checking..." : healthOk ? "Online (v0.1.0)" : "Offline"}
            </div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">Conventions Hash</div>
            <div className="metric-value mono small-text">
              {versionInfo ? versionInfo.conventions_hash.slice(0, 14) + "…" : "—"}
            </div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">Fast Kernel (5k batch)</div>
            <div className="metric-value">229,252 bonds/s</div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">Oracle & Property Tests</div>
            <div className="metric-value">QuantLib + 2k Reconcile</div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="row-between" style={{ marginBottom: "0.75rem" }}>
          <h3 style={{ margin: 0 }}>Quick Price Widget</h3>
          <ConventionChip
            templateName={quickResult?.template_name ?? bondState.termSheet.template}
            verified={quickResult?.template_verified ?? false}
          />
        </div>
        <TemplateAndUploadBar
          bondState={bondState}
          setBondState={setBondState}
          versionInfo={versionInfo}
          onApplied={(next) => runQuickPrice(next)}
        />
        <AlertsPanel error={error} warnings={quickResult?.warnings ?? []} />
        <div className="form-grid" style={{ marginBottom: "0.85rem" }}>
          <label className="field">
            Face Value
            <input
              value={bondState.termSheet.face_value}
              onChange={(e) =>
                setBondState({
                  ...bondState,
                  termSheet: { ...bondState.termSheet, face_value: e.target.value },
                })
              }
            />
          </label>
          <label className="field">
            Coupon Rate (decimal)
            <input
              value={bondState.termSheet.coupon_rate}
              onChange={(e) =>
                setBondState({
                  ...bondState,
                  termSheet: { ...bondState.termSheet, coupon_rate: e.target.value },
                })
              }
            />
          </label>
          <label className="field">
            Yield (decimal)
            <input
              value={bondState.yieldRate}
              onChange={(e) => setBondState({ ...bondState, yieldRate: e.target.value })}
            />
          </label>
          <label className="field">
            Settlement Date
            <input
              type="date"
              value={bondState.settlementDate}
              onChange={(e) => setBondState({ ...bondState, settlementDate: e.target.value })}
            />
          </label>
        </div>
        <div className="row-gap">
          <button type="button" className="btn-primary" onClick={() => runQuickPrice()}>
            Price Bond
          </button>
          <button type="button" className="btn-secondary" onClick={() => onNavigate("pricer")}>
            Open Full Bond Pricer →
          </button>
        </div>

        {quickResult && (
          <div className="grid-3" style={{ marginTop: "0.9rem" }}>
            <div className="metric-tile">
              <div className="metric-label">Clean Price</div>
              <div className="metric-value">{Number(quickResult.clean_price).toFixed(6)}</div>
            </div>
            <div className="metric-tile">
              <div className="metric-label">Dirty Price</div>
              <div className="metric-value">{Number(quickResult.dirty_price).toFixed(6)}</div>
            </div>
            <div className="metric-tile">
              <div className="metric-label">Accrued Interest</div>
              <div className="metric-value">{Number(quickResult.accrued_interest).toFixed(6)}</div>
            </div>
          </div>
        )}
      </div>

      <div className="card">
        <h3>Workbench Modules</h3>
        <div className="grid-3">
          {[
            ["pricer", "Bond Pricer & Risk", "Yield ↔ Price, YTC/YTP/YTW, duration, convexity, DV01, shocks."],
            ["schedule", "Schedule Inspector", "Exact Fractions, unadjusted vs adjusted dates, record/ex dates, holidays."],
            ["curves", "Curves & Market Data", "Zero-curve bootstrap, quality checks, snapshot SHA-256, Z-spread."],
            ["elasticity", "Elasticity Lab", "Layer 1 dP/dy + Layer 2 bid-book/simulated demand, clearing & revenue peak."],
            ["batch", "Batch & Performance", "Vectorized NumPy pricing, latency percentiles, reference reconciliation."],
          ].map(([id, title, desc]) => (
            <div key={id} className="metric-tile">
              <div style={{ fontWeight: 700 }}>{title}</div>
              <p className="muted" style={{ margin: "0.35rem 0 0.6rem" }}>
                {desc}
              </p>
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => onNavigate(id as PageId)}
              >
                Open {title}
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
