# Yubi Bond Pricing Engine (Problem 1)

Deterministic, high-precision bond pricing engine and fixed-income analytics workbench built for the **Yubi Engineering Campus Challenge (Problem 1)**.

## Architecture & Execution Flow

```
TermSheet (Decimal / str, rejects float)
  │  + YAML Convention Templates (verified flag) & Holiday Calendars
  ▼
Schedule Generator (dates, EOM, stubs, record/ex dates, call/put, amortizing/step)
  ├──► Reference Path (34-digit Decimal + exact Fraction day counts)
  │       ├─► PV Pricing (dirty, clean, accrued) & Newton+Brent Yield Solver (YTM/YTC/YTP/YTW)
  │       ├─► Risk & Scenarios (Macaulay/Modified Duration, Convexity, DV01, shocks)
  │       ├─► Curves & Market Data (Par bootstrap, Z-spread, quality checks, SHA-256 snapshots)
  │       └─► Elasticity Lab (Layer 1 dP/dy + Layer 2 bid-book / logistic demand, clearing yield)
  └──► Vectorized Fast Path (padded NumPy float64 tensors + masked Newton/bisection)
          └─► Reconciled against Reference Path (< 1e-9 price/yield drift)
  ▼
FastAPI (10 endpoints + canonical SHA-256 hashes) ──► React 18 + Vite + TypeScript SPA
```

## One-Command Execution (< 3 Minutes)

On Linux / macOS / Docker:

```bash
make run
```

This runs `uv sync --locked`, verifies unit/property/perf invariant tests, and executes the end-to-end sample evaluation pipeline (`python -m bondengine.runner`).

On Windows (without `make`), run the exact equivalent:

```powershell
uv sync --locked
uv run --frozen pytest tests/unit tests/property tests/perf -q
uv run --frozen python -m bondengine.runner
```

### Other Commands

- **Full test suite (unit, Hypothesis property, QuantLib parity, 2,000-bond reconciliation):**
  `make test` (or `uv run --frozen pytest -v`)
- **5,000-bond throughput benchmark:**
  `make bench` (or `uv run --frozen python -m bondengine.batch.benchmark --batch-size 5000`)
- **Start Web App + API (after `npm run build` in `src/web`):**
  `uv run --frozen python -m bondengine.api` -> open `http://127.0.0.1:8000`
- **Container build & run:**
  `docker build -t yubi-bond-engine . && docker run --rm -p 8000:8000 yubi-bond-engine`

## Repository Structure

- `src/bondengine/` — Modular engine (`terms/`, `daycount/`, `calendars/`, `schedule/`, `pricing/`, `risk/`, `curves/`, `marketdata/`, `elasticity/`, `batch/`, `api/`, `runner.py`, `errors.py`, `data/`).
- `src/web/` — React 18 + Vite + TypeScript 6-page workbench (Home, Bond Pricer & Risk, Schedule Inspector, Curves & Market Data, Elasticity Lab, Batch & Performance).
- `tests/` — `unit/`, `property/` (Hypothesis), `parity/` (QuantLib & Excel formula oracles + 2,000-bond reconciliation), and `perf/`.
- `docs/` — Project documentation, decision log (`01_REQUIREMENTS_AND_DECISIONS.md`), roadmap, UX flow, history/AI audit log (`05_HISTORY_LOG.md`), and interview defense kit (`INTERVIEW_KIT.md`).
