# MT5 EA Autopilot Design

## Intent

Publish a discoverable Codex Skill in `XQS154921/MT5-AI-Skills` that lets Codex compile, backtest, inspect evidence, edit an MQL5 Expert Advisor, and repeat a bounded improvement cycle without asking for approval at every iteration. The native MetaTrader 5 compiler and Strategy Tester remain the source of execution results.

The repository already contains an untracked draft at `mt5-ea-autopilot/`, including a standard-library Python runner. The work will review and complete that draft, preserve existing local test artifacts, and push only the Skill deliverables and directly related tests/configuration.

## Goals

- Automatically discover the installed MT5 terminal, matching data folder, and MetaEditor, with explicit path overrides for ambiguous installations.
- Compile the EA, run the native tester in Every tick based on real ticks mode by default, and retain a reproducible record for each run.
- Give Codex machine-readable metrics alongside the original report, transaction details, compiler output, and tester journals.
- Support autonomous source analysis, controlled EA edits, candidate reruns, rollback to the best validated candidate, and a finite stop condition.
- Use an in-sample and forward segment, evaluate risk and trade-count context with returns, and clearly surface missing or downgraded tick history.
- Keep testing local. Disable live trading, DLL imports, remote agents, and cloud agents in generated tester settings.
- Validate the Skill format, the runner with automated tests, and one short end-to-end run against the locally installed MT5 terminal before pushing.

## Non-goals

- Building a graphical backtest application or a replacement simulation engine.
- Installing or logging in to a broker terminal, supplying credentials, or provisioning external services.
- Running live or demo trades, changing account settings, or enabling DLL, remote-agent, or cloud execution.
- Promising a globally optimal strategy or treating any historical result as a guarantee of future performance.

## Constraints and Current Environment

- The repository is a Windows Codex Skill repository and the runner uses Python's standard library.
- The local machine has MetaEditor and an FxPro MT5 terminal at a non-standard install location. The runner's discovery command found the terminal and its data folder.
- A complete accepted backtest report is not present in the current probe artifacts. A short native test is still needed to verify the full integration.
- Historical tick availability depends on the selected broker terminal. Real-tick mode is a requested model, so the run journal and report must be checked for actual gaps or fallback behavior.
- The report's History Quality is an M1 price-history metric, not real-tick coverage. Classify coverage from recognized tester-journal evidence such as real-tick start dates, absent tick ranges, discarded ticks, and skipped bars. A 100% History Quality value alone remains unverified.
- Once the terminal, EA source, and usable broker history are available, the skill should not pause for confirmation between baseline, candidate edits, and reruns. If a required input cannot be inferred safely or a run cannot be verified, it must stop with an explicit status rather than manufacture a result.

## Approaches

1. **Instructions only.** Codex would invoke MT5 commands and interpret reports directly. This is small but leaves discovery, report capture, parsing, and artifact naming inconsistent across runs.
2. **Codex Skill plus a local runner.** The Skill guides the analysis and bounded source-edit loop. A standard-library Python script handles installation discovery, compilation, tester configuration, report capture, and structured output. This is the selected approach because it combines native MT5 execution with repeatable evidence and no extra service.
3. **MCP or hosted service.** A service would expose convenient tools but requires additional installation or account configuration and is not necessary for the local terminal workflow.

## Design

### Repository deliverables

- `mt5-ea-autopilot/SKILL.md` describes invocation, inference defaults, evidence checks, the autonomous improvement loop, rollback, and completion summary.
- `mt5-ea-autopilot/scripts/mt5_autotest.py` provides terminal discovery, native compilation and backtest execution, and stable output artifacts.
- `mt5-ea-autopilot/agents/openai.yaml` exposes concise Codex UI metadata while retaining automatic invocation.
- `mt5-ea-autopilot/tests/` covers argument validation, tester configuration, report parsing, run status, and failure handling using Python's standard library.
- `.gitignore` excludes generated `.mt5-backtests/` run artifacts so local reports and binaries do not enter the repository.

### Run and improvement behavior

1. Identify the requested or sole relevant `.mq5` EA. Read its inputs, project notes, presets, prior run records, and relevant source dependencies before choosing settings.
2. Infer the symbol, timeframe, dates, deposit, currency, leverage, and execution delay from the request and repository. Record every assumption. Use deterministic documented defaults only where inference fails.
3. Preserve the original source files and repository status, compile the baseline, and run the native tester with real ticks and a forward segment. Never describe requested model settings as proof of available tick coverage.
4. Inspect compilation success, effective run settings, run status, tester journal, report metrics, forward metrics, and deals. A missing report, missing forward report, invalid input, or log-confirmed real-tick fallback or uncovered date makes the run ineligible for an all-real-tick comparison. Keep and label the report as mixed or incomplete instead of discarding its evidence. If journal evidence is absent or unrecognized, label coverage unverified. History Quality must not be treated as tick coverage.
5. If the user gives an objective, compare candidates against that objective and its relevant risk metrics. Otherwise, preserve the existing risk model and do not raise risk limits. A default candidate is eligible only with valid reports, at least 30 forward-segment trades, positive forward net profit and profit factor above 1, positive in-sample net profit, and forward equity drawdown no greater than the baseline. Rank eligible candidates by forward net profit divided by maximum forward equity drawdown, with forward profit factor and trade count as tie-breakers. Report the 30-trade cutoff as a conservative evidence threshold, not a guarantee of statistical significance.
6. Make a small, testable candidate change, retain its source snapshot, and compare it to the incumbent using identical settings. Run at most five candidate iterations after baseline and stop after two consecutive candidates fail to improve the objective, a required run becomes unverifiable, or the budget is exhausted. Restore the best validated source when a candidate fails. Never claim a global optimum.
7. Leave the best validated source in the project and keep unique per-run artifacts. Summarize the baseline and selected candidate, source changes, settings, in-sample and forward results, trade count, drawdown, history limitations, and artifact paths.

### Evidence artifacts

Each run uses a new output directory and keeps a source SHA-256, terminal and data-folder identity, model and date range, deposit and leverage, compile status and log, tester configuration, HTML report, readable report text, parsed JSON metrics and tables, deals CSV when available, and only the journal bytes appended during each run. If MT5 performs its built-in forward segment but does not export a separate forward report, run that chronological date segment again through the native tester and record `forward_source=separate_native_test`. Failed and incomplete runs retain their status and diagnostics.

## Verification

- Run the Skill creator's quick validator against `mt5-ea-autopilot/`.
- Run the Python unit tests for parsing, validation, configuration, unique outputs, and failure statuses.
- Compile and run the small probe EA through the installed MetaEditor and native Strategy Tester with a short date interval. Confirm that the report and journal are captured and that any history limitation is visible.
- Check the staged diff to ensure generated binaries, account data, local paths, and `.mt5-backtests/` artifacts are excluded.
- Commit and push the reviewed deliverables to the requested repository after the design is approved and verification completes.

## Decisions Left to the Builder

- Keep the runner dependency-free unless a concrete test demonstrates the standard library cannot reliably handle an MT5 report case.
- Choose the smallest test layout and fixture format that covers actual runner behavior without introducing framework or UI scaffolding.
- Preserve unrelated local files and pre-existing user artifacts.
