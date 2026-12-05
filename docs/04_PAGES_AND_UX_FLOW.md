# 04 — Pages and UX Flow

> Last updated: 2026-12-05 (S-009). Status: MVP IMPLEMENTED in `src/web/` (React 18 + Vite + TypeScript, `P7.2`–`P7.5`). Part 2 pages (`P9.x`) remain planned.
> The owner will describe how each section should look later (Q-09). Framework choice is made in task P7.2. Until then this file defines pages, sections, data needs and flow only — NOT visual design.
> MVP scope = everything the PDF problem statement names (D-012).

---

## 1. Page inventory

| # | Page | Scope | Built in |
|---|---|---|---|
| 1 | Home | MVP | P7.3a |
| 2 | Bond Pricer (includes a Risk panel) | MVP | P7.3b |
| 3 | Schedule Inspector | MVP | P7.3c |
| 4 | Curves and Market Data | MVP | P7.3d |
| 5 | Elasticity Lab | MVP | P7.3e |
| 6 | Batch and Performance | MVP | P7.3f |
| 7 | Verification Center | Part 2 | P9.7 |
| 8 | Methodology | Part 2 | P9.8 |
| 9 | Term-Sheet Extractor | Part 2 | P9.4 |
| 10 | Risk and Scenarios (full page, heatmaps, portfolio DV01) | Part 2 | P9.6 |

---

## 2. Sections per page

### 2.1 Home (MVP)
- What the engine does (one short paragraph, plain language)
- Quick-price widget (minimal inputs, links into the full Pricer)
- Trust strip: tests passing count, parity status, determinism/hash indicator (values filled from real results once they exist — never placeholder claims)
- Navigation to all pages

### 2.2 Bond Pricer (MVP) — the main workbench
- Template picker (G-Sec, T-bill, corporate/retail, custom) — template conventions shown, with their `verified` flag visible
- Term-sheet inputs (dates, coupon, frequency, day count, business-day rule, calendar, options, redemption)
- Mode toggle: yield to price, or price to yield
- Results: clean price, dirty price, accrued interest, YTM (and YTC/YTP/YTW when options exist)
- Conventions used (read-only summary)
- Cash-flow table (compact; full detail on the Schedule Inspector)
- Price–yield chart
- Risk panel: duration (Macaulay and modified), convexity, DV01, simple rate-shock result
- Warnings and errors area (typed codes shown with plain-language text)
- Input/output hash chip and "copy permalink"

### 2.3 Schedule Inspector (MVP)
- Unadjusted versus adjusted dates, with the business-day rule applied
- Day-count fraction per period, with the convention name
- Flags: holiday adjustment, stub period, end-of-month rule, record date, ex-date, call/put dates
- Calendar view or list of holidays used (and warning if a year is missing)

### 2.4 Curves and Market Data (MVP)
- Snapshot select/upload (CSV/JSON) with `as_of` date
- Quality-check results: stale, missing tenors (interpolation applied), outliers, negative forwards
- Zero curve chart and the interpolation method used
- Spread view (z-spread, spread over benchmark)
- Snapshot hash

### 2.5 Elasticity Lab (MVP)
- Bond selection (uses the current bond from the Pricer)
- Demand source: upload bid book (CSV) or parametric model (clearly labeled "simulation")
- Charts: demand curve, price curve, elasticity versus yield
- Clearing yield and issue-size input
- Revenue-peak marker, with a note when issue size is the binding constraint
- Layer 1 (exact price-yield sensitivity) shown next to layer 2 (demand elasticity)

### 2.6 Batch and Performance (MVP)
- CSV upload (many bonds) and download of results
- Throughput and latency (bonds per second; p50/p95/p99)
- Fast-path versus reference-path reconciliation result
- Recorded environment parameters for the benchmark

### 2.7 Verification Center (Part 2)
- Test summary, parity results (QuantLib, LibreOffice), property-test results
- Float-versus-Decimal drift report
- Run-hash replay

### 2.8 Methodology (Part 2)
- Formulas and conventions with sources; assumptions and limitations
- Verified vs unverified items (mirrors the facts register)
- AI audit log summary

### 2.9 Term-Sheet Extractor (Part 2)
- Paste text or upload PDF, view extracted JSON, edit and confirm, then price in the Pricer (the LLM never prices)

### 2.10 Risk and Scenarios (Part 2)
- Rate-shock sliders, key-rate shocks, heatmap, portfolio DV01

---

## 3. Flow

```
Home
 └─> Bond Pricer  (pick template → fill inputs → price/yield → risk panel)
       ├─> Schedule Inspector   (same bond)
       ├─> Curves and Market Data (price against a curve / z-spread)
       ├─> Elasticity Lab       (same bond + bid book or model)
       └─> Batch and Performance (many bonds)
Part 2: Verification Center · Methodology · Term-Sheet Extractor → Pricer · Risk and Scenarios
```

The "current bond" (term sheet plus chosen conventions) travels between pages through a permalink/shared state (P7.5), so nobody re-enters data.

---

## 4. Data and API needs per page

| Page | Endpoints (see 02 section 7) |
|---|---|
| Home | `/health`, `/version`, `/price` |
| Bond Pricer | `/price`, `/yield`, `/risk`, `/schedule` |
| Schedule Inspector | `/schedule` |
| Curves and Market Data | `/marketdata/validate`, `/curve` |
| Elasticity Lab | `/elasticity` |
| Batch and Performance | `/batch` |

---

## 5. Cross-page UI components (behavior only)

- Convention chip showing the template used and whether it is verified
- Error/warning panel using typed error codes (02 section 3.1)
- Hash chip (input/output hash) with copy-permalink action
- Consistent number formatting that never silently rounds beyond the rounding policy

---

## 6. Open design items (owner to decide)

- Visual design of each section (owner will describe later)
- Frontend technology (decided in P7.2)
- Mobile vs desktop priority (not yet discussed)
- Whether a "guided mode" for non-technical viewers is wanted (not yet discussed)
