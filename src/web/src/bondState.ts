import { PageId, SharedBondState, TemplateMeta, TermSheetDraft } from "./types";

export const DEFAULT_BOND_STATE: SharedBondState = {
  termSheet: {
    isin: "IN0020240010",
    issuer: "Sample Sovereign / Corp Bond",
    currency: "INR",
    instrument_type: "fixed",
    issue_date: "2024-01-15",
    maturity_date: "2029-01-15",
    face_value: "100",
    coupon_rate: "0.0750",
    frequency: 2,
    day_count: "ACT/ACT ICMA",
    business_day_convention: "Following",
    calendar: "india_nse",
    end_of_month: false,
    settlement_days: 1,
    record_date_days: 15,
    call_schedule: [],
    put_schedule: [],
    template: "india_gsec",
  },
  settlementDate: "2025-04-15",
  yieldRate: "0.0725",
  marketPrice: "101.00",
  pricePlaces: 6,
};

export function applyTemplateToBondState(
  bondState: SharedBondState,
  tpl: TemplateMeta | null
): SharedBondState {
  const ts = bondState.termSheet;
  if (!tpl) {
    return { ...bondState, termSheet: { ...ts, template: undefined } };
  }
  return {
    ...bondState,
    termSheet: {
      ...ts,
      template: tpl.name,
      instrument_type: tpl.frequency === 0 ? "zero" : "fixed",
      frequency: tpl.frequency,
      day_count: tpl.day_count,
      business_day_convention: tpl.business_day_convention,
      calendar: tpl.calendar,
      settlement_days: tpl.settlement_days,
      record_date_days: tpl.record_date_days,
      end_of_month: tpl.end_of_month,
    },
  };
}

function parseSimpleYaml(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.split("#")[0].trim();
    if (!line || !line.includes(":")) continue;
    const idx = line.indexOf(":");
    const key = line.slice(0, idx).trim();
    const val = line.slice(idx + 1).trim().replace(/^["']|["']$/g, "");
    if (key && val) out[key] = val;
  }
  return out;
}

export function parseUploadedBondFile(
  filename: string,
  text: string,
  current: SharedBondState
): SharedBondState {
  const lower = filename.toLowerCase();
  let raw: Record<string, unknown> = {};

  if (lower.endsWith(".json")) {
    const parsed = JSON.parse(text) as Record<string, unknown>;
    raw = (parsed.term_sheet as Record<string, unknown>) ?? parsed;
  } else if (lower.endsWith(".csv")) {
    const lines = text.trim().split(/\r?\n/);
    if (lines.length < 2) throw new Error("CSV must have a header row and at least one data row.");
    const headers = lines[0].split(",").map((h) => h.trim());
    const values = lines[1].split(",").map((v) => v.trim());
    headers.forEach((h, i) => {
      if (values[i] !== undefined && values[i] !== "") raw[h] = values[i];
    });
  } else {
    raw = parseSimpleYaml(text);
  }

  const ts: TermSheetDraft = { ...current.termSheet };
  if (raw.isin) ts.isin = String(raw.isin);
  if (raw.issuer) ts.issuer = String(raw.issuer);
  if (raw.currency) ts.currency = String(raw.currency);
  if (raw.instrument_type) ts.instrument_type = String(raw.instrument_type) as TermSheetDraft["instrument_type"];
  if (raw.issue_date) ts.issue_date = String(raw.issue_date);
  if (raw.maturity_date) ts.maturity_date = String(raw.maturity_date);
  if (raw.face_value !== undefined) ts.face_value = String(raw.face_value);
  if (raw.coupon_rate !== undefined) ts.coupon_rate = String(raw.coupon_rate);
  if (raw.frequency !== undefined) ts.frequency = Number(raw.frequency);
  if (raw.day_count) ts.day_count = String(raw.day_count);
  if (raw.business_day_convention) ts.business_day_convention = String(raw.business_day_convention);
  if (raw.calendar) ts.calendar = String(raw.calendar);
  if (raw.end_of_month !== undefined) {
    ts.end_of_month = raw.end_of_month === true || String(raw.end_of_month).toLowerCase() === "true";
  }
  if (raw.template !== undefined) {
    ts.template = raw.template ? String(raw.template) : undefined;
  } else if (raw.name && !raw.issue_date) {
    // Convention YAML file (e.g. india_gsec.yaml)
    ts.template = String(raw.name);
  }

  return {
    ...current,
    termSheet: ts,
    settlementDate: raw.settlement_date ? String(raw.settlement_date) : current.settlementDate,
    yieldRate: raw.yield_rate !== undefined ? String(raw.yield_rate) : current.yieldRate,
    marketPrice: raw.clean_price !== undefined ? String(raw.clean_price) : current.marketPrice,
  };
}

const VALID_PAGES: PageId[] = ["home", "pricer", "schedule", "curves", "elasticity", "batch"];

function toBase64Url(str: string): string {
  const bytes = new TextEncoder().encode(str);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(b64: string): string {
  const pad = b64.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((b64.length + 3) % 4);
  const bin = atob(pad);
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

export function parseHashRoute(): { page: PageId; bondState: SharedBondState | null } {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const [pagePart, queryPart] = raw.split("?");
  const page = (VALID_PAGES.includes(pagePart as PageId) ? pagePart : "home") as PageId;
  if (!queryPart) return { page, bondState: null };

  const params = new URLSearchParams(queryPart);
  const encoded = params.get("bond");
  if (!encoded) return { page, bondState: null };

  try {
    const parsed = JSON.parse(fromBase64Url(encoded)) as Partial<SharedBondState>;
    if (parsed.termSheet && parsed.settlementDate) {
      return {
        page,
        bondState: {
          ...DEFAULT_BOND_STATE,
          ...parsed,
          termSheet: { ...DEFAULT_BOND_STATE.termSheet, ...parsed.termSheet },
        },
      };
    }
  } catch {
    // Ignore malformed permalink and fall back cleanly
  }
  return { page, bondState: null };
}

export function buildPermalink(page: PageId, state: SharedBondState): string {
  const encoded = toBase64Url(JSON.stringify(state));
  const base = window.location.href.split("#")[0];
  return `${base}#/${page}?bond=${encoded}`;
}
