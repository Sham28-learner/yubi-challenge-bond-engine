# Technical Defense & Submission Kit (`P8.5`, `P8.6`, `P8.7`)

> Plain-language guide to help you explain, defend, and freeze the project cleanly.

---

## 1. Two-Minute Architecture Pitch (Memorize This Flow)
1. **Why dual path?** Money and day-count fractions cannot tolerate binary floating-point rounding drift (`0.1 + 0.2 != 0.3`). So our **reference engine** uses Python `Decimal` (34 digits) and exact `Fraction` day counts (`D-003`). When you need speed across thousands of bonds, our **batch engine** builds schedules once, packs cash flows into a 2D NumPy `float64` matrix, prices 5,000 bonds in ~21 ms (`~229k bonds/sec`), and reconciles against the `Decimal` reference path (`max_dirty_diff = 5.12e-13`).
2. **Why data-driven YAML conventions?** Hardcoding `if bond == "GSEC"` fails adversarial tests and disqualifies submissions. All conventions (`frequency`, `day_count`, `business_day_convention`, `calendar`) live in YAML templates (`src/bondengine/data/conventions/`), and unverified Indian templates explicitly emit `W_UNVERIFIED_TEMPLATE` until verified against RBI/FBIL/SEBI sources.
3. **What makes our elasticity solid?** Since the PDF didn't define "price elasticity of demand" for a bond, we built a **two-layer** system (`D-002`): Layer 1 computes exact `dP/dy = -ModDur * P` from the pricing engine; Layer 2 computes demand `D(y)` from either an uploaded CSV bid book or a seeded logistic simulation model, combining them via the chain rule `ε = (D'(y)/D) / (P'(y)/P)` and solving the clearing yield and revenue peak (`|ε| = 1`).

---

## 2. Likely Cross-Questions & Ready Answers

| Question | Plain-Language Answer | Code / Test Proof |
|---|---|---|
| **Why did `ACT/365F` differ by ~0.024 from QuantLib?** | QuantLib compounds continuously in day-count time `f * actual_days / 365` (so 2024 leap year gets exponent `366/365`), whereas street period compounding (`02` §4.1) uses period fraction `w + k - 1`, ensuring par bonds always price at 100 on coupon dates. On `ACT/ACT ICMA` and `30/360 US`, both match to `1e-11`. | `test_quantlib_harness.py`, `D-019` |
| **Why does Excel `PRICE(basis=3)` differ slightly from your `ACT/365F`?** | Excel `PRICE(basis=3)` hardcodes every coupon cash flow to `100 * rate / freq` (`4.00`), while actual `ACT/365F` bond coupons pay `100 * rate * actual_days / 365`. On `basis=0` (`30/360 US`) and `basis=1` (`ACT/ACT ICMA`), we match Excel to `1e-12`. | `test_excel_formula_parity.py` |
| **What happens if a bond matures in 2030 and your India holiday calendar only covers 2024–2026?** | We checked `QuantLib==1.44` (`F-013`) and found QuantLib silently drops moving Indian lunar holidays after 2026 (only 3 fixed dates left in 2027). Instead of pretending there are zero holidays, our calendar loader checks `covered_years` and attaches a visible `W_CALENDAR_YEAR_MISSING` warning. | `india_nse.yaml`, `test_india_calendar_quantlib.py` |
| **What if Newton's yield solver diverges on a negative or deep-discount yield?** | Every Newton step is checked against the valid yield bracket `[lo, hi]` (`y > -f`). If a step jumps outside or hits a flat slope, it immediately falls back to pure-`Decimal` Brent's method inside the bracket, guaranteeing convergence. | `yield_solver.py`, `D-020` |
| **How does your engine behave at 10x throughput (`50,000` bonds)?** | Our 5,000-bond benchmark shows NumPy solves prices/risk in `21 ms` (`229k/sec`), while pure-Python schedule building takes `4.76 s` (`1,050/sec`). So 10x scale (~50k bonds) is schedule-packing-bound (~48 s single-core), solvable via template schedule caching and `ProcessPoolExecutor`. | `benchmark.py`, `D-024` |
| **Tell me about a real AI bug you caught.** | While testing Layer 1 sensitivity (`S-007`), Python's unary `-x` on a 34-digit `Decimal` rounded silently to the caller's 28-digit default context (`A-003`), breaking exact equality. Switching to `.copy_negate()` fixed it cleanly. | `05_HISTORY_LOG.md` `A-003` |

---

## 3. Live Constraint-Change Drills (For the Interview)
1. **Change a bond's day-count or holiday rule live:** Edit `src/bondengine/data/conventions/india_gsec.yaml` (or pass overrides in the Pricer UI / JSON request) — zero Python code changes needed.
2. **Add a new holiday year (e.g. 2027 NSE circular):** Add `2027` to `covered_years` and append dates under `holidays:` in `src/bondengine/data/calendars/india_nse.yaml` — `W_CALENDAR_YEAR_MISSING` disappears automatically.
3. **Add a new day-count convention:** Add one pure `Fraction` function + enum entry + dispatch entry in `src/bondengine/daycount/fractions.py` and add hand-checked cases in `tests/unit/test_daycount.py`.

---

## 4. Free Hosting Plan (`P8.5`, Verified Terms `F-016`)
- **Primary live container host:** **Render Free Web Service (Docker)** — supports custom `Dockerfile` deployments free (750 workspace hours/month), stateless compatible, spins down after 15 min inactivity (~1 min cold start).
  - *Note:* Hugging Face Spaces now restricts new Docker compute Spaces to paid PRO/Team plans (`F-016` verified 2026-12-05), so Render Free Docker is recommended over HF Spaces.
- **Static fallback (`Q-10`):** **Cloudflare Pages** — unlimited free static bandwidth, zero cold starts. Build `src/web/` (`npm run build`) and deploy `src/web/dist/` (or connect a pre-computed JSON snapshot mode if the Render backend is sleeping).

---

## 5. Pre-Submission Freeze Checklist (`P8.6`, `R-13`, `R-15`)
Before the cut-off (**Sunday 5:00 PM IST**):
1. Install Docker Desktop locally (and optionally `make` & LibreOffice) and run:
   - `docker build -t yubi-bond-engine .`
   - `docker run --rm yubi-bond-engine uv run --no-sync pytest`
   - `make run` (confirm `< 3 minutes` end-to-end)
2. Fill the 3 placeholders at the top of `SUBMISSION.md`:
   - `Institution & Roll ID`
   - `GitHub Repository` URL
   - `Target Commit Hash` (after final commit!)
3. Tag & record the frozen commit SHA:
   ```bash
   git add -A && git commit -m "Submission freeze candidate"
   git tag -a submission-v1 -m "Yubi Problem 1 final submission"
   git rev-parse HEAD
   ```
4. Paste the exact `git rev-parse HEAD` SHA into `SUBMISSION.md`? Wait — changing `SUBMISSION.md` creates a new commit! So put the final code SHA (or make `SUBMISSION.md` update + amend/final commit, OR record the SHA of the submission email/form matching the exact frozen commit; wait: if `SUBMISSION.md` asks for `target commit hash`, commit everything else, note the target or amend/set once pushed, or ask coordinator if `SUBMISSION.md` hash refers to the final repo commit!).
5. **Do NOT push any commits after the cut-off (`R-13`).**
