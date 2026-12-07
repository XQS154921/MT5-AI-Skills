# MT5 EA Autopilot Implementation Plan

**Goal:** Complete and publish a Codex Skill and local runner for bounded, evidence-based MetaTrader 5 EA backtesting and improvement.

**Architecture:** The Skill owns task inference, source edits, candidate comparison, and rollback. A dependency-free Python runner owns MetaEditor compilation, native tester invocation, and reproducible result collection. The tester journal and report remain authoritative for model and history limitations.

**Tech Stack:** Codex Skill format, Python 3 standard library, Windows PowerShell, MetaEditor, and the native MT5 Strategy Tester.

**Spec:** `docs/superpowers/specs/2026-12-07-mt5-ea-autopilot-design.md`

## Global Constraints

- Run native MT5 execution rather than a Python approximation.
- Request Every tick based on real ticks by default and report any fallback or incomplete date coverage.
- Keep live trading, DLL imports, remote agents, and cloud agents disabled.
- Keep each run in a unique output directory and preserve its source hash, settings, raw report, and logs.
- Do not raise the EA's existing risk limits during autonomous optimization.
- Limit search to five candidates after baseline and stop after two consecutive non-improvements.
- Do not include local test artifacts, account data, generated binaries, or absolute machine paths in the push.

## Review Focus

- Localized English and Chinese tester reports must produce readable tables and stable summary fields. Test with both label sets.
- Real-tick fallback or missing-date journal entries must be surfaced as mixed or incomplete history. Unrecognized evidence remains unverified, regardless of History Quality. Test recognized and unrecognized log samples.
- Missing or malformed forward reports must not be presented as a fully validated result. Test the status decision.
- Existing `.ex5` and `.log` files beside source must survive successful and failed compilation. Test cleanup restoration.
- Paths with spaces and a pre-existing output directory must be handled without truncating or overwriting artifacts. Test the command/config builder and collision path.

---

### Task 1: Add runner regression tests

**Files:**
- Create: `mt5-ea-autopilot/tests/test_mt5_autotest.py`
- Test: `mt5-ea-autopilot/scripts/mt5_autotest.py`

**Interfaces:**
- Tests import the runner as a module and exercise deterministic helpers without launching MetaTrader.
- The history assessment helper will accept model, parsed metrics, tester log text, and requested date bounds, then return a structured status and reasons.

- [x] Add a failing test proving explicit fallback log evidence is classified as mixed even when History Quality is 100%.
- [x] Run the focused unittest and verify it fails because the history assessment behavior is not implemented.
- [x] Add tests for a clean 100% real-tick report, a non-real-tick model, missing history-quality data, localized report metrics, tester flags that disable live/DLL/remote/cloud access, and an existing output directory.
- [x] Run the tests and record which tests expose missing behavior.

### Task 2: Implement runner history assessment and status reporting

**Files:**
- Modify: `mt5-ea-autopilot/scripts/mt5_autotest.py`
- Test: `mt5-ea-autopilot/tests/test_mt5_autotest.py`

**Interfaces:**
- Add `assess_tick_history(model, metrics, log_text, from_date, to_date)` returning a dictionary with `status`, `history_quality`, and `reasons`.
- Store that dictionary in both `run.json` and `results.json` after capturing tester logs.
- Use `verified`, `mixed`, `unverified`, and `not_real_ticks` as status values.

- [x] Implement the narrowest parser behavior that passes the failing history-assessment tests.
- [x] Treat confirmed fallback or uncovered dates as `mixed`, explicit full-span real-tick evidence without gaps as `verified`, missing or unrecognized history evidence as `unverified`, and other models as `not_real_ticks`. Preserve History Quality as a separate report metric only.
- [x] Run the focused unittest and verify each test passes.
- [x] Run the full unittest suite and review the serialized run/result status fields.

### Task 3: Refine the Codex Skill and repository hygiene

**Files:**
- Modify: `mt5-ea-autopilot/SKILL.md`
- Modify: `mt5-ea-autopilot/agents/openai.yaml`
- Create or modify: `.gitignore`
- Test: skill pressure scenarios and `quick_validate.py`

**Interfaces:**
- The Skill invokes `scripts/mt5_autotest.py`, reads the run artifacts, edits the EA, and retains the best validated candidate.
- Default candidate eligibility and tick-history rules match the approved design document.

- [x] Run three pressure scenarios without relying on the draft Skill text and record baseline decisions.
- [x] Update the Skill with automatic defaults, source preservation, baseline-first behavior, tick integrity checks, the five-candidate limit, the two-failure stop, rollback, and the approved default objective.
- [x] Add `.mt5-backtests/` to `.gitignore` without deleting existing local runs.
- [x] Re-run the three scenarios with the updated Skill and confirm decisions follow the design.
- [x] Run the skill validator and the full Python unittest suite.

### Task 4: Verify native MT5 integration and publish

**Files:**
- Test: `.mt5-backtests/` temporary probe run
- Publish: only the approved Skill, runner, tests, `.gitignore`, and design/plan documents

- [x] Compile the existing probe EA with the installed MetaEditor and run a short native Strategy Tester job using real ticks and a forward segment.
- [x] Verify report capture, parsed metrics, journal capture, history assessment, and the expected completion status.
- [x] Review the full diff and staged file list to confirm no local binaries, probe EA, account data, or machine-specific paths are included.
- [x] Commit the deliverables and push the requested repository's `main` branch.
