# 02 — Architecture and Technical Spec

> Last updated: 2026-12-05 (S-001). Status: DESIGN ONLY — nothing below is implemented yet.
> Everything here is a proposal derived from decisions D-003..D-009 in file 01. Items marked (TBD) are undecided; items marked (UNVERIFIED) must be checked before being relied on.

---

## 1. Design principles

1. Deterministic: same canonical input gives byte-identical output (canonical JSON, stable ordering, `Decimal` as strings, seeded randomness only).
2. Exact reference path (`Decimal`, `Fraction`) plus fast NumPy path; reconciled in tests (D-004).
3. Data-driven conventions (YAML templates), no convention logic hardcoded per bond (D-005).
4. Never silently wrong: typed errors and visible warnings.
5. API-first: engine and API before frontend (D-008).
6. Everything explainable: each output can carry its formula and substituted values (Part 2, P9.1).
7. Free-only stack.

---

## 2. Target repository layout (D-006)

```
<PROJECT_FOLDER>/                  (D:\Projects\<PROJECT_FOLDER>)
├── README.md                      # architecture flow + one-command run
├── SUBMISSION.md                  # <= 800 words, PDF template
├── Dockerfile                     # pinned base image + lockfile install
├── Makefile                       # make test | make run | make bench
├── pyproject.toml, <lockfile>     # pinned dependencies (tool TBD, proposed: uv)
├── AGENTS.md                      # tiny pointer for Antigravity (see 00_MASTER Appendix C)
├── docs/                          # these six files
├── src/
│   ├── bondengine/
│   │   ├── terms/                 # term-sheet schema, validation, error codes
│   │   ├── daycount/              # 7 conventions, exact Fractions
│   │   ├── calendars/             # holiday loader + business-day adjusters
│   │   ├── schedule/              # cash-flow schedule generator
│   │   ├── pricing/               # PV, dirty/clean/accrued, yield solver, YTC/YTP/YTW
│   │   ├── risk/                  # duration, convexity, DV01, scenarios
│   │   ├── curves/                # zero curve, interpolation, z-spread
│   │   ├── marketdata/            # snapshot loader, quality checks, hashing
│   │   ├── elasticity/            # demand curve, epsilon, clearing yield
│   │   ├── batch/                 # NumPy fast path, reconciliation
│   │   ├── api/                   # FastAPI app
│   │   ├── explain/               # Part 2: formula traces
│   │   ├── extract/               # Part 2: LLM term-sheet extractor
│   │   └── data/                  # conventions/*.yaml, calendars, sample curves, sample bid books
│   └── web/                       # frontend (framework TBD in P7.2)
└── tests/
    ├── unit/ property/ parity/ perf/
    └── data/
```

---

## 3. Core domain model (proposal)

### 3.1 Term sheet (module `terms`)
Fields (names TBD at implementation; all validated, typed):
- identity: `isin` (optional), `issuer` (optional), `currency` (default INR), `instrument_type` (fixed, zero, floating, step, amortizing)
- dates: `issue_date`, `maturity_date`, `first_coupon_date` (optional, for stubs), `settlement_days`, `record_date_days`
- money: `face_value`, `redemption_value`/schedule (bullet or amortizing schedule)
- coupon: `coupon_rate` or step schedule; for floating: benchmark name, spread, reset rule (TBD)
- conventions: `frequency`, `day_count`, `business_day_convention`, `calendar`, `end_of_month`
- options: call and put schedules (date, price)
- template: optional reference to a convention template (YAML) with explicit overrides

All validation failures raise typed errors with stable codes (e.g. `E_DATE_ORDER`, `E_UNKNOWN_CONVENTION`, `E_NO_CONVERGENCE`) — final list defined in P2.2. Missing calendar years raise a warning code (e.g. `W_CALENDAR_YEAR_MISSING`), never a silent default.

### 3.2 Convention templates (data, not code)
YAML files under `src/bondengine/data/conventions/`. Illustrative shape only (values are placeholders, not facts):
```
name: example_template
frequency: 2            # coupons per year
day_count: "30/360 US"
business_day_convention: "Following"
calendar: "<calendar-id>"
settlement_days: 1
source: "<primary source URL or document>"
verified: false         # stays false until checked (see facts register F-010..F-012)
```
Indian templates (G-Sec, T-bill, corporate/retail) are created in P2.3 with `verified: false` until their sources are checked.

---

## 4. Math spec (proposal — each formula must be proven by tests before being marked verified)

Notation: f = coupons per year; y = annual yield, compounded f times per year; n = remaining coupons after settlement; w = fraction of the current coupon period remaining from settlement to the next coupon date (per the bond's day-count/period rules); CF_k = k-th remaining cash flow (coupon, plus redemption on the last).

1. Dirty (full) price, regular periods, street convention:
   `P_dirty = Σ_{k=1..n} CF_k / (1 + y/f)^(w + k − 1)`
   Special handling for the last coupon period and for irregular/stub periods is needed (Excel-style exceptions UNVERIFIED, F-015).
2. Accrued interest: coupon amount × fraction of the period elapsed (regular period: `1 − w`); for irregular periods use the bond's day-count fraction. `P_clean = P_dirty − AccruedInterest`.
3. Yield from price: solve `P_dirty(y) = target` — Newton with analytic derivative, fallback to bracketed Brent for guaranteed convergence. Tolerance and iteration caps (TBD; proposal: 1e-12 on yield for the reference path).
4. Macaulay duration: `D_mac = (1/P) Σ t_k · PV_k`, with t_k = (w + k − 1)/f years. Modified duration: `D_mod = D_mac / (1 + y/f)`. DV01 = `D_mod × P × 0.0001`.
5. Convexity: `(1/P) Σ PV_k · τ_k(τ_k+1) / (f² (1 + y/f)²)` with τ_k = w + k − 1 periods. (Derived by differentiating the price formula twice; confirm with finite-difference tests.)
6. Yield to call / put / worst: same solver with the option date and option price as the terminal cash flow; worst = minimum over maturity and every option date.
7. Curve pricing: discount each cash flow with a zero curve (bootstrapped or Nelson–Siegel(-Svensson); TBD in P4.3); z-spread = constant spread added to zero rates that matches the market price.
8. Elasticity (D-002): demand D(y), non-decreasing in yield (higher yield means more demand), P(y) from the engine. `ε = (D′(y)/D(y)) / (P′(y)/P(y))`, where `P′/P = −D_mod`, so `ε = (D′/D) / (−D_mod)` (negative by the law of demand). Issuer proceeds `R(y) = P(y)·D(y)`; stationary point of R gives `ε = −1`, valid only when the issue size is not binding. Clearing yield = lowest yield at which demand covers the issue size. Dirty vs clean price choice: Q-06.

---

## 5. Precision, rounding and determinism

- Reference path: `Decimal` with an explicit context (precision TBD, proposal ≥ 28 digits); day-count fractions as `Fraction` converted at the end.
- One rounding-policy object defines rounding mode and decimal places per quantity (price, accrued, yield, cash flows). Defaults TBD in P3.6; evaluator expectations unknown (Q-08).
- Canonicalization: stable key order, Decimals serialized as strings, dates ISO-8601. Every result carries an input hash and output hash (SHA-256) — full replay feature in P9.2, hashing of market-data snapshots from P4.6.
- Randomness (simulations, fuzzers, synthetic data) only through explicit seeds recorded in the output.

---

## 6. Throughput design (module `batch`)

- Batch API prices many bonds: schedules are built once per bond (reference engine), cash flows and time grids are packed into padded NumPy arrays, price/yield/risk are computed vectorized (vectorized Newton for yields).
- Reconciliation: a sampled or full comparison against the reference path with a stated tolerance; any breach fails the test suite.
- Benchmark protocol (P6.2): record environment (CPU model, cores, RAM, OS, Python and library versions, Docker settings), warm-up runs, number of runs, input generator seed; report bonds/second and p50/p95/p99 latency. Targets are not promised in advance; numbers are measured and recorded in 05 and SUBMISSION.md.
- 10x-scale analysis (for SUBMISSION section 7) is written after real profiling: expected bottlenecks are schedule generation in pure Python and the per-bond Decimal path; candidate remediations are caching schedules per template, multiprocessing, and a compiled fast path (e.g. Numba — UNVERIFIED suitability).

---

## 7. API (proposed endpoints; FastAPI)

| Method and path | Purpose |
|---|---|
| `POST /schedule` | Term sheet in, adjusted cash-flow schedule out (with day-count fractions, holiday flags) |
| `POST /price` | Yield to price (clean, dirty, accrued) |
| `POST /yield` | Price to yield (YTM, YTC, YTP, YTW) |
| `POST /risk` | Duration, convexity, DV01, scenario shocks |
| `POST /curve` | Build/inspect a zero curve from a market-data snapshot |
| `POST /marketdata/validate` | Quality checks on an uploaded snapshot (as-of date, stale, outliers) |
| `POST /elasticity` | Layer 1 and layer 2 elasticity, clearing yield |
| `POST /batch` | Many bonds (JSON or CSV), with reconciliation and timing |
| `GET /health` | Liveness |
| `GET /version` | Engine version, rule/convention hashes |

All responses carry: input hash, output hash, engine version, convention template used (and its `verified` flag), warnings.

---

## 8. Market data layer

- Inputs: yield-curve points, benchmark yields, spreads, holiday calendars, bid books — as CSV/JSON with an `as_of` date.
- Checks: stale snapshot, missing tenors (interpolation policy applied and reported), outliers, negative forwards.
- Interpolation: linear and log-linear initially; smoother methods TBD (P4.3/P4.5).
- Snapshots are content-hashed so the same snapshot always yields the same result.
- Sample data committed under `src/bondengine/data/` and `tests/data/`, each file with a source note and `as_of` date; Indian data sources and licences UNVERIFIED (F-021).

---

## 9. Test strategy (R-11, R-12)

| Layer | Content |
|---|---|
| Unit | Day counts (hand-checked, leap years, Feb 28/29, month ends), business-day adjusters, calendar loading, schedule generation, rounding policy |
| Property (Hypothesis) | price/yield round trip; price decreases as yield rises; par bond at coupon yield prices at 100 on coupon dates; cash flows sum to expected totals; accrued never exceeds one coupon; no cash flow on a holiday; convexity > 0 for plain bonds; duration matches finite-difference; determinism (repeat runs identical); demand non-increasing in price; |ε| = 1 at revenue stationary point |
| Edge cases | Settlement on coupon date / ex-date / maturity; stubs; EOM; zero coupon; negative yield; extreme yields and tenors; amortizing; callable/puttable dates; missing calendar year |
| Parity | QuantLib (test-only), LibreOffice functions, hand-computed textbook cases; every difference investigated and documented |
| Performance | Benchmark harness and fast-vs-reference reconciliation |
| Generalization | Randomly generated valid term sheets; held-out conventions never used while developing; no lookup tables |

CI: GitHub Actions runs the tests on every push (P0.6). Clean-container build verified before submission (P8.2).

---

## 10. Hosting (D-011, UNVERIFIED terms)

Single Docker image for evaluator and hosting; free container host for the API plus website (candidates: Hugging Face Spaces, Render); a static pre-computed fallback page on a free static host (candidate: Cloudflare Pages). LLM calls (Part 2 only) via Groq with Gemini failover, behind a cache and an offline fixture mode; `make run` must work with no API keys.

---

## 11. Part 2 module sketches (after M8)

- `explain`: step-by-step formula traces with substituted values.
- Hash-verified runs: input/output hashes plus replay permalink.
- Convention fuzzer and float-vs-Decimal drift report.
- `extract`: LLM term-sheet extraction to JSON for human confirmation (LLM never prices, D-007).
- Book-building simulator on top of the elasticity layer.
- Scenario heatmaps and portfolio DV01.
- Verification Center page (test, parity and drift results in the UI).
