import { useEffect, useState } from "react";
import { apiPost, cleanTermSheetPayload, EngineApiError } from "../api";
import {
  AlertsPanel,
  HashChip,
  SvgLineChart,
} from "../components/SharedWidgets";
import { EnvelopeMeta, SharedBondState, WarningItem } from "../types";

interface ValidateResponse extends EnvelopeMeta {
  as_of: string;
  quote_type: string;
  interpolation: string;
  source: string;
  snapshot_hash: string;
  points: { tenor_years: string; rate: string; frequency: number }[];
}

interface CurveResponse extends EnvelopeMeta {
  as_of: string;
  interpolation: string;
  source: string;
  snapshot_hash: string;
  nodes: { tenor_years: string; zero_rate: string; discount_factor: string }[];
  bond_price: { dirty_price: string; clean_price: string; accrued_interest: string } | null;
  z_spread: { z_spread: string; z_spread_bps: string; iterations: number } | null;
}

const DEFAULT_CSV = `tenor_years,rate,frequency
0.5,0.0650,2
1,0.0665,2
2,0.0680,2
5,0.0705,2
10,0.0725,2`;

export function CurvesPage({
  bondState,
  onCopyPermalink,
}: {
  bondState: SharedBondState;
  onCopyPermalink: () => string;
}) {
  const [sourceMode, setSourceMode] = useState<"sample" | "csv">("sample");
  const [asOf, setAsOf] = useState("2026-12-01");
  const [quoteType, setQuoteType] = useState<"par" | "zero">("par");
  const [interpolation, setInterpolation] = useState<"log_linear" | "linear">("log_linear");
  const [csvText, setCsvText] = useState(DEFAULT_CSV);
  const [marketPrice, setMarketPrice] = useState(bondState.marketPrice);
  const [valOut, setValOut] = useState<ValidateResponse | null>(null);
  const [curveOut, setCurveOut] = useState<CurveResponse | null>(null);
  const [error, setError] = useState<EngineApiError | null>(null);

  const runCurve = async () => {
    setError(null);
    const snapReq =
      sourceMode === "sample"
        ? { snapshot_name: "sample_par_curve", reference_date: bondState.settlementDate }
        : {
            as_of: asOf,
            quote_type: quoteType,
            interpolation,
            csv_text: csvText,
            reference_date: bondState.settlementDate,
          };

    try {
      const val = await apiPost<ValidateResponse>("/marketdata/validate", snapReq);
      setValOut(val);

      const crv = await apiPost<CurveResponse>("/curve", {
        ...snapReq,
        term_sheet: cleanTermSheetPayload(bondState.termSheet),
        settlement_date: bondState.settlementDate,
        market_price: marketPrice,
        price_type: "clean",
      });
      setCurveOut(crv);
    } catch (err) {
      setError(err instanceof EngineApiError ? err : null);
    }
  };

  const handleCurveFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const content = String(reader.result ?? "");
      if (file.name.toLowerCase().endsWith(".json")) {
        try {
          const parsed = JSON.parse(content) as {
            as_of?: string;
            quote_type?: "par" | "zero";
            interpolation?: "log_linear" | "linear";
            points?: { tenor_years: string | number; rate: string | number; frequency?: number }[];
          };
          if (parsed.as_of) setAsOf(parsed.as_of);
          if (parsed.quote_type) setQuoteType(parsed.quote_type);
          if (parsed.interpolation) setInterpolation(parsed.interpolation);
          if (parsed.points?.length) {
            const rows = parsed.points.map(
              (p) => `${p.tenor_years},${p.rate},${p.frequency ?? 2}`
            );
            setCsvText(["tenor_years,rate,frequency", ...rows].join("\n"));
          }
          setSourceMode("csv");
        } catch (err) {
          setError(new EngineApiError({ code: "E_INVALID_INPUT", message: String(err) }));
        }
      } else {
        setCsvText(content);
        setSourceMode("csv");
      }
    };
    reader.readAsText(file);
    e.target.value = "";
  };

  useEffect(() => {
    runCurve();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const warnings: WarningItem[] = curveOut?.warnings ?? valOut?.warnings ?? [];

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: "0.75rem" }}>
          <h2 style={{ margin: 0 }}>Curves & Market Data</h2>
          <HashChip meta={curveOut} onCopyPermalink={onCopyPermalink} />
        </div>

        <AlertsPanel error={error} warnings={warnings} />

        <div className="form-grid" style={{ marginBottom: "0.85rem" }}>
          <label className="field">
            Snapshot Source
            <select
              value={sourceMode}
              onChange={(e) => setSourceMode(e.target.value as "sample" | "csv")}
            >
              <option value="sample">Sample INR Benchmark Par Curve</option>
              <option value="csv">Upload / Paste CSV Snapshot</option>
            </select>
          </label>
          {sourceMode === "csv" && (
            <>
              <label className="field">
                As-Of Date
                <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
              </label>
              <label className="field">
                Quote Type
                <select
                  value={quoteType}
                  onChange={(e) => setQuoteType(e.target.value as "par" | "zero")}
                >
                  <option value="par">Par Yields</option>
                  <option value="zero">Zero Rates</option>
                </select>
              </label>
              <label className="field">
                Interpolation
                <select
                  value={interpolation}
                  onChange={(e) => setInterpolation(e.target.value as "log_linear" | "linear")}
                >
                  <option value="log_linear">Log-Linear (Discount Factors)</option>
                  <option value="linear">Linear (Zero Rates)</option>
                </select>
              </label>
            </>
          )}
          <label className="field">
            Market Clean Price (for Z-spread)
            <input value={marketPrice} onChange={(e) => setMarketPrice(e.target.value)} />
          </label>
        </div>

        {sourceMode === "csv" && (
          <label className="field" style={{ marginBottom: "0.85rem" }}>
            Curve CSV (tenor_years,rate,frequency)
            <textarea rows={6} value={csvText} onChange={(e) => setCsvText(e.target.value)} />
          </label>
        )}

        <div className="row-gap">
          <button type="button" className="btn-primary" onClick={runCurve}>
            Validate Snapshot, Bootstrap Curve & Solve Z-Spread
          </button>
          <label className="file-upload-label">
            Upload Snapshot (.csv / .json)
            <input
              type="file"
              accept=".csv,.json"
              className="file-upload-input"
              onChange={handleCurveFileUpload}
            />
          </label>
        </div>
      </div>

      {curveOut && (
        <div className="grid-2">
          <div className="card">
            <h3>Zero Curve ({curveOut.interpolation})</h3>
            <SvgLineChart
              title="Continuous Zero Rate vs Tenor (Years)"
              xLabel="Tenor (Y)"
              yLabel="Zero Rate"
              points={curveOut.nodes.map((n) => ({
                x: Number(n.tenor_years),
                y: Number(n.zero_rate),
              }))}
              stroke="#0f766e"
            />
            <p className="mono small-text muted" style={{ marginBottom: 0 }}>
              Snapshot SHA-256: {curveOut.snapshot_hash}
            </p>
          </div>

          <div className="card">
            <h3>Bond Price on Curve & Z-Spread</h3>
            {curveOut.bond_price && (
              <div className="grid-3" style={{ marginBottom: "0.9rem" }}>
                <div className="metric-tile">
                  <div className="metric-label">Curve Clean Price</div>
                  <div className="metric-value">
                    {Number(curveOut.bond_price.clean_price).toFixed(6)}
                  </div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">Curve Dirty Price</div>
                  <div className="metric-value">
                    {Number(curveOut.bond_price.dirty_price).toFixed(6)}
                  </div>
                </div>
                <div className="metric-tile">
                  <div className="metric-label">Z-Spread (bps)</div>
                  <div className="metric-value">
                    {curveOut.z_spread
                      ? Number(curveOut.z_spread.z_spread_bps).toFixed(2)
                      : "—"}
                  </div>
                </div>
              </div>
            )}

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Tenor (Y)</th>
                    <th>Zero Rate</th>
                    <th>Discount Factor</th>
                  </tr>
                </thead>
                <tbody>
                  {curveOut.nodes.map((n) => (
                    <tr key={n.tenor_years} className="mono">
                      <td>{n.tenor_years}</td>
                      <td>{(Number(n.zero_rate) * 100).toFixed(4)}%</td>
                      <td>{Number(n.discount_factor).toFixed(6)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
