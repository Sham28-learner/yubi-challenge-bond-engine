import { useEffect, useState } from "react";
import { apiPost, cleanTermSheetPayload, EngineApiError } from "../api";
import { AlertsPanel, ConventionChip, HashChip } from "../components/SharedWidgets";
import { EnvelopeMeta, SharedBondState } from "../types";

interface ScheduleResponse extends EnvelopeMeta {
  periods: {
    period_index: number;
    accrual_start: string;
    accrual_end: string;
    payment_date: string;
    record_date: string;
    ex_date: string;
    day_count_fraction: string;
    day_count_decimal: string;
    coupon_rate: string;
    principal_outstanding: string;
    coupon_amount: string;
    principal_payment: string;
    total_cash_flow: string;
    is_stub: boolean;
    holiday_adjusted: boolean;
  }[];
  call_events: { option_type: string; unadjusted_date: string; adjusted_date: string; price: string }[];
  put_events: { option_type: string; unadjusted_date: string; adjusted_date: string; price: string }[];
  calendar_metadata: {
    name: string;
    covered_years: number[];
    verified: boolean;
    source: string;
    holidays: string[];
  } | null;
}

export function SchedulePage({
  bondState,
  onCopyPermalink,
}: {
  bondState: SharedBondState;
  onCopyPermalink: () => string;
}) {
  const [data, setData] = useState<ScheduleResponse | null>(null);
  const [error, setError] = useState<EngineApiError | null>(null);

  const loadSchedule = async () => {
    setError(null);
    try {
      const out = await apiPost<ScheduleResponse>("/schedule", {
        term_sheet: cleanTermSheetPayload(bondState.termSheet),
      });
      setData(out);
    } catch (err) {
      setError(err instanceof EngineApiError ? err : null);
    }
  };

  useEffect(() => {
    loadSchedule();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bondState]);

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: "0.75rem" }}>
          <h2 style={{ margin: 0 }}>Schedule Inspector</h2>
          <div className="row-gap">
            <ConventionChip
              templateName={data?.template_name ?? bondState.termSheet.template}
              verified={data?.template_verified ?? false}
            />
            <HashChip meta={data} onCopyPermalink={onCopyPermalink} />
          </div>
        </div>
        <p className="muted">
          Inspecting shared bond ({bondState.termSheet.issue_date} → {bondState.termSheet.maturity_date},
          {" "}{bondState.termSheet.day_count}, {bondState.termSheet.business_day_convention}, EOM=
          {String(bondState.termSheet.end_of_month)}).
        </p>

        <AlertsPanel error={error} warnings={data?.warnings ?? []} />

        {data && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Accrual Start</th>
                  <th>Unadj End</th>
                  <th>Payment Date</th>
                  <th>Record Date</th>
                  <th>Ex Date</th>
                  <th>DCF (Exact)</th>
                  <th>Principal</th>
                  <th>Coupon</th>
                  <th>Total CF</th>
                  <th>Flags</th>
                </tr>
              </thead>
              <tbody>
                {data.periods.map((p) => (
                  <tr key={p.period_index} className="mono">
                    <td>{p.period_index}</td>
                    <td>{p.accrual_start}</td>
                    <td>{p.accrual_end}</td>
                    <td>{p.payment_date}</td>
                    <td>{p.record_date}</td>
                    <td>{p.ex_date}</td>
                    <td>{p.day_count_fraction}</td>
                    <td>{Number(p.principal_outstanding).toFixed(2)}</td>
                    <td>{Number(p.coupon_amount).toFixed(4)}</td>
                    <td>{Number(p.total_cash_flow).toFixed(4)}</td>
                    <td>
                      {p.holiday_adjusted && <span className="chip chip-warn">Holiday Adj</span>}{" "}
                      {p.is_stub && <span className="chip chip-neutral">Stub</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {data?.calendar_metadata && (
        <div className="card">
          <h3>Calendar & Holiday Coverage: {data.calendar_metadata.name}</h3>
          <p className="small-text muted">
            Source: {data.calendar_metadata.source || "N/A"} · Covered years:{" "}
            <span className="mono">{data.calendar_metadata.covered_years.join(", ")}</span> ·
            Verified: <strong>{String(data.calendar_metadata.verified)}</strong>
          </p>
          <div className="mono small-text" style={{ maxHeight: "140px", overflowY: "auto" }}>
            {data.calendar_metadata.holidays.join(" · ")}
          </div>
        </div>
      )}
    </div>
  );
}
