import { useEffect, useState } from "react";
import { apiPost, cleanTermSheetPayload, EngineApiError } from "../api";
import {
  AlertsPanel,
  HashChip,
  SvgLineChart,
} from "../components/SharedWidgets";
import { EnvelopeMeta, SharedBondState } from "../types";

interface ElasticityResponse extends EnvelopeMeta {
  layer1: {
    dirty_price: string;
    clean_price: string;
    dp_dy: string;
    modified_duration: string;
    dv01: string;
    relative_sensitivity: string;
  };
  yield_rate: string;
  basis_price: string;
  price_basis: string;
  demand: string;
  d_demand_dy: string;
  elasticity: string;
  revenue: string;
  is_simulation: boolean;
  demand_label: string;
  seed: number | null;
  headroom: string | null;
  clearing: {
    covered: boolean;
    issue_size: string;
    clearing_yield: string | null;
    demand_at_clearing: string;
    shortfall: string;
  } | null;
  revenue_peak: {
    yield_rate: string;
    elasticity: string;
    revenue: string;
    demand: string;
    basis_price: string;
  } | null;
  curve_series: {
    yield_rate: string;
    basis_price: string;
    demand: string;
    elasticity: string;
    revenue: string;
  }[];
}

const DEFAULT_BIDBOOK_CSV = `bidder_id,bid_yield,quantity
INST-01,0.0695,150
INST-02,0.0705,200
INST-03,0.0715,250
INST-04,0.0725,300
INST-05,0.0735,200
INST-06,0.0745,150`;

export function ElasticityPage({
  bondState,
  onCopyPermalink,
}: {
  bondState: SharedBondState;
  onCopyPermalink: () => string;
}) {
  const [demandMode, setDemandMode] = useState<"logistic" | "empirical" | "simulated_book">(
    "logistic"
  );
  const [priceBasis, setPriceBasis] = useState<"dirty" | "clean">("dirty");
  const [issueSize, setIssueSize] = useState("600");
  const [dMax, setDMax] = useState("1000");
  const [steepness, setSteepness] = useState("150");
  const [seed, setSeed] = useState(42);
  const [bidBookCsv, setBidBookCsv] = useState(DEFAULT_BIDBOOK_CSV);
  const [out, setOut] = useState<ElasticityResponse | null>(null);
  const [error, setError] = useState<EngineApiError | null>(null);

  const runElasticity = async () => {
    setError(null);
    try {
      const res = await apiPost<ElasticityResponse>("/elasticity", {
        term_sheet: cleanTermSheetPayload(bondState.termSheet),
        yield_rate: bondState.yieldRate,
        settlement_date: bondState.settlementDate,
        price_basis: priceBasis,
        demand_mode: demandMode,
        issue_size: issueSize || null,
        d_max: dMax,
        midpoint_yield: bondState.yieldRate,
        steepness,
        seed,
        bid_book_csv: demandMode === "empirical" ? bidBookCsv : null,
      });
      setOut(res);
    } catch (err) {
      setError(err instanceof EngineApiError ? err : null);
    }
  };

  const handleBidFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setBidBookCsv(String(reader.result ?? ""));
      setDemandMode("empirical");
    };
    reader.readAsText(file);
    e.target.value = "";
  };

  useEffect(() => {
    runElasticity();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: "0.75rem" }}>
          <div className="row-gap">
            <h2 style={{ margin: 0 }}>Elasticity Lab</h2>
            {out?.is_simulation && (
              <span className="chip chip-sim">SIMULATION (seed={out.seed})</span>
            )}
          </div>
          <HashChip meta={out} onCopyPermalink={onCopyPermalink} />
        </div>

        <AlertsPanel error={error} warnings={out?.warnings ?? []} />

        <div className="form-grid" style={{ marginBottom: "0.85rem" }}>
          <label className="field">
            Demand Source
            <select
              value={demandMode}
              onChange={(e) =>
                setDemandMode(e.target.value as "logistic" | "empirical" | "simulated_book")
              }
            >
              <option value="logistic">Parametric Logistic Model (Simulation)</option>
              <option value="simulated_book">Seeded Bid Book (Simulation)</option>
              <option value="empirical">Empirical Bid Book (CSV)</option>
            </select>
          </label>
          <label className="field">
            Price Basis (Q-06)
            <select
              value={priceBasis}
              onChange={(e) => setPriceBasis(e.target.value as "dirty" | "clean")}
            >
              <option value="dirty">Dirty Price (Default)</option>
              <option value="clean">Clean Price</option>
            </select>
          </label>
          <label className="field">
            Issue Size
            <input value={issueSize} onChange={(e) => setIssueSize(e.target.value)} />
          </label>
          {demandMode !== "empirical" && (
            <>
              <label className="field">
                Total Capacity / Size
                <input value={dMax} onChange={(e) => setDMax(e.target.value)} />
              </label>
              <label className="field">
                Seed
                <input
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value))}
                />
              </label>
            </>
          )}
          {demandMode === "logistic" && (
            <label className="field">
              Steepness (k)
              <input value={steepness} onChange={(e) => setSteepness(e.target.value)} />
            </label>
          )}
        </div>

        {demandMode === "empirical" && (
          <label className="field" style={{ marginBottom: "0.85rem" }}>
            Bid Book CSV (bidder_id,bid_yield,quantity)
            <textarea rows={5} value={bidBookCsv} onChange={(e) => setBidBookCsv(e.target.value)} />
          </label>
        )}

        <div className="row-gap">
          <button type="button" className="btn-primary" onClick={runElasticity}>
            Compute Layered Elasticity & Clearing Yield
          </button>
          <label className="file-upload-label">
            Upload Bid Book (.csv)
            <input
              type="file"
              accept=".csv"
              className="file-upload-input"
              onChange={handleBidFileUpload}
            />
          </label>
        </div>
      </div>

      {out && (
        <>
          <div className="grid-2">
            <div className="card">
              <h3>Layer 1: Exact Price–Yield Sensitivity</h3>
              <div className="grid-2">
                <div className="metric-tile">
                  <div className="metric-label">Basis Price ({out.price_basis})</div>
                  <div className="metric-value">{Number(out.basis_price).toFixed(4)}</div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">dP / dy</div>
                  <div className="metric-value">{Number(out.layer1.dp_dy).toFixed(4)}</div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">Modified Duration</div>
                  <div className="metric-value">
                    {Number(out.layer1.modified_duration).toFixed(4)}
                  </div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">DV01</div>
                  <div className="metric-value">{Number(out.layer1.dv01).toFixed(5)}</div>
                </div>
              </div>
            </div>

            <div className="card">
              <h3>Layer 2: Demand Elasticity & Clearing</h3>
              <div className="grid-2">
                <div className="metric-tile">
                  <div className="metric-label">Elasticity (ε)</div>
                  <div className="metric-value">{Number(out.elasticity).toFixed(4)}</div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">Demand D(y)</div>
                  <div className="metric-value">{Number(out.demand).toFixed(2)}</div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">Clearing Yield</div>
                  <div className="metric-value">
                    {out.clearing?.covered && out.clearing.clearing_yield
                      ? `${(Number(out.clearing.clearing_yield) * 100).toFixed(4)}%`
                      : `Shortfall (${out.clearing?.shortfall ?? "N/A"})`}
                  </div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">Revenue Peak (|ε|=1)</div>
                  <div className="metric-value">
                    {out.revenue_peak
                      ? `${(Number(out.revenue_peak.yield_rate) * 100).toFixed(4)}%`
                      : "N/A (empirical)"}
                  </div>
                </div>
              </div>
              {out.headroom !== null && (
                <p className="small-text muted" style={{ marginBottom: 0, marginTop: "0.6rem" }}>
                  Headroom vs issue size ({issueSize}):{" "}
                  <strong className="mono">{Number(out.headroom).toFixed(2)}</strong> (when issue
                  size binds, |ε| measures demand buffer before book shortfall).
                </p>
              )}
            </div>
          </div>

          <div className="grid-3">
            <SvgLineChart
              title="Demand D(y) vs Yield"
              xLabel="Yield"
              yLabel="Demand"
              points={out.curve_series.map((pt) => ({
                x: Number(pt.yield_rate),
                y: Number(pt.demand),
              }))}
              stroke="#0f766e"
            />
            <SvgLineChart
              title="Elasticity ε vs Yield"
              xLabel="Yield"
              yLabel="ε"
              points={out.curve_series.map((pt) => ({
                x: Number(pt.yield_rate),
                y: Number(pt.elasticity),
              }))}
              marker={
                out.revenue_peak
                  ? {
                      x: Number(out.revenue_peak.yield_rate),
                      y: Number(out.revenue_peak.elasticity),
                      label: "|ε|=1 Peak",
                    }
                  : null
              }
              stroke="#7c3aed"
            />
            <SvgLineChart
              title="Issuer Revenue R(y) = P·D"
              xLabel="Yield"
              yLabel="Revenue"
              points={out.curve_series.map((pt) => ({
                x: Number(pt.yield_rate),
                y: Number(pt.revenue),
              }))}
              marker={
                out.revenue_peak
                  ? {
                      x: Number(out.revenue_peak.yield_rate),
                      y: Number(out.revenue_peak.revenue),
                      label: "Peak",
                    }
                  : null
              }
              stroke="#b45309"
            />
          </div>
        </>
      )}
    </div>
  );
}
