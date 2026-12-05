# 03 — Roadmap, Tasks and Milestones

> Last updated: 2026-12-05 (S-010).
> Legend: `[ ]` not started · `[~]` in progress · `[x]` done (evidence must exist in 05_HISTORY_LOG.md) · `[!]` blocked.
> No fixed deadline (D-013). Part 1 = Phases 0–8 (done at M8). Part 2 = Phase 9+.
> Definition of done for any task: tests green (or, for non-code tasks, an artifact exists), evidence recorded in 05, relevant docs updated.
> Close-out ritual after every phase: update 05, add genuine AI mistakes to the AI log, add design "why" notes to 01, commit only when tests are green.

---

## NEXT UP (rewrite at the end of every session)

1. P8.2 — Verify Docker build & `make run` on a clean container (`P0.4`/`P0.5` once Docker & `make` are installed)
2. P8.6 — Fill `SUBMISSION.md` placeholders (roll number, GitHub URL, frozen SHA) and execute final tag/SHA freeze before cut-off
3. P6.4 — Optional live LibreOffice `soffice --headless` parity run once LibreOffice is installed
4. P0.8 — Optional coordinator questions (`Q-01`–`Q-04`, `Q-07`)
5. Part 2 (`P9.1`–`P9.8`) — Explainable formula traces, hash-verified replay permalinks, float-vs-Decimal drift report, LLM term-sheet extractor, book-building simulator, Verification Center & Methodology pages

---

## PHASE 0 — Setup

- [x] P0.1 Create repo folder (`D:\Projects\Yubi`, Q-05 resolved) and `git init` + skeleton
- [x] P0.2 Create `docs/` with the six files (verified on disk via PR-002 in S-002)
- [~] P0.3 Python 3.12 plus pinned lockfile (`uv 0.13.13`, Python `3.12.16`, `uv.lock`, `QuantLib 1.44` & `NumPy 2.5.5` verified on Windows; Docker run pending Docker install)
- [~] P0.4 Dockerfile (written and pinned to `python:3.12-slim-bookworm` + `uv:0.13.13`; `docker build` pending Docker install)
- [~] P0.5 Makefile (`test`, `lint`, `run`, `bench` written; `make` execution pending `make` install on Windows)
- [x] P0.6 GitHub Actions workflow running the tests (`.github/workflows/ci.yml` created)
- [x] P0.7 First empty test run passes (`tests/unit/test_smoke.py` — 2 passed)
- [ ] P0.8 Send coordinator questions: Q-02 (elasticity meaning), Q-03 (sample data format), Q-04 (repo structure strictness), Q-07 (problem numbers in PDF examples)

**M0 — Foundation:** a clean clone runs `make test` green inside Docker.

## PHASE 1 — Day counts and calendars

- [x] P1.1 Seven day-count functions returning exact `Fraction` (30/360 US, 30E/360, 30E/360 ISDA, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA) with hand-checked tests
- [x] P1.2 Business-day adjusters (Following, Modified Following, Preceding)
- [x] P1.3 Calendar loader from data files, with warning on missing years
- [x] P1.4 India holiday data file with source and year (check QuantLib India calendar coverage, F-013)
- [x] P1.5 Leap-year and month-end edge-case tests

**M1 — Day counts and calendars (ACHIEVED S-003):** all convention and calendar tests green (60 passed, PR-004).

## PHASE 2 — Term sheet and schedules

- [x] P2.1 Term-sheet schema
- [x] P2.2 Validation with typed error codes (final error-code list defined here)
- [x] P2.3 Convention templates in YAML (Indian templates tagged `verified: false` until F-010..F-012 are checked)
- [x] P2.4 Schedule generator (frequencies, EOM, stubs)
- [x] P2.5 Record and ex dates
- [x] P2.6 Put/call schedules
- [x] P2.7 Amortizing and step-coupon support
- [x] P2.8 Schedule property tests

**M2 — Term sheet and schedules (ACHIEVED S-004):** schedules match hand-checked examples, QuantLib schedule parity, and Hypothesis invariants; no cash flow lands on a holiday (88 passed, PR-005).

## PHASE 3 — Pricing core

- [x] P3.1 PV discounting by period compounding
- [x] P3.2 Dirty, clean and accrued interest
- [x] P3.3 Yield solver (Newton with Brent fallback)
- [x] P3.4 Zero-coupon and floating variants
- [x] P3.5 Yield to call, put and worst
- [x] P3.6 Rounding-policy object
- [x] P3.7 Round-trip and monotonicity property tests

**M3 — Pricing core (ACHIEVED S-005):** `yield(price(y)) == y` within tolerance (`1e-11`) on random bonds; par bonds price at 100 on coupon dates (103 passed, PR-006).

## PHASE 4 — Risk, curves, market data

- [x] P4.1 Macaulay and modified duration, convexity, DV01
- [x] P4.2 Scenario shocks (parallel shifts)
- [x] P4.3 Zero-curve bootstrap or Nelson–Siegel (pure-Decimal par bootstrapping chosen, D-021)
- [x] P4.4 Z-spread
- [x] P4.5 Market-data loader (as-of date, interpolation, stale and outlier checks)
- [x] P4.6 Content-hashed snapshots

**M4 — Risk, curves, market data (ACHIEVED S-006):** analytic duration/convexity match finite-difference and QuantLib; identical snapshots give byte-identical output (115 passed, PR-007).

## PHASE 5 — Elasticity (D-002)

- [x] P5.1 Layer 1: dP/dy from the engine
- [x] P5.2 Empirical bid-book demand curve (CSV upload)
- [x] P5.3 One parametric demand model (seeded, labeled "simulation")
- [x] P5.4 Elasticity via the chain rule (`dirty` default, `clean` selectable, Q-06 resolved in D-023)
- [x] P5.5 Clearing-yield solver
- [x] P5.6 Property tests (finite-difference vs analytic, monotonic demand, |ε|=1 at revenue peak, negative sign)

**M5 — Elasticity (ACHIEVED S-007):** all P5.6 properties hold (123 passed, PR-008, F-020 verified).

## PHASE 6 — Throughput and parity

- [x] P6.1 NumPy batch pricer
- [x] P6.2 Benchmark script (bonds/second, p50/p95/p99, environment recorded)
- [x] P6.3 QuantLib parity harness
- [~] P6.4 LibreOffice function parity (PRICE/YIELD/ACCRINT/DURATION) — documented Excel PRICE formula parity & CSV generator implemented (`test_excel_formula_parity.py`); live `soffice --headless` Calc run pending LibreOffice installation
- [x] P6.5 Fast-vs-reference reconciliation

**M6 — Throughput and parity (ACHIEVED S-008 for core throughput, QuantLib parity & 2,000-bond reconciliation):** NumPy fast and Decimal reference paths agree within `5.1e-13` (price) / `9.5e-12` (yield); 5,000-bond benchmark recorded (348 passed, PR-009). Live `soffice` run remains in `P6.4`.

## PHASE 7 — API and website MVP

- [x] P7.1 FastAPI endpoints (see 02 section 7)
- [x] P7.2 Frontend decision with the owner (React 18 + Vite + TypeScript; Q-09 resolved in D-025)
- [x] P7.3 MVP pages (details in 04):
  - [x] P7.3a Home
  - [x] P7.3b Bond Pricer (with Risk panel)
  - [x] P7.3c Schedule Inspector
  - [x] P7.3d Curves and Market Data
  - [x] P7.3e Elasticity Lab
  - [x] P7.3f Batch and Performance
- [x] P7.4 Error and warning display
- [x] P7.5 Permalinks for a bond setup ("current bond" shared between pages)

**M7 — API and website MVP (ACHIEVED S-009):** 10 FastAPI endpoints + React/Vite MVP built cleanly (`1.96s` Vite build, `357 passed`, PR-010).

## PHASE 8 — Submission hardening (end of Part 1)

- [x] P8.1 `make run` completes end to end on sample data in under 3 minutes (`runner.py` verified at ~5.6s; `Makefile` wired)
- [~] P8.2 Docker build verified on a clean machine (`Dockerfile` updated for multi-stage SPA+API; `docker build` pending local Docker install)
- [x] P8.3 SUBMISSION.md (800 words max, PDF template — `769` words; 3 owner placeholders to fill at freeze)
- [x] P8.4 README.md (execution flow plus the one run command)
- [x] P8.5 Free hosting plus static fallback (verified terms `F-016`: Render Free Docker + Cloudflare Pages fallback, `D-011`)
- [~] P8.6 Freeze rehearsal (checklist in `docs/INTERVIEW_KIT.md`; final tag/SHA freeze executed at submission time for `R-13`/`R-15`)
- [x] P8.7 Interview kit (`docs/INTERVIEW_KIT.md` — pitch, cross-question answers, live-change drills)

**M8 — Part 1 complete (mostly achieved S-010; final sign-off pending `P8.2` Docker build verification, `P8.6` final freeze, and `P0.5`/`P6.4` tool installs).**

## PHASE 9+ — Part 2 (only after M8)

- [ ] P9.1 Explainable pricing (formula traces)
- [ ] P9.2 Hash-verified runs and replay permalinks
- [ ] P9.3 Convention fuzzer and float-vs-Decimal drift report
- [ ] P9.4 LLM term-sheet extractor (Groq with Gemini failover, cached, offline fixture)
- [ ] P9.5 Book-building simulator
- [ ] P9.6 Scenario heatmaps and portfolio DV01 (full Risk and Scenarios page)
- [ ] P9.7 Verification Center page
- [ ] P9.8 Methodology page

**M9.x:** one milestone per P9.x feature, each with tests and a line in SUBMISSION.md.

---

## Parallel / ongoing items

- Keep the AI Assistance Audit Log (05) honest and current (R-16).
- Verify items in the facts register (01 section 8) when their phase arrives.
- Note: the planning chat's phase table had P0.1–P0.7; P0.8 (coordinator questions) was added in S-001 when the docs were written, and P9.8 (Methodology page) was added at the same time.
