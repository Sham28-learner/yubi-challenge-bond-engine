import { useState } from "react";
import { apiPost, EngineApiError } from "../api";
import { AlertsPanel, HashChip } from "../components/SharedWidgets";
import { EnvelopeMeta } from "../types";

interface BatchResponse extends EnvelopeMeta {
  count: number;
  mode: string;
  timing: {
    pack_ms: number;
    kernel_ms: number;
    total_ms: number;
    kernel_bonds_per_sec: number;
    end_to_end_bonds_per_sec: number;
  };
  reconciliation: {
    sample_size: number;
    passed: boolean;
    max_dirty_diff: number;
    max_clean_diff: number;
    max_yield_diff: number;
    max_mod_dur_diff: number;
  } | null;
  results: {
    index: number;
    yield_rate: string;
    dirty_price: string;
    clean_price: string;
    accrued_interest: string;
    modified_duration: string;
    convexity: string;
    dv01: string;
  }[];
}

const SAMPLE_BATCH_CSV = `issue_date,maturity_date,settlement_date,face_value,coupon_rate,frequency,day_count,business_day_convention,calendar,yield_rate
2024-01-15,2026-01-15,2025-04-15,100,0.0700,2,ACT/ACT ICMA,Following,india_nse,0.0680
2024-01-15,2027-01-15,2025-04-15,100,0.0750,2,ACT/ACT ICMA,Following,india_nse,0.0725
2024-01-15,2029-01-15,2025-04-15,100,0.0800,2,30/360 US,Modified Following,india_nse,0.0760
2024-01-15,2031-01-15,2025-04-15,1000,0.0718,2,ACT/365F,Following,india_nse,0.0740`;

export function BatchPage({ onCopyPermalink }: { onCopyPermalink: () => string }) {
  const [csvText, setCsvText] = useState(SAMPLE_BATCH_CSV);
  const [reconcile, setReconcile] = useState(true);
  const [out, setOut] = useState<BatchResponse | null>(null);
  const [error, setError] = useState<EngineApiError | null>(null);

  const runBatch = async () => {
    setError(null);
    try {
      const res = await apiPost<BatchResponse>("/batch", { csv_text: csvText, reconcile });
      setOut(res);
    } catch (err) {
      setError(err instanceof EngineApiError ? err : null);
    }
  };

  const handleBatchFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setCsvText(String(reader.result ?? ""));
    };
    reader.readAsText(file);
    e.target.value = "";
  };

  const downloadCsv = () => {
    if (!out) return;
    const header = "index,yield_rate,dirty_price,clean_price,accrued_interest,modified_duration,convexity,dv01";
    const rows = out.results.map(
      (r) =>
        `${r.index},${r.yield_rate},${r.dirty_price},${r.clean_price},${r.accrued_interest},${r.modified_duration},${r.convexity},${r.dv01}`
    );
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "batch_results.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: "0.75rem" }}>
          <h2 style={{ margin: 0 }}>Batch & Performance</h2>
          <HashChip meta={out} onCopyPermalink={onCopyPermalink} />
        </div>
        <AlertsPanel error={error} warnings={out?.warnings ?? []} />

        <label className="field" style={{ marginBottom: "0.75rem" }}>
          Bond Portfolio CSV
          <textarea rows={6} value={csvText} onChange={(e) => setCsvText(e.target.value)} />
        </label>

        <div className="row-gap">
          <button type="button" className="btn-primary" onClick={runBatch}>
            Run Vectorized Batch
          </button>
          <label className="file-upload-label">
            Upload Portfolio (.csv)
            <input
              type="file"
              accept=".csv"
              className="file-upload-input"
              onChange={handleBatchFileUpload}
            />
          </label>
          <label className="row-gap small-text">
            <input
              type="checkbox"
              checked={reconcile}
              onChange={(e) => setReconcile(e.target.checked)}
            />
            Reconcile against 34-digit Decimal reference path
          </label>
          {out && (
            <button type="button" className="btn-secondary" onClick={downloadCsv}>
              Download Results CSV
            </button>
          )}
        </div>
      </div>

      {out && (
        <div className="card">
          <h3>Live Batch Run Summary ({out.count} bonds)</h3>
          <div className="grid-4" style={{ marginBottom: "0.9rem" }}>
            <div className="metric-tile">
              <div className="metric-label">Pack Time</div>
              <div className="metric-value">{out.timing.pack_ms.toFixed(2)} ms</div>
            </div>
            <div className="metric-tile">
              <div className="metric-label">NumPy Kernel</div>
              <div className="metric-value">{out.timing.kernel_ms.toFixed(3)} ms</div>
            </div>
            <div className="metric-tile">
              <div className="metric-label">Kernel Throughput</div>
              <div className="metric-value">
                {Math.round(out.timing.kernel_bonds_per_sec).toLocaleString()} /s
              </div>
            </div>
            <div className="metric-tile">
              <div className="metric-label">Reconciliation</div>
              <div className="metric-value">
                {out.reconciliation
                  ? out.reconciliation.passed
                    ? `PASS (Δ=${out.reconciliation.max_dirty_diff.toExponential(1)})`
                    : "FAIL"
                  : "Skipped"}
              </div>
            </div>
          </div>

          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Yield</th>
                  <th>Dirty Price</th>
                  <th>Clean Price</th>
                  <th>Accrued</th>
                  <th>ModDur</th>
                  <th>Convexity</th>
                  <th>DV01</th>
                </tr>
              </thead>
              <tbody>
                {out.results.map((r) => (
                  <tr key={r.index} className="mono">
                    <td>{r.index}</td>
                    <td>{Number(r.yield_rate).toFixed(6)}</td>
                    <td>{r.dirty_price}</td>
                    <td>{r.clean_price}</td>
                    <td>{r.accrued_interest}</td>
                    <td>{Number(r.modified_duration).toFixed(4)}</td>
                    <td>{Number(r.convexity).toFixed(2)}</td>
                    <td>{Number(r.dv01).toFixed(5)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <h3>Recorded Benchmark Reference (5,000-Bond Suite, Phase 6)</h3>
        <p className="small-text muted">
          Environment: Windows 11, AMD64, 12 CPUs, Python 3.12.16, NumPy 2.5.5, seed=20261205, 20
          measured runs (2 warmup).
        </p>
        <div className="grid-4">
          <div className="metric-tile">
            <div className="metric-label">Price+Risk Kernel</div>
            <div className="metric-value">229,252 bonds/s</div>
            <div className="small-text muted">p50: 21.0 ms · p95: 29.2 ms</div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">Yield-Solve Kernel</div>
            <div className="metric-value">23,176 bonds/s</div>
            <div className="small-text muted">p50: 214.0 ms · p95: 244.1 ms</div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">End-to-End (w/ Pack)</div>
            <div className="metric-value">1,046 bonds/s</div>
            <div className="small-text muted">Schedule build is 99% of time</div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">200-Sample Drift</div>
            <div className="metric-value">5.12e-13</div>
            <div className="small-text muted">Yield drift: 9.51e-12</div>
          </div>
        </div>
      </div>
    </div>
  );
}
