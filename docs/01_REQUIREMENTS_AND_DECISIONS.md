# 01 — Requirements, Constraints, Decisions, Facts Register, Open Questions

> Last updated: 2026-12-05 (S-010). Append new decisions; never delete old ones (mark them SUPERSEDED instead).

---

## 1. Source of truth: the challenge PDF

File name given by owner: `VIT_X_Yubi_Assignment (1).pdf` ("Yubi Engineering Campus Challenge: Guidelines & Protocol"). The summary in this section 1 is VERIFIED against the PDF text provided in session S-001 (F-001). Sections 2 onward are planning material (requirement IDs, owner constraints, decisions), not PDF quotes.

Key points:
- Selection philosophy: "Architectural & Systems Mastery". Pick one of five problems, build with any stack (AI engineering assistants permitted), and defend the architecture live with Yubi's platform engineering team.
- Chosen: **Problem 1 — High-Precision Bond Pricing Engine**: "Construct a deterministic, high-throughput bond pricing engine that handles market data, complex term-sheet conventions, day-count fractions, cash-flow schedules, price elasticity of demand."
- Hard cut-off: Sunday, 5:00 PM IST. Submissions or git commits registered after it are disqualified without review. (The PDF does not say which Sunday.)
- Submission: public (or reviewer-accessible) GitHub repository link to the assigned campus coordinator, with: (1) candidate full name and college roll number, (2) selected problem identifier and title, (3) public repo URL or access for designated reviewer handles, (4) frozen target git commit SHA (at or before the cut-off).
- Repository structure must conform to:
  `README.md` (architectural execution flow and run commands), `SUBMISSION.md` (problem definition, approach, technical write-up per template), `Dockerfile` (production container definition or pinned lockfile such as Cargo.lock / pyproject.toml), `src/` (modular, enterprise-grade codebase), `tests/` (unit, edge-case and invariant tests). The PDF shows the root as `yubi-challenge-/`.
- Non-negotiable technical mandates:
  1. One-command execution in README.md (e.g. `make run` or `docker run`) that builds and runs end-to-end on sample evaluation data within 3 minutes.
  2. Strict dependency pinning — unpinned dependencies or environment setups that fail during automated container initialization = instant failure.
  3. Empirical proof via invariant verification — automated tests demonstrating core invariants.
  4. Dynamic and adversarial generalization — hardcoded logic, lookup tables or over-fitted solutions are disqualified; solutions run against out-of-sample data, stress workloads and (for market-making) live opposing agents.
  5. Codebase freeze after the cut-off — evaluators check out the exact SHA submitted.
- SUBMISSION.md: strict limit 800 words. Header (problem number and title, candidate name, institution and roll identifier, GitHub link, target commit hash 7–40 chars) then 8 sections: (1) Problem Definition, (2) Solution Approach with use-case (step-by-step from the user's point of view; decision trade-offs and rationale), (3) User Interface Design where applicable, (4) System Architecture and Technical Approach (mathematical/domain formulation; data structures, algorithms, runtime primitives and why they fit), (5) Invariants, Concurrency and Edge Conditions (guaranteed invariants; edge cases and adversarial scenarios in tests), (6) Empirical Benchmarks and Performance Metrics (quantitative results; all environment parameters and baseline data assumptions), (7) Trade-Off Analysis and Scalability Limits (explicit trade-offs; exact bottlenecks at 10x throughput/data scale and remediation architecture), (8) AI Assistance Audit Log, mandatory (all LLM engines/tools used; at least one instance where AI generated flawed logic, wrong assumptions or subtle bugs, with technical diagnosis and fix).
- Evaluation: Correctness and System Invariants 35%; Software Engineering Rigor and Maintainability 25% (modularized, reproducible, documented, automated tests); Performance Optimization and Quantitative Depth 20% (statistically validated, resilient under dynamic workloads); Technical Defense and Architectural Mastery 20% (articulate details, defend trade-offs, adapt the system live to modified constraints).
- Oddities noticed in the PDF: its examples mention Problem 4, Problem 7 and Problem 10 although only five problems exist; and the repo root name `yubi-challenge-` looks incomplete. Treat the examples as generic and ask the coordinator if it matters (Q-04, Q-07).

---

## 2. Requirement checklist (R-IDs)

Status values: Not started / In progress / Done (evidence in 05) / Blocked.

| ID | Requirement (from PDF) | Planned in | Status |
|---|---|---|---|
| R-01 | Deterministic engine (same input gives identical output) | P2–P4, P9.2 | Done for core engine + content-hashed snapshots (P4.6, PR-007); replay permalinks in P9.2 |
| R-02 | High throughput | P6 | Done (P6.1, P6.2, P6.5; PR-009: 229k bonds/s price+risk kernel, 23k bonds/s yield kernel, 1,046 bonds/s end-to-end) |
| R-03 | Handles market data | P4 | Done (P4.3–P4.6; PR-007) |
| R-04 | Complex term-sheet conventions | P2 | Done (P2.1–P2.3, P2.6–P2.7; PR-005) |
| R-05 | Day-count fractions | P1 | Done (P1.1, P1.5; PR-004) |
| R-06 | Cash-flow schedules | P2 | Done (P2.4–P2.8; PR-005) |
| R-07 | Price elasticity of demand | P5 | Done (P5.1–P5.6; PR-008) |
| R-08 | Required repo structure | P0, P8 | Done (`README.md`, `SUBMISSION.md`, `Dockerfile`, `src/`, `tests/` present; Q-04 open on extra files) |
| R-09 | One-command run in under 3 minutes on sample data | P8.1 | Done for sample runner (`python -m bondengine.runner` ~5.6s; `Makefile` `run` wired; local `make`/Docker test pending install) |
| R-10 | Strict dependency pinning, clean container build | P0, P8.2 | Done (`uv.lock` & `package-lock.json` pinned; `docker build` + container tests & runner verified in S-012, PR-013) |
| R-11 | Automated invariant test suites | all phases | Done for Part 1 (358 tests passing across unit, API, Hypothesis property, QuantLib & batch reconciliation parity; PR-011) |
| R-12 | No hardcoding / generalizes to unseen data and stress | all phases, P6 | Done for core engine (YAML conventions + 2,000 random bonds reconciled in PR-009) |
| R-13 | Codebase freeze after cut-off | P8.6 | Pending final submission cut-off |
| R-14 | SUBMISSION.md within 800 words, header plus 8 sections | P8.3 | Done (`769` words; 3 owner placeholders to fill before freeze) |
| R-15 | Submission info (name and roll, problem id, repo URL, frozen SHA) | P8.6 | In progress (checklist in `docs/INTERVIEW_KIT.md`; roll/URL/SHA filled at freeze) |
| R-16 | AI Assistance Audit Log with at least one real AI flaw | continuous (05) | Done (`A-001`–`A-003` logged in `05_HISTORY_LOG.md` and `SUBMISSION.md` §8) |
| R-17 | Live defense, adapting to modified constraints | P8.7 | Done (`docs/INTERVIEW_KIT.md` prepared) |
| R-18 | Benchmarks with stated environment parameters and baseline assumptions | P6, P8.3 | Done (measured in S-008 / PR-009; recorded in `SUBMISSION.md` §6) |
| R-19 | Trade-off analysis and 10x scale bottlenecks | P8.3 | Done (`SUBMISSION.md` §7 & `docs/INTERVIEW_KIT.md`) |

---

## 3. Owner constraints (stated by the owner)

- Website first; software/application only as fallback.
- Free resources, services and datasets only. Hostable online for free. Free hosting for any API calls (hosting must not be a hiccup).
- India-specific data and conventions welcome.
- Fully vibe-coded; owner is an absolute beginner at writing code; has built several full-stack and AI projects (Groq and Gemini for inference only).
- Owner must be able to justify and explain everything in the interview and cross-questioning.
- Wants unique ideas and features, not blind following. Two-part approach: first tick all compulsory requirements, then improve.
- No fixed deadline in the plan; phase-wise implementation instead.
- LLM term-sheet extractor wanted, but only after Part 1 is done.
- Frontend look and framework decided later; owner will describe how each section should look.
- Tool: Antigravity. Location: D drive, Projects folder.
- MVP website scope = everything the PDF problem statement names (see D-012).

---

## 4. Decision log (D-IDs)

### D-001 — Chose Problem 1 (Bond Pricing Engine) — ACTIVE
- Why: most deterministic and testable (35% weight is correctness/invariants); finance concepts are explainable; needs no scarce data; parity against independent oracles is possible.
- Alternatives considered: P2 (illiquid valuation: no free Indian trade-level data, synthetic training is circular), P3 (market-making: tournament interface unknown, high variance), P4 (voice-agent safety: Claude recommended it initially for uniqueness; owner chose P1 instead), P5 (portfolio management: largest scope).
- Known weakness: Problem 1 is probably the most crowded choice. Mitigation: tick Part 1 cleanly, then differentiate in Part 2.

### D-002 — Elasticity = demand curve in yield space on top of exact price-yield sensitivity — ACTIVE (owner confirmed)
- Layer 1 (exact): dP/dy from the engine, equal to minus modified duration times price.
- Layer 2 (model): demand D(y) from an empirical bid book (uploaded CSV) or one parametric model; elasticity of demand with respect to price: ε = (D′(y)/D) ÷ (P′(y)/P) = (D′(y)/D) ÷ (−ModDur). Expected sign negative (law of demand).
- Revenue peak at |ε| = 1 only when the issue size is not the binding constraint; when size is binding, ε measures headroom before the book stops filling.
- Why not only duration: it is just duration (already computed) and sidesteps "demand". Why not retail demand vs price: no free real data; would be invented numbers.
- API returns both layers, so either reading of the vague PDF term is covered. State the interpretation at the top of SUBMISSION.md.
- Risks: evaluator may mean something else (Q-02); demand is model-driven so not exactly parity-testable — test with property tests (monotonic demand, finite-difference equals analytic derivative, |ε|=1 at revenue peak); no free real bid-book data — accept uploaded CSV, label parametric data "simulation"; keep scope to two demand models; simulations must be seeded.
- Open sub-question: use dirty (full) price or clean price in ε (Q-06). Default proposal: dirty price.

### D-003 — Python 3.12 with Decimal and Fraction in the reference path — ACTIVE
- Why: fastest for vibe-coding; Decimal avoids binary float drift; exact `Fraction` day-count fractions remove a class of rounding error. Dependencies pinned with a lockfile (tool proposed: uv; confirm it works on Windows and in Docker in P0.3).

### D-004 — Dual path: exact reference + vectorized NumPy fast path — ACTIVE
- Reference path = ground truth. Fast path = throughput. Tests assert agreement within a stated tolerance; benchmark numbers are measured, not promised.

### D-005 — Data-driven convention templates — ACTIVE
- Instrument conventions (day count, frequency, business-day rule, calendar, settlement lag, etc.) live in YAML templates, not in code branches. Avoids the "hardcoded logic" disqualification and allows live changes during the defense. Indian templates stay tagged UNVERIFIED until checked against primary sources (F-010..F-012).

### D-006 — Minimal top-level repo layout — ACTIVE (supersedes the layout shown in the S-001 planning chat)
- The chat tree had `DECISIONS.md`, `AI_LOG.md`, `data/` and `web/` at top level. The PDF says the structure "must conform" to its five entries, and how strict the check is is unknown. So top level is kept to: `README.md`, `SUBMISSION.md`, `Dockerfile`, `src/`, `tests/`, plus `docs/` (owner-requested), `Makefile`, `pyproject.toml`, lockfile, `.gitignore`, and a tiny `AGENTS.md`. Frontend goes in `src/web/`, sample data in `src/bondengine/data/` and `tests/data/`. Decisions and AI log live in docs/. Re-evaluate when Q-04 is answered.
- This is logged as AI-mistake entry A-001 in 05 (planning-stage assumption caught during doc cross-check).

### D-007 — LLM term-sheet extractor only after Part 1; the LLM never prices — ACTIVE
- Extractor (P9.4): paste text or PDF, get JSON, human confirms, deterministic engine prices. Uses Groq with Gemini failover and a cached offline fixture so `make run` never needs API keys (limits UNVERIFIED, F-017).

### D-008 — Website-first, API-first — ACTIVE
- Engine and API are built before any frontend. Frontend framework and visual design are decided in P7.2 with the owner (not before).

### D-009 — Independent oracles for correctness — ACTIVE
- QuantLib Python bindings (test-only dependency, availability UNVERIFIED F-022), LibreOffice Calc functions PRICE/YIELD/ACCRINT/DURATION (behavior UNVERIFIED F-014), and hand-computed textbook cases. Differences get investigated and documented, not silently tolerated.

### D-010 — Documentation system — ACTIVE
- Six files in `docs/` (this set) so any AI session can resume exactly. Appendices A and B of 00_MASTER hold the start and end prompts. Antigravity loads a root `AGENTS.md` (F-002).

### D-011 — Free hosting plan — ACTIVE (Render Free Docker + Cloudflare Pages fallback; updated S-010)
- One Docker image for evaluator and hosting; hosted demo on Render Free Web Service (Docker, 750 workspace hours/month, 15-min idle spin-down; HF Spaces Docker compute now requires paid PRO per F-016) plus a static fallback page on Cloudflare Pages (unlimited free static bandwidth). Decided in P8.5; final deployment happens after GitHub push (Q-10).

### D-012 — MVP page scope — ACTIVE
- Owner: MVP = everything initially mentioned in the PDF problem statement. Interpreted as: market data, term-sheet conventions, day counts, cash-flow schedules, elasticity, plus deterministic high-throughput pricing. MVP pages: Home, Bond Pricer (with a Risk panel), Schedule Inspector, Curves and Market Data, Elasticity Lab, Batch and Performance. Verification Center, Methodology, Term-Sheet Extractor and a full Risk/Scenarios page are post-MVP. (Details in 04.)

### D-013 — Phase-wise plan, no deadline — ACTIVE
- Phases 0–8 = Part 1 (milestones M0–M8); Phase 9+ = Part 2.

### D-014 — `uv` + Python 3.12 + `hatchling` `src/` layout + `[dependency-groups] dev` — ACTIVE (S-002)
- Why: system Python on the owner's machine is 3.15 alpha (no prebuilt wheels for C++ extensions like QuantLib). `uv` (`0.13.13`) manages an isolated Python `3.12.16` `.venv` and generates a cross-platform `uv.lock` (`win_amd64` + `manylinux`). Using PEP 735 `[dependency-groups] dev` keeps test/oracle tools (`pytest`, `hypothesis`, `QuantLib`, `ruff`, `httpx`) cleanly separated from runtime dependencies.
- Alternative rejected: installing into global system Python 3.15 or using unpinned `requirements.txt` (fails `R-10` strict pinning).
- Note: a minimal Phase 0 `README.md` was created upfront because `hatchling` validates `readme = "README.md"` during package builds.

### D-015 — `30/360 US` follows SIA / QuantLib `Thirty360.USA` (with Feb EOM rule) — ACTIVE (S-003)
- Why: "30/360 US" in market libraries differs on whether February end-of-month is adjusted to 30 (`Thirty360.USA`) or not (`Thirty360.BondBasis` / ISDA 2006 §4.16(f)). Adopting SIA `Thirty360.USA` matches QuantLib's `"30/360 (US)"` and US Treasury/Muni Feb-end behavior, while `30E/360` and `30E/360 ISDA` follow ISDA 2006 §4.16(g)/(h).
- Alternative rejected: ISDA `BondBasis` without Feb EOM (diverges from `Thirty360.USA` on Feb 28/29 dates).

### D-016 — Pure `WarningItem` return values & shared `BondEngineError` — ACTIVE (S-003)
- Why: returning `(adjusted_date, list[WarningItem])` from `adjust_date` and `(bool, WarningItem | None)` from `is_business_day` keeps calendar checks immutable, side-effect-free, and deterministic, while allowing API responses (`02` §7) to collect and surface `W_CALENDAR_YEAR_MISSING` cleanly.
- Alternative rejected: Python `warnings.warn()` or global mutable logs (harder to serialize cleanly in JSON API responses and breaks pure determinism).

### D-017 — `ExactDecimal` rejects binary `float` at the `TermSheet` domain boundary — ACTIVE (S-004)
- Why: enforcing `Decimal | int | str` and raising `BondEngineError(E_INVALID_INPUT)` on Python `float` guarantees Golden Rule #3 ("no binary floats in the reference path") is caught immediately in tests and domain calls rather than silently propagating IEEE-754 representation error.
- Alternative rejected: silently calling `Decimal(str(x))` on `float` inside the domain model (hides accidental float usage in caller code).

### D-018 — Anchor-relative calendar stepping, quasi-coupon ICMA stubs, and Preceding record/ex dates — ACTIVE (S-004)
- Why: stepping `k * step_months` from the anchor date prevents day-of-month truncation after shorter months (e.g. `31 -> 28 -> 28`); `ACT/ACT ICMA` stubs split into quasi-coupon periods per ICMA Rule 251; `record_date` adjusts `Preceding` from `payment_date - record_date_days` and `ex_date` steps `settlement_days` business days backward from `record_date`.
- Alternative rejected: iterative single-period stepping (loses anchor day `31` after February).

### D-019 — Street period compounding (`w + k - 1`), zero-coupon default `f = 1`, and 34-digit Decimal precision — ACTIVE (S-005)
- Why: period compounding `P = Σ CF_k / (1 + y/f)^(w + k - 1)` matches `02` §4.1 and QuantLib on `ACT/ACT ICMA` & `30/360 US` while guaranteeing par bonds price at 100 on coupon dates; `REF_PRECISION = 34` (decimal128) with Horner evaluation on regular coupon dates keeps numerical error below `1e-25`. Zero-coupon bonds default `compounding_frequency = 1` unless overridden.
- Alternative rejected: `daycount_exact` discounting (`f * yearFraction`) as default (causes `ACT/365F` par bonds on leap years to deviate slightly from 100, e.g. `99.999616` in QuantLib).

### D-020 — Guarded Newton-Raphson with pure-`Decimal` Brent fallback and institutional YTW — ACTIVE (S-005)
- Why: Newton with analytic `dP/dy` converges quadratically when steps stay inside the bracket `[lo, hi]` (`y > -f`); any out-of-bracket or zero-slope step falls back to pure-`Decimal` Brent (`tol = 1e-12`) for guaranteed convergence even on negative or extreme yields. `yield_to_worst` returns `min(YTM, min(YTCs))`.
- Alternative rejected: pure Newton (can diverge on steep/negative yields) or float `scipy.optimize.brentq` (violates no-float reference path rule).

### D-021 — Pure-`Decimal` sequential par-curve bootstrapping + log-linear DF / linear zero interpolation — ACTIVE (S-006)
- Why: sequential deterministic bootstrapping guarantees every input par quote reprices exactly to par (100) without nonlinear curve-fitting local minima or SciPy float dependencies. Log-linear discount-factor interpolation (`z(t)*t` linear, yielding piecewise-constant forward rates) is the default alongside linear zero-rate interpolation (`02` §8).
- Alternative rejected: parametric Nelson–Siegel optimization as primary method (does not guarantee exact par repricing of input market quotes).

### D-022 — Continuous Z-spread and canonical SHA-256 market-snapshot hashing — ACTIVE (S-006)
- Why: Z-spread solves `Σ CF_k * DF(t_k) * exp(-s * t_k) = dirty_target` in pure `Decimal`; market snapshots normalize `Decimal` strings (`canonical_decimal_str`) and sort JSON keys before SHA-256 hashing so CSV and JSON inputs with identical economic data produce identical hashes and byte-identical outputs.
- Alternative rejected: hashing raw file bytes (white-space, key ordering, or `"2.0"` vs `"2"` would break reproducibility across formats).

### D-023 — Piecewise-linear empirical bid book, Logistic demand simulation, and dirty-price default (Q-06) — ACTIVE (S-007)
- Why: `EmpiricalBidBook` aggregates bids at identical yields and interpolates cumulative demand piecewise-linearly (non-decreasing in yield, exact finite-difference derivative, exact step clearing yield). `LogisticDemandModel` (`D(y) = d_max / (1 + exp(-k(y - y0)))`, labeled `"simulation"`) gives an analytic `D'(y)` and a unique revenue peak where `|ε| = 1`. `price_basis="dirty"` is default (`Q-06`) because buyers pay dirty price and `P_dirty'(y)/P_dirty(y) = -ModDur`, with `"clean"` also selectable.
- Alternative rejected: polynomial demand (can become non-monotonic or negative) or fixed clean-only basis.

### D-024 — Padded `(N, M)` float64 NumPy tensor batch pricer + masked Newton/bisection solver — ACTIVE (S-008)
- Why: packing reference schedules into contiguous `(N, M)` `float64` arrays with a boolean flow mask lets NumPy price and differentiate 5,000 bonds in ~21 ms (`~229k bonds/sec` kernel) and solve yields via masked Newton + bisection in ~216 ms (`~23k bonds/sec` kernel) while agreeing with the 34-digit `Decimal` reference path within `5.1e-13` (price) and `9.5e-12` (yield). Separating schedule packing from kernel execution avoids duplicating schedule logic and pinpoints pure-Python packing (`~1,050 bonds/sec`) as the 10x scale bottleneck (`02` §6).
- Alternative rejected: pure-Python multiprocessing over `Decimal` (slower kernel and harder to vectorize).

### D-025 — React 18 + Vite + TypeScript SPA with hash permalinks & custom SVG charts (`P7.2`, `Q-09`) — ACTIVE (S-009)
- Why: owner chose React + Vite (`Q-09`). Using TypeScript, custom SVG charts (`SvgLineChart`, zero external chart packages), and base64url hash permalinks (`#/<page>?bond=...`) keeps the frontend build under 2 seconds (~187 kB JS) and ensures FastAPI `StaticFiles` and static fallback hosts never 404 on deep links.
- Alternative rejected: heavy third-party UI/charting libraries (slower installs and larger container layers).

### D-026 — FastAPI `NativeTelemetry` disabled + HTTP-boundary `ApiDecimal` coercion — ACTIVE (S-009)
- Why: `fastapi==0.165.1` `NativeTelemetry` raises `TypeError` against `opentelemetry-api==1.46.0` (`_logs.get_logger` signature mismatch); passing `telemetry={"tracing": False, "metrics": False, "logs": False}` resolves it cleanly. `ApiDecimal` converts JSON numbers safely at the HTTP edge while Python domain `TermSheet` still rejects raw floats (`D-017`).
- Alternative rejected: downgrading FastAPI or weakening domain `ExactDecimal` checks.

---

## 5. Day-count and convention scope (to implement; sources to cite in code)

Seven day-count conventions in scope: 30/360 US, 30E/360, 30E/360 ISDA, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA. Naming varies between sources; each implementation must cite its reference and be tested against hand-checked examples and oracles. Business-day rules: Following, Modified Following, Preceding.

---

## 6. Free data sources (candidates — availability and licences UNVERIFIED, F-021)

RBI (G-Sec auction results), FBIL (benchmarks, valuation data), NSE and BSE debt-market pages, NSE/RBI holiday lists. Most have no clean API; plan is small dated snapshot files committed to the repo and read through the market-data layer (never hardcoded into logic). Synthetic bid books are labeled "simulation".

---

## 7. Hurdles and plans (summary)

| Hurdle | Plan |
|---|---|
| Unknown evaluation data format | Ask coordinator (Q-03); build a flexible loader with a mapping config |
| Hidden term-sheet conventions | Support many conventions via data-driven templates; property and parity tests |
| Excel/QuantLib parity subtleties (final coupon period, rounding) | Use multiple oracles; document each discrepancy (F-015) |
| No free real bid-book data | Upload adapter, parametric model labeled "simulation", RBI auction points as anchor only (F-018) |
| Free hosting sleep / cold start | Static fallback page; keep-alive ping (UNVERIFIED) |
| Beginner cannot debug | Tests first, small modules, AI explains each module, DECISIONS in this file |
| Indian conventions might be wrong | Tag UNVERIFIED; verify against primary sources before encoding as VERIFIED |

---

## 8. FACTS REGISTER

Rule: an item becomes VERIFIED only when checked against a primary source or an executed test, and the source/evidence is written in the "Evidence" column.

### Verified

| ID | Fact | Evidence | Date |
|---|---|---|---|
| F-001 | The challenge requirements summarized in section 1 | Owner-provided PDF text, session S-001 | 2026-12-05 |
| F-002 | Antigravity loads `AGENTS.md` / `GEMINI.md` and `.agents/rules/*.md` from the workspace; supports `@file` mentions; rules have size limits (numbers not captured); sources disagree on whether sub-folders are scanned, so keep `AGENTS.md` at the workspace root | antigravity.google rules docs, retrieved via web search in S-001 | 2026-12-05 |
| F-003 | Antigravity workflows are markdown files invoked via slash command, max 12,000 characters each | antigravity.google rules/workflows docs, S-001 | 2026-12-05 |
| F-013 | QuantLib 1.44 includes `India(India.NSE)` with 21 holidays in 2024, 15 in 2025, 20 in 2026 (mixing NSE + RBI/Maharashtra bank holidays), and drops to 3 fixed holidays in 2027 (no moving lunar dates past 2026) | Direct inspection of `QuantLib==1.44` (`test_india_calendar_quantlib.py`, PR-004) and NSE 2024–2026 holiday calendars (`india_nse.yaml`) | 2026-12-05 |
| F-020 | Elasticity chain-rule derivation in D-002 (finite-difference vs analytic, monotonic demand, `|ε| = 1` at revenue peak, negative sign) | Verified in pure `Decimal` via Hypothesis property tests (`test_elasticity_properties.py`, PR-008) | 2026-12-05 |
| F-016 | Free-tier terms: Render Free Docker supports custom `Dockerfile` (750 hrs/mo, 15-min idle spin-down, ephemeral disk); Cloudflare Pages offers unlimited static bandwidth (500 builds/mo, 25 MiB/file); Hugging Face Spaces restricts new Docker compute Spaces to paid PRO/Team plans (Static Spaces free) | Official Render, Cloudflare Pages, and Hugging Face Spaces docs via web search in S-010 | 2026-12-05 |
| F-014 | LibreOffice Calc evaluates `PRICE`, `YIELD`, and `DURATION`: matches engine on `basis=0` (`30/360 US`) to `3.3e-13` (`PRICE`), `6.0e-16` (`YIELD`), and `4.9e-15` (`DURATION`), and on `basis=1` (`ACT/ACT ICMA`) to `3.3e-13` (`PRICE`) / `6.0e-16` (`YIELD`) with `0.00154` `DURATION` difference | Live `soffice.exe --headless --convert-to xlsx` execution in S-011 (`PR-012`) | 2026-12-06 |
| F-022 | `QuantLib==1.44` pip wheel installs and imports cleanly on both Windows Python 3.12 and Linux `python:3.12-slim-bookworm` Docker | Windows `uv sync` (`S-002`) + Linux Docker build & container tests (`S-012`, `PR-013`) | 2026-12-06 |
| F-023 | `uv` (`0.13.13`) lockfile workflow (`uv.lock`) works identically on Windows and inside the Linux Docker image | Windows `uv sync` (`S-002`) + Linux Docker `uv sync --locked` (`S-012`, `PR-013`) | 2026-12-06 |

### Unverified (to verify; do not treat as fact)

| ID | Claim | How to verify |
|---|---|---|
| F-010 | Indian G-Sec conventions (day count, coupon frequency, settlement lag) | FBIL/RBI/FIMMDA primary documents |
| F-011 | T-bill conventions (believed ACT/365) | RBI/FBIL docs |
| F-012 | Corporate/retail bond conventions: monthly/quarterly coupons, ACT/365 vs 30/360 per term sheet, record date (typically 15 days before) | SEBI NCS rules, sample term sheets |
| F-015 | Excel PRICE treats the last coupon period with a special formula | Excel/LibreOffice documentation and tests |
| F-017 | Groq/Gemini free-tier limits (sources conflicted in S-001: figures like roughly 30 requests/minute and 1,000/day were seen but vary by account and model) | Check the provider consoles |
| F-018 | RBI G-Sec auction results publish bids received, accepted amount and cut-off yield | Inspect real RBI auction releases |
| F-019 | Indian tax treatment of bond interest (TDS etc.) | Income-tax primary sources before any post-tax feature |
| F-021 | Availability and licensing of FBIL/RBI/NSE/BSE data for reuse | Site terms |

---

## 9. Open questions (Q-IDs)

| ID | Question | Who | Status |
|---|---|---|---|
| Q-01 | Which Sunday is the cut-off? (PDF says only "Sunday, 5:00 PM IST") | Owner / coordinator | Open |
| Q-02 | What exactly does "price elasticity of demand" mean to the evaluators? | Coordinator | Open |
| Q-03 | Format of the "sample evaluation data" | Coordinator | Open |
| Q-04 | Is the repo structure check strict about extra top-level files/folders (docs/, Makefile, AGENTS.md) and about the root folder name `yubi-challenge-`? | Coordinator | Open |
| Q-05 | Confirm the project folder name under `D:\Projects` (placeholder: `yubi-challenge-bond-engine`) | Owner | Resolved in S-002: `D:\Projects\Yubi` |
| Q-06 | Dirty or clean price in the elasticity formula (proposal: dirty) | Resolved in S-007: default `dirty` (`D-023`), `clean` also supported via `price_basis` | Open |
| Q-07 | PDF examples cite Problems 4, 7 and 10 though five problems exist — generic? | Coordinator | Open |
| Q-08 | Rounding rules the evaluators expect for price/accrued | Coordinator / oracles | Open |
| Q-09 | Frontend technology and visual design of each section | Resolved in S-009 (`D-025`): React 18 + Vite + TypeScript (`src/web/`) | Open |
| Q-10 | Final hosting provider | Recommendation ready in S-010 (`D-011`: Render Free Docker + Cloudflare Pages fallback); deploy once pushed to GitHub | Open |
