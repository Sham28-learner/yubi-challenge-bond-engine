import { PageId, SharedBondState } from "./types";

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
