export type PageId = "home" | "pricer" | "schedule" | "curves" | "elasticity" | "batch";

export interface WarningItem {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

export interface OptionPointDraft {
  option_date: string;
  price: string;
}

export interface TermSheetDraft {
  isin?: string;
  issuer?: string;
  currency: string;
  instrument_type: "fixed" | "zero" | "floating" | "step" | "amortizing";
  issue_date: string;
  maturity_date: string;
  first_coupon_date?: string;
  last_coupon_date?: string;
  settlement_days?: number;
  record_date_days?: number;
  face_value: string;
  redemption_value?: string;
  coupon_rate: string;
  benchmark_name?: string;
  spread?: string;
  frequency: number;
  day_count: string;
  business_day_convention: string;
  calendar: string;
  end_of_month: boolean;
  call_schedule: OptionPointDraft[];
  put_schedule: OptionPointDraft[];
  template?: string;
}

export interface SharedBondState {
  termSheet: TermSheetDraft;
  settlementDate: string;
  yieldRate: string;
  marketPrice: string;
  pricePlaces: number;
}

export interface TemplateMeta {
  name: string;
  frequency: number;
  day_count: string;
  business_day_convention: string;
  calendar: string;
  settlement_days: number;
  record_date_days: number;
  end_of_month: boolean;
  source: string;
  verified: boolean;
}

export interface VersionInfo {
  engine_version: string;
  conventions_hash: string;
  calendars_hash: string;
  templates: TemplateMeta[];
  calendars: string[];
}

export interface EnvelopeMeta {
  input_hash: string;
  output_hash: string;
  engine_version: string;
  template_name: string | null;
  template_verified: boolean | null;
  warnings: WarningItem[];
}
