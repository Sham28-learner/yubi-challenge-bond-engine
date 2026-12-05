# SUBMISSION — Problem 1: High-Precision Bond Pricing Engine

- **Problem:** Problem 1 — High-Precision Bond Pricing Engine
- **Candidate:** Shambhavi Nayak
- **Institution & Roll ID:** [FILL: Institution & Roll Number]
- **GitHub Repository:** [FILL: Public GitHub Repository URL]
- **Target Commit Hash:** [FILL: Frozen 7–40 char Git Commit SHA]

## 1. Problem Definition
Construct a deterministic, high-throughput bond pricing engine handling market data snapshots, complex term-sheet conventions, day-count fractions, cash-flow schedules, and price elasticity of demand, backed by automated invariant tests and a sub-3-minute one-command run.

## 2. Solution Approach
We separate **correctness** from **throughput** via a dual-path design (`D-004`). A 34-digit `Decimal` + exact `Fraction` reference engine serves as ground truth; a padded NumPy `float64` batch path provides vectorized throughput and is reconciled against the reference path in tests.
- **User workflow:** Select a YAML convention template (or custom rules), generate adjusted schedules, price or solve yields (`YTM/YTC/YTP/YTW`), inspect duration/convexity shocks, bootstrap a zero curve and Z-spread, analyze layered demand elasticity, or run CSV batch portfolios.
- **Trade-off:** Externalizing conventions into YAML (`verified: false` until primary-source verified) prevents hardcoded bond logic and supports live constraint changes.

## 3. User Interface Design
An API-first React 18 + Vite + TypeScript SPA served by FastAPI covers six MVP views: **Home** (quick pricer, trust strip), **Bond Pricer** (Yield↔Price, YTC/YTP/YTW, Price–Yield SVG chart, Risk panel), **Schedule Inspector** (exact fractions, record/ex dates, holidays), **Curves & Market Data** (quality checks, zero curve, Z-spread), **Elasticity Lab** (Layer 1 vs Layer 2, clearing yield, `|ε|=1` peak), and **Batch & Performance**. State travels across pages via hash permalinks, with convention badges, typed error codes, and SHA-256 hashes on every view.

## 4. System Architecture and Technical Approach
- **Day Counts & Calendars:** Seven conventions (`30/360 US`, `30E/360`, `30E/360 ISDA`, `ACT/360`, `ACT/365F`, `ACT/ACT ISDA`, `ACT/ACT ICMA`) return exact `Fraction`s. Calendars load from YAML (`india_nse.yaml` verified 2024–2026) and emit `W_CALENDAR_YEAR_MISSING` outside covered years.
- **Schedules & Pricing:** Anchor-relative calendar stepping handles EOM, short/long ICMA quasi-coupon stubs, amortizing balances, step coupons, and call/put events. Dirty price uses street compounding `Σ CF_k / (1 + y/f)^(w + k − 1)` with Horner evaluation on regular coupon dates; yields solve via guarded Newton-Raphson with pure-`Decimal` Brent fallback (`tol = 1e-12`).
- **Risk, Curves & Snapshots:** Analytic `dP/dy` and `d²P/dy²` yield Macaulay/modified duration, convexity, and DV01. Sequential pure-`Decimal` par bootstrapping supports log-linear DF and linear zero interpolation plus Z-spread. Market snapshots compute canonical SHA-256 hashes over normalized decimals.
- **Elasticity:** Layered interpretation (`D-002`): Layer 1 computes exact `dP/dy` (`P_dirty` default); Layer 2 evaluates `D(y)` from an empirical CSV bid book or seeded logistic simulation, yielding `ε = (D'(y)/D) / (P'(y)/P)` and clearing yield.
- **Throughput:** Reference schedules pack into `(N, M)` `float64` NumPy arrays with masked Newton + bisection.

## 5. Invariants, Concurrency and Edge Conditions
Tests prove: (1) par bonds price at `100` (`< 1e-25` error); (2) `yield(price(y)) == y` within `1e-11` across random bonds including negative/extreme yields; (3) exact `Fraction` additivity and idempotent business-day adjusters; (4) analytic duration/convexity match finite differences and `QuantLib==1.44` (`216+` parity cases); (5) `|ε| = 1` at unconstrained revenue peak, `ε < 0`, monotonic demand; (6) canonical snapshots yield byte-identical hashes; (7) invalid inputs raise typed errors (`E_DATE_ORDER`, `E_INVALID_INPUT` on binary `float`). All calculations are stateless and concurrency-safe.

## 6. Empirical Benchmarks and Performance Metrics
Measured on Windows 11 (`AMD64`, 12 CPUs, Python `3.12.16`, NumPy `2.5.5`, `seed=20261205`, 5,000 bonds, 2 warmup + 20 runs):
- **Schedule packing (Python + Decimal):** `4,757.8 ms` (`1,050.9 bonds/s`)
- **Vectorized Price + Risk kernel:** `p50 = 21.01 ms`, `p95 = 29.16 ms` (**`229,252 bonds/s`**)
- **Vectorized Yield Solver kernel:** `p50 = 213.97 ms`, `p95 = 244.13 ms` (**`23,176 bonds/s`**)
- **End-to-end throughput:** **`1,046.1 bonds/s`**
- **Fast-vs-Reference reconciliation:** **2,000 random bonds** agree within `< 1e-9`; 200-bond sample `max_dirty_diff = 5.12e-13`, `max_yield_diff = 9.51e-12`.

## 7. Trade-Off Analysis and Scalability Limits
Python `Decimal` schedule construction (`99%+` of end-to-end latency) trades peak ingestion speed for auditable precision. At **10x scale** (`50,000` bonds), pure-Python schedule packing becomes the bottleneck (~48 s single-threaded), while the NumPy kernel takes ~0.2 s. Remediation: cache recurring template schedules, pack schedules in `ProcessPoolExecutor` workers, or vectorize regular-date generation in C/Numba.

## 8. AI Assistance Audit Log
- **Tools:** Claude (S-001 planning/docs), Google Antigravity IDE (`Gemini 4 Hydrogen`, S-002–S-010 implementation/tests).
- **Genuine AI defects caught & fixed:**
  1. *(Precision bug `A-003`)* AI used Python unary `-x` on a 34-digit `Decimal` outside `localcontext(prec=34)`, silently truncating to the caller's 28-digit default context and failing an equality assertion; fixed with `.copy_negate()`.
  2. *(Design assumption `A-001`)* Early planning proposed extra top-level folders violating the 5-entry repo schema; refactored into `src/bondengine/data/`, `src/web/`, and `docs/`.
