# 00_MASTER — Yubi Bond Pricing Engine (Problem 1)

> START HERE. Any AI agent working on this project must read this file first, completely.
> Last updated: 2026-12-05 (Session S-010, Phase 8 submission hardening mostly complete).

---

## 1. CURRENT STATE (the only block that changes every session — keep it accurate)

| Item | Value |
|---|---|
| Project phase | Phase 8 mostly complete (Part 1 core complete; `P8.2` Docker build, `P8.6` final freeze, `P6.4` live `soffice`, and `P0.5` `make` pending local tool install / owner placeholders). |
| Code written | Full Part 1 engine (`terms/`, `daycount/`, `calendars/`, `schedule/`, `pricing/`, `risk/`, `curves/`, `marketdata/`, `elasticity/`, `batch/`, `api/`, `runner.py`), React + Vite SPA (`src/web/`), `README.md`, `SUBMISSION.md` (769 words), `docs/INTERVIEW_KIT.md` |
| Tests run | `uv run --frozen pytest tests/unit tests/property tests/perf -q` + `python -m bondengine.runner` + full `uv run --frozen pytest -v` (358 tests); `uv run --frozen ruff check .` |
| Last completed milestone | `M7 — API and website MVP` (`M8` awaits local Docker build verification, owner placeholders in `SUBMISSION.md`, and final freeze) |
| Next task | Verify Docker build (`P8.2`), `make run` (`P0.5`/`P8.1`), optional `soffice` (`P6.4`), fill `SUBMISSION.md` placeholders (`P8.6`), or start Part 2 (`P9.1+`) |
| Sessions so far | 10 (S-001 planning; S-002 Phase 0; S-003 M1; S-004 M2; S-005 M3; S-006 M4; S-007 M5; S-008 Phase 6; S-009 M7; S-010 Phase 8) |
| Blocking open questions | See section 9 of 01_REQUIREMENTS_AND_DECISIONS.md (`Q-01`–`Q-04`, `Q-07`, `Q-08`, `Q-10`) |

If this table disagrees with 03_ROADMAP_AND_TASKS.md or 05_HISTORY_LOG.md, the roadmap checkboxes and history log win; fix this table.

---

## 2. What this project is

A submission for the **Yubi Engineering Campus Challenge (VIT x Yubi)**. The owner chose **Problem 1 — High-Precision Bond Pricing Engine**:

> "Construct a deterministic, high-throughput bond pricing engine that handles market data, complex term-sheet conventions, day-count fractions, cash-flow schedules, price elasticity of demand." (copied from the challenge PDF)

Deliverables: a GitHub repo in the required structure, a 800-word max SUBMISSION.md, a one-command run (under 3 minutes), tests proving invariants, and a live technical defense where the owner must explain and justify everything. The owner wants a **website first** (software/app only as a fallback), built with **free resources only**, hostable free, India-specific data where useful, and **features that make it stand out**, not a generic solution.

Work is split in two parts:
- **Part 1** — tick every compulsory requirement in the PDF (Phases 0–8, milestone M8).
- **Part 2** — improvements and unique features (Phase 9+).

---

## 3. About the owner and how to work with them

- Name/identity details are not needed for coding. The owner is a final-year student, **an absolute beginner at hand-writing code**, building this by "vibe coding" with AI assistance, but has built several full-stack and AI projects (using Groq and Gemini for LLM inference).
- The owner must be able to **explain and defend every decision** in an interview and cross-questioning. So: explain in plain language, give practical examples, record the "why" for every decision.
- Style: informal, direct, concise. Honest feasibility judgments over flattery. Prefer tables for structured content, targeted fixes over rewrites.
- Tool used for coding: **Google Antigravity** (agentic IDE). Project lives on Windows at `D:\Projects\Yubi` (confirmed in S-002; Q-05 resolved).
- Free-only rule: no paid APIs, services, datasets or hosting.

---

## 4. Golden rules for any AI working here

1. **No hallucination.** Never state a convention, regulation, API limit, price, or number as fact unless it is verified. Unverified items are tagged `UNVERIFIED` in the facts register (01 file, section 8). If you are unsure, say so and propose how to verify.
2. **Evidence over claims.** Never mark a task done unless tests actually ran green in this session and you can paste the command and result. Never claim a file exists that you did not create.
3. **Money and rates: no binary floats in the reference path.** Use `Decimal` for amounts and `Fraction` for day-count fractions. A separate NumPy float path is allowed for throughput but must be reconciled against the reference path in tests.
4. **Tests first.** Write or show tests before implementation. Tests are the specification.
5. **No hardcoded logic.** The challenge disqualifies hardcoded logic, lookup tables and over-fitted solutions. Conventions come from data/config templates, not `if bond_name == ...`.
6. **Never silently wrong.** Bad or missing input raises a typed error with a code. Missing calendar years raise a visible warning, never a silent default.
7. **The LLM never prices.** Any LLM feature (term-sheet extractor, Part 2) only extracts structured data for human confirmation. All math is deterministic code.
8. **Small steps.** One task at a time, small files with one job each. Commit only when tests are green.
9. **Respect the freeze.** After the challenge cut-off, no commits to the submitted branch.
10. **Keep the docs alive.** Update the docs as described in Appendix B at the end of every session. Never delete history; only append.
11. **Explain.** After each module, explain it in plain language, and record a 3–5 line "why" in 01 (decision log) when a design choice was made.
12. **Real AI-mistake log.** Genuine AI errors caught during the build go into the AI log (05 file). Never invent entries.

---

## 5. File map (all in `docs/`)

| File | Read it when | Contains |
|---|---|---|
| `00_MASTER.md` | Always, first | This file: state, rules, map, session protocol, prompts |
| `01_REQUIREMENTS_AND_DECISIONS.md` | Before design choices | PDF requirements (R-IDs), constraints, decision log (D-IDs), facts register (verified vs unverified), open questions |
| `02_ARCHITECTURE_AND_SPEC.md` | Before writing code | Repo layout, modules, formulas, schema, API, test strategy |
| `03_ROADMAP_AND_TASKS.md` | Every session start and end | Phases, task IDs (P#.#), milestones (M#), checkboxes, next tasks |
| `04_PAGES_AND_UX_FLOW.md` | Before frontend work | Pages, sections, flow, API needs per page (visual design still pending from owner) |
| `05_HISTORY_LOG.md` | Session start (skim) and end (append) | Append-only session history, proof records, AI-assistance audit log |

ID conventions used everywhere: requirements `R-xx`, decisions `D-xxx`, facts `F-xxx`, tasks `P<phase>.<n>`, milestones `M<n>`, sessions `S-xxx`, AI-log entries `A-xxx`, open questions `Q-xx`.

---

## 6. Session protocol

**Start of session**
1. Read this file, then 03 (find the next tasks), then skim the last 2 entries of 05.
2. Read 01 and 02 sections relevant to the tasks.
3. Report back in your own words: project understanding, current state, what you will do this session, and any doubts. Wait for the owner's go-ahead.

**During session**
- Work task by task. After each task: run tests, show results, explain in plain language.
- Collect: decisions made, facts verified, AI mistakes caught, commands run and their results.

**End of session**
- Run the end-of-session prompt (Appendix B). It updates every file, cross-checks consistency, and writes the next session's prompt.

---

## 7. Repository (target) and run command

Target layout and rationale are in 02. Required by the PDF: `README.md`, `SUBMISSION.md`, `Dockerfile`, `src/`, `tests/`. The `docs/` folder holds these six files. One-command run target: `make run` (must build and run end-to-end on sample data in under 3 minutes). Status: not yet created.

---

## 8. Key facts at a glance (details and sources in 01)

- Evaluation weights: Correctness and invariants 35%, Software engineering rigor 25%, Performance and quantitative depth 20%, Technical defense 20%.
- Hard cut-off: "Sunday, 5:00 PM IST" per the PDF (which Sunday is not stated in the PDF — open question).
- Submission needs: name and roll number, problem identifier and title, public repo URL (or reviewer access), frozen commit SHA.
- AI assistants are permitted; an AI Assistance Audit Log with at least one real AI mistake is mandatory in SUBMISSION.md.
- Elasticity decision: layered — exact price-yield sensitivity (layer 1) plus a demand curve in yield space (layer 2). See D-002.

---

## Appendix A — INITIAL PROMPT (paste into the AI at the start of every new session)

```
You are the lead AI engineer on a project I'm building for the Yubi Engineering
Campus Challenge (Problem 1: High-Precision Bond Pricing Engine). I am an
absolute beginner at writing code, so I rely on you for implementation and I
must be able to explain and defend every decision in an interview.

The project docs live in the docs/ folder of this workspace. Read them now in
this exact order, completely:
1. @docs/00_MASTER.md
2. @docs/03_ROADMAP_AND_TASKS.md
3. @docs/05_HISTORY_LOG.md  (at least the last two session entries)
4. @docs/01_REQUIREMENTS_AND_DECISIONS.md
5. @docs/02_ARCHITECTURE_AND_SPEC.md
6. @docs/04_PAGES_AND_UX_FLOW.md  (only if this session touches the frontend)

Rules you must follow: everything in section 4 "Golden rules" of 00_MASTER.md.
In particular: do not hallucinate; treat anything tagged UNVERIFIED as
unverified; never claim a task is done without running tests and showing the
output; no binary floats in the reference pricing path; no hardcoded logic;
the LLM never prices; only free tools.

Before writing any code, reply with:
(a) a 5-line summary of the project in your own words,
(b) the current state (phase, last milestone, what exists on disk — check the
    actual files, do not just trust the docs),
(c) any mismatch you found between the docs and the actual workspace,
(d) the tasks you propose to do this session (from the roadmap "Next up"),
(e) anything unclear or unverified that you need me to decide or verify.
Then wait for my go-ahead.

After I approve: work one task at a time. Write or show tests first, then the
implementation, run the tests, and explain what you built in plain language
with a practical example. Keep files small and single-purpose. Record every
design choice you make so it can go in the decision log.
```

---

## Appendix B — END-OF-SESSION PROMPT (paste at the end of every session)

```
The session is ending. Update the project docs in docs/ to reflect exactly what
happened in this session, then give me the prompt for the next session.

Be strict: only record what actually happened. Do not mark any task done unless
tests ran green in this session; paste the command and the result as evidence.
If something was attempted but not finished, mark it in progress, not done.

Do these steps in order:

1. INSPECT. List the actual files in the workspace and run the test suite (and
   `make run` if it exists). Compare reality to the docs and note mismatches.

2. UPDATE 03_ROADMAP_AND_TASKS.md: tick finished tasks and milestones, mark
   in-progress ones, add any new tasks with proper IDs, and rewrite the
   "Next up" list (the next 3–6 tasks).

3. APPEND to 05_HISTORY_LOG.md (never edit old entries): a new session entry
   (S-xxx) with date, goals, tasks completed (IDs), files created/changed,
   commands run with their real outputs (proof record), test counts and
   results, problems hit and how they were solved, and open issues.
   If an AI tool produced flawed logic, a wrong assumption or a bug this
   session, add an entry to the AI Assistance Audit Log (A-xxx) with what was
   wrong, how it was diagnosed, and the fix. Only genuine events.

4. UPDATE 01_REQUIREMENTS_AND_DECISIONS.md: add new decisions (D-xxx) with
   reasoning and rejected alternatives; update the facts register — move an
   item from UNVERIFIED to VERIFIED only if you verified it this session and
   cite the source or test; update open questions and requirement statuses.

5. UPDATE 02_ARCHITECTURE_AND_SPEC.md and 04_PAGES_AND_UX_FLOW.md if the design
   changed. UPDATE the CURRENT STATE table in 00_MASTER.md.

6. CROSS-CHECK. Verify: all IDs are consistent across files; no task is marked
   done without evidence; nothing is marked VERIFIED without a source; the
   repo layout in the docs matches the real one; no claim in the docs
   contradicts another file. List every inconsistency you found and fixed, and
   any you could not fix.

7. SHOW me a short summary of what changed in each file.

8. WRITE THE NEXT SESSION PROMPT. Produce a ready-to-paste prompt that begins
   with the content of Appendix A of 00_MASTER.md and then adds a section
   "THIS SESSION'S FOCUS" with: the exact tasks (IDs) to do, relevant context
   and decisions, files to look at first, commands to run to check the state,
   known issues or traps, and the definition of done for the session.
```

---

## Appendix C — Antigravity tips (verified against Antigravity docs on 2026-12-05)

- Antigravity loads `AGENTS.md` or `GEMINI.md` and `.agents/rules/*.md` from the workspace folder; files can be referenced with `@path` mentions. Rules have size limits (exact numbers not captured), so keep any rules file short.
- Recommended: create a tiny `AGENTS.md` in the repo root (workspace root, not inside `docs/`) with this content:

```
# Project rules (short)
This is the Yubi Bond Pricing Engine project. Before doing anything, read
docs/00_MASTER.md and follow its Golden rules and Session protocol.
Never mark work done without test evidence. Never invent facts.
```

- Optional: Antigravity workflows are markdown files invoked with a slash command and are limited to 12,000 characters each; Appendix B fits and can be saved as a workflow (e.g. `/end-session`) if you want a shortcut.
- Note: whether `AGENTS.md` at the root counts as an extra top-level file for the challenge's repo-structure check is unknown (see Open Questions Q-04 in 01).
