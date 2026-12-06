import { useEffect, useState } from "react";
import { apiPost, cleanTermSheetPayload, EngineApiError } from "../api";
import {
  AlertsPanel,
  ConventionChip,
  HashChip,
  SvgLineChart,
  TemplateAndUploadBar,
} from "../components/SharedWidgets";
import {
  EnvelopeMeta,
  PageId,
  SharedBondState,
  VersionInfo,
  WarningItem,
} from "../types";

interface PriceApiResponse extends EnvelopeMeta {
  dirty_price: string;
  clean_price: string;
  accrued_interest: string;
  yield_rate: string;
  w_fraction: string;
  rounded: Record<string, string>;
  price_yield_curve: { yield_rate: string; dirty_price: string; clean_price: string }[];
}

interface YieldApiResponse extends EnvelopeMeta {
  ytm: string;
  method: string;
  iterations: number;
  dirty_price: string;
  clean_price: string;
  accrued_interest: string;
  ytc: { ytc: string; workout_date: string } | null;
  ytp: { ytp: string; workout_date: string } | null;
  ytw: { worst_yield: string; workout_date: string; workout_type: string; workout_price: string };
}

interface RiskApiResponse extends EnvelopeMeta {
  macaulay_duration: string;
  modified_duration: string;
  convexity: string;
  dv01: string;
  dp_dy: string;
  scenarios: {
    shock_bps: string;
    shocked_yield: string;
    dirty_price: string;
    price_change: string;
    taylor_approx_change: string;
  }[];
}

interface SchedulePreviewResponse extends EnvelopeMeta {
  periods: {
    period_index: number;
    payment_date: string;
    day_count_fraction: string;
    coupon_amount: string;
    total_cash_flow: string;
  }[];
}

const DAY_COUNTS = [
  "30/360 US",
  "30E/360",
  "30E/360 ISDA",
  "ACT/360",
  "ACT/365F",
  "ACT/ACT ISDA",
  "ACT/ACT ICMA",
];

const BDC_OPTIONS = ["Following", "Modified Following", "Preceding", "Unadjusted"];

export function PricerPage({
  bondState,
  setBondState,
  versionInfo,
  onCopyPermalink,
  onNavigate,
}: {
  bondState: SharedBondState;
  setBondState: (next: SharedBondState) => void;
  versionInfo: VersionInfo | null;
  onCopyPermalink: () => string;
  onNavigate: (page: PageId) => void;
}) {
  const [mode, setMode] = useState<"y2p" | "p2y">("y2p");
  const [priceType, setPriceType] = useState<"clean" | "dirty">("clean");
  const [priceOut, setPriceOut] = useState<PriceApiResponse | null>(null);
  const [yieldOut, setYieldOut] = useState<YieldApiResponse | null>(null);
  const [riskOut, setRiskOut] = useState<RiskApiResponse | null>(null);
  const [schedOut, setSchedOut] = useState<SchedulePreviewResponse | null>(null);
  const [error, setError] = useState<EngineApiError | null>(null);
  const [loading, setLoading] = useState(false);

  const ts = bondState.termSheet;

  const applyTemplate = (tplName: string) => {
    if (!tplName) {
      setBondState({ ...bondState, termSheet: { ...ts, template: undefined } });
      return;
    }
    const found = versionInfo?.templates.find((t) => t.name === tplName);
    if (!found) return;
    setBondState({
      ...bondState,
      termSheet: {
        ...ts,
        template: found.name,
        instrument_type: found.frequency === 0 ? "zero" : "fixed",
        frequency: found.frequency,
        day_count: found.day_count,
        business_day_convention: found.business_day_convention,
        calendar: found.calendar,
        settlement_days: found.settlement_days,
        record_date_days: found.record_date_days,
        end_of_month: found.end_of_month,
      },
    });
  };

  const runCalculate = async (overrideState?: SharedBondState) => {
    const active = overrideState ?? bondState;
    const activeTs = active.termSheet;
    setLoading(true);
    setError(null);
    const payloadTs = cleanTermSheetPayload(activeTs);
    try {
      const sched = await apiPost<SchedulePreviewResponse>("/schedule", { term_sheet: payloadTs });
      setSchedOut(sched);

      let activeYield = active.yieldRate;
      if (mode === "y2p") {
        const px = await apiPost<PriceApiResponse>("/price", {
          term_sheet: payloadTs,
          yield_rate: active.yieldRate,
          settlement_date: active.settlementDate,
          price_places: active.pricePlaces,
          include_curve_series: true,
        });
        setPriceOut(px);
        setYieldOut(null);
      } else {
        const yRes = await apiPost<YieldApiResponse>("/yield", {
          term_sheet: payloadTs,
          price: active.marketPrice,
          settlement_date: active.settlementDate,
          price_type: priceType,
        });
        setYieldOut(yRes);
        activeYield = yRes.ytm;
        const px = await apiPost<PriceApiResponse>("/price", {
          term_sheet: payloadTs,
          yield_rate: activeYield,
          settlement_date: active.settlementDate,
          price_places: active.pricePlaces,
          include_curve_series: true,
        });
        setPriceOut(px);
      }

      const rk = await apiPost<RiskApiResponse>("/risk", {
        term_sheet: payloadTs,
        yield_rate: activeYield,
        settlement_date: active.settlementDate,
      });
      setRiskOut(rk);
    } catch (err) {
      setError(err instanceof EngineApiError ? err : new EngineApiError({ code: "E_UNKNOWN", message: String(err) }));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runCalculate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const activeMeta: EnvelopeMeta | null = yieldOut ?? priceOut ?? riskOut;
  const allWarnings: WarningItem[] = activeMeta?.warnings ?? [];

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: "0.75rem" }}>
          <h2 style={{ margin: 0 }}>Bond Pricer & Risk Workbench</h2>
          <div className="row-gap">
            <ConventionChip
              templateName={activeMeta?.template_name ?? ts.template}
              verified={activeMeta?.template_verified ?? false}
            />
            <HashChip meta={activeMeta} onCopyPermalink={onCopyPermalink} />
          </div>
        </div>

        <TemplateAndUploadBar
          bondState={bondState}
          setBondState={setBondState}
          versionInfo={versionInfo}
          onApplied={(next) => runCalculate(next)}
        />

        <AlertsPanel error={error} warnings={allWarnings} />

        <div className="form-grid">
          <label className="field">
            Convention Template
            <select value={ts.template ?? ""} onChange={(e) => applyTemplate(e.target.value)}>
              <option value="">Custom (no template)</option>
              {(versionInfo?.templates ?? []).map((t) => (
                <option key={t.name} value={t.name}>
                  {t.name} ({t.verified ? "verified" : "unverified"})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Instrument Type
            <select
              value={ts.instrument_type}
              onChange={(e) =>
                setBondState({
                  ...bondState,
                  termSheet: { ...ts, instrument_type: e.target.value as typeof ts.instrument_type },
                })
              }
            >
              <option value="fixed">Fixed</option>
              <option value="zero">Zero Coupon</option>
              <option value="floating">Floating</option>
            </select>
          </label>
          <label className="field">
            Issue Date
            <input
              type="date"
              value={ts.issue_date}
              onChange={(e) =>
                setBondState({ ...bondState, termSheet: { ...ts, issue_date: e.target.value } })
              }
            />
          </label>
          <label className="field">
            Maturity Date
            <input
              type="date"
              value={ts.maturity_date}
              onChange={(e) =>
                setBondState({ ...bondState, termSheet: { ...ts, maturity_date: e.target.value } })
              }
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
          <label className="field">
            Face Value
            <input
              value={ts.face_value}
              onChange={(e) =>
                setBondState({ ...bondState, termSheet: { ...ts, face_value: e.target.value } })
              }
            />
          </label>
          {ts.instrument_type !== "zero" && (
            <label className="field">
              Coupon Rate (decimal)
              <input
                value={ts.coupon_rate}
                onChange={(e) =>
                  setBondState({ ...bondState, termSheet: { ...ts, coupon_rate: e.target.value } })
                }
              />
            </label>
          )}
          <label className="field">
            Frequency
            <select
              value={ts.instrument_type === "zero" ? 0 : ts.frequency}
              disabled={ts.instrument_type === "zero"}
              onChange={(e) =>
                setBondState({
                  ...bondState,
                  termSheet: { ...ts, frequency: Number(e.target.value) },
                })
              }
            >
              <option value={0}>0 (Zero)</option>
              <option value={1}>1 (Annual)</option>
              <option value={2}>2 (Semi-Annual)</option>
              <option value={4}>4 (Quarterly)</option>
              <option value={12}>12 (Monthly)</option>
            </select>
          </label>
          <label className="field">
            Day Count
            <select
              value={ts.day_count}
              onChange={(e) =>
                setBondState({ ...bondState, termSheet: { ...ts, day_count: e.target.value } })
              }
            >
              {DAY_COUNTS.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Business-Day Rule
            <select
              value={ts.business_day_convention}
              onChange={(e) =>
                setBondState({
                  ...bondState,
                  termSheet: { ...ts, business_day_convention: e.target.value },
                })
              }
            >
              {BDC_OPTIONS.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Calendar
            <select
              value={ts.calendar}
              onChange={(e) =>
                setBondState({ ...bondState, termSheet: { ...ts, calendar: e.target.value } })
              }
            >
              {(versionInfo?.calendars ?? ["india_nse"]).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            End of Month (EOM)
            <select
              value={ts.end_of_month ? "true" : "false"}
              onChange={(e) =>
                setBondState({
                  ...bondState,
                  termSheet: { ...ts, end_of_month: e.target.value === "true" },
                })
              }
            >
              <option value="false">False</option>
              <option value="true">True</option>
            </select>
          </label>
        </div>

        <div className="row-between" style={{ marginTop: "1rem", paddingTop: "0.85rem", borderTop: "1px solid #e2e8f0" }}>
          <div className="row-gap">
            <label className="field">
              Calculation Mode
              <select value={mode} onChange={(e) => setMode(e.target.value as "y2p" | "p2y")}>
                <option value="y2p">Yield → Price</option>
                <option value="p2y">Price → Yield</option>
              </select>
            </label>
            {mode === "y2p" ? (
              <label className="field">
                Annual Yield (decimal)
                <input
                  value={bondState.yieldRate}
                  onChange={(e) => setBondState({ ...bondState, yieldRate: e.target.value })}
                />
              </label>
            ) : (
              <>
                <label className="field">
                  Target Price
                  <input
                    value={bondState.marketPrice}
                    onChange={(e) => setBondState({ ...bondState, marketPrice: e.target.value })}
                  />
                </label>
                <label className="field">
                  Price Basis
                  <select
                    value={priceType}
                    onChange={(e) => setPriceType(e.target.value as "clean" | "dirty")}
                  >
                    <option value="clean">Clean</option>
                    <option value="dirty">Dirty</option>
                  </select>
                </label>
              </>
            )}
            <label className="field">
              Optional Call Date / Price
              <div className="row-gap">
                <input
                  type="date"
                  value={ts.call_schedule[0]?.option_date ?? ""}
                  onChange={(e) =>
                    setBondState({
                      ...bondState,
                      termSheet: {
                        ...ts,
                        call_schedule: e.target.value
                          ? [{ option_date: e.target.value, price: ts.call_schedule[0]?.price ?? "101" }]
                          : [],
                      },
                    })
                  }
                />
                <input
                  style={{ width: "80px" }}
                  placeholder="Price"
                  value={ts.call_schedule[0]?.price ?? ""}
                  onChange={(e) =>
                    ts.call_schedule[0] &&
                    setBondState({
                      ...bondState,
                      termSheet: {
                        ...ts,
                        call_schedule: [{ ...ts.call_schedule[0], price: e.target.value }],
                      },
                    })
                  }
                />
              </div>
            </label>
          </div>

          <button type="button" className="btn-primary" onClick={() => runCalculate()} disabled={loading}>
            {loading ? "Calculating..." : "Calculate Price & Risk"}
          </button>
        </div>
      </div>

      {priceOut && (
        <div className="grid-4" style={{ marginBottom: "1rem" }}>
          <div className="metric-tile">
            <div className="metric-label">Clean Price</div>
            <div className="metric-value">{priceOut.rounded.clean_price ?? priceOut.clean_price}</div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">Dirty Price</div>
            <div className="metric-value">{priceOut.rounded.dirty_price ?? priceOut.dirty_price}</div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">Accrued Interest</div>
            <div className="metric-value">
              {priceOut.rounded.accrued_interest ?? priceOut.accrued_interest}
            </div>
          </div>
          <div className="metric-tile">
            <div className="metric-label">{yieldOut ? "Solved YTM / YTW" : "Input Yield"}</div>
            <div className="metric-value">
              {yieldOut
                ? `${(Number(yieldOut.ytm) * 100).toFixed(4)}% (${yieldOut.method})`
                : `${(Number(priceOut.yield_rate) * 100).toFixed(4)}%`}
            </div>
            {yieldOut?.ytc && (
              <div className="small-text muted">
                YTC: {(Number(yieldOut.ytc.ytc) * 100).toFixed(4)}% · YTW:{" "}
                {(Number(yieldOut.ytw.worst_yield) * 100).toFixed(4)}% ({yieldOut.ytw.workout_type})
              </div>
            )}
          </div>
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <h3>Price–Yield Curve</h3>
          <SvgLineChart
            title="Dirty Price vs Annual Yield"
            xLabel="Yield"
            yLabel="Dirty Price"
            points={(priceOut?.price_yield_curve ?? []).map((pt) => ({
              x: Number(pt.yield_rate),
              y: Number(pt.dirty_price),
            }))}
            marker={
              priceOut
                ? {
                    x: Number(priceOut.yield_rate),
                    y: Number(priceOut.dirty_price),
                    label: "Current",
                  }
                : null
            }
          />
          <p className="small-text muted" style={{ marginBottom: 0 }}>
            Conventions: {ts.day_count} · freq={ts.instrument_type === "zero" ? 0 : ts.frequency} ·{" "}
            {ts.business_day_convention} · cal={ts.calendar}
          </p>
        </div>

        {riskOut && (
          <div className="card">
            <h3>Risk Panel</h3>
            <div className="grid-4" style={{ marginBottom: "0.8rem" }}>
              <div className="metric-tile">
                <div className="metric-label">Macaulay Dur</div>
                <div className="metric-value">{Number(riskOut.macaulay_duration).toFixed(4)}</div>
              </div>
              <div className="metric-tile">
                <div className="metric-label">Modified Dur</div>
                <div className="metric-value">{Number(riskOut.modified_duration).toFixed(4)}</div>
              </div>
              <div className="metric-tile">
                <div className="metric-label">Convexity</div>
                <div className="metric-value">{Number(riskOut.convexity).toFixed(2)}</div>
              </div>
              <div className="metric-tile">
                <div className="metric-label">DV01</div>
                <div className="metric-value">{Number(riskOut.dv01).toFixed(5)}</div>
              </div>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Shock (bps)</th>
                    <th>Dirty Price</th>
                    <th>Exact ΔP</th>
                    <th>Taylor ΔP</th>
                  </tr>
                </thead>
                <tbody>
                  {riskOut.scenarios.map((s) => (
                    <tr key={s.shock_bps} className="mono">
                      <td>{s.shock_bps}</td>
                      <td>{Number(s.dirty_price).toFixed(4)}</td>
                      <td>{Number(s.price_change).toFixed(4)}</td>
                      <td>{Number(s.taylor_approx_change).toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {schedOut && (
        <div className="card">
          <div className="row-between">
            <h3>Cash-Flow Preview ({schedOut.periods.length} periods)</h3>
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => onNavigate("schedule")}
            >
              Inspect Full Schedule & Holidays →
            </button>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Payment Date</th>
                  <th>Day Count (Fraction)</th>
                  <th>Coupon</th>
                  <th>Total Cash Flow</th>
                </tr>
              </thead>
              <tbody>
                {schedOut.periods.slice(0, 6).map((p) => (
                  <tr key={p.period_index} className="mono">
                    <td>{p.period_index}</td>
                    <td>{p.payment_date}</td>
                    <td>{p.day_count_fraction}</td>
                    <td>{Number(p.coupon_amount).toFixed(4)}</td>
                    <td>{Number(p.total_cash_flow).toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
