import { ApiErrorPayload, TermSheetDraft } from "./types";

export class EngineApiError extends Error {
  code: string;
  details: Record<string, unknown>;

  constructor(payload: ApiErrorPayload) {
    super(`[${payload.code}] ${payload.message}`);
    this.code = payload.code;
    this.details = payload.details ?? {};
  }
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(path);
  const data = await res.json();
  if (!res.ok) {
    if (data?.error) {
      throw new EngineApiError(data.error);
    }
    throw new EngineApiError({ code: "E_HTTP", message: res.statusText });
  }
  return data as T;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) {
    if (data?.error) {
      throw new EngineApiError(data.error);
    }
    throw new EngineApiError({
      code: "E_HTTP",
      message: data?.detail ? JSON.stringify(data.detail) : res.statusText,
    });
  }
  return data as T;
}

export function cleanTermSheetPayload(draft: TermSheetDraft): Record<string, unknown> {
  const payload: Record<string, unknown> = {
    currency: draft.currency || "INR",
    instrument_type: draft.instrument_type,
    issue_date: draft.issue_date,
    maturity_date: draft.maturity_date,
    face_value: draft.face_value,
    frequency: draft.instrument_type === "zero" ? 0 : draft.frequency,
    day_count: draft.day_count,
    business_day_convention: draft.business_day_convention,
    calendar: draft.calendar,
    end_of_month: draft.end_of_month,
    call_schedule: draft.call_schedule,
    put_schedule: draft.put_schedule,
  };
  if (draft.isin) payload.isin = draft.isin;
  if (draft.issuer) payload.issuer = draft.issuer;
  if (draft.first_coupon_date) payload.first_coupon_date = draft.first_coupon_date;
  if (draft.last_coupon_date) payload.last_coupon_date = draft.last_coupon_date;
  if (draft.settlement_days !== undefined) payload.settlement_days = draft.settlement_days;
  if (draft.record_date_days !== undefined) payload.record_date_days = draft.record_date_days;
  if (draft.redemption_value) payload.redemption_value = draft.redemption_value;
  if (draft.instrument_type !== "zero" && draft.coupon_rate) {
    payload.coupon_rate = draft.coupon_rate;
  }
  if (draft.instrument_type === "floating") {
    payload.benchmark_name = draft.benchmark_name || "MIBOR";
    payload.spread = draft.spread || "0.0050";
  }
  if (draft.template) payload.template = draft.template;
  return payload;
}
