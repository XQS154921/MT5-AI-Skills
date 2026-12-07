---
name: mt5-ea-autopilot
description: Use when compiling, backtesting, analyzing, or iteratively improving MetaTrader 5 Expert Advisors written in MQL5 with the native MT5 Strategy Tester.
metadata:
  short-description: Run and analyze MT5 EA backtests
---

# MT5 EA Autopilot

Run an end-to-end EA development loop through the native MetaTrader 5 compiler and Strategy Tester. Preserve each run's source hash, settings, compiler log, tester report, and journal so results can be reproduced and reviewed.

## Run the loop

1. Inspect the EA source, its inputs, includes, project notes, existing .set files, and prior backtest results. Infer the intended symbol, timeframe, date range, deposit, currency, and leverage from the repository or request. If a value cannot be inferred, use and record these defaults: EURUSD, M15, the most recent five complete calendar years available in the terminal, 10000 USD, and 1:100 leverage. Use real ticks and a one-quarter forward segment by default.
2. Run the discover command below. Use an explicit terminal or data-directory path only when automatic discovery is ambiguous. The runner uses the locally installed terminal and MetaEditor and needs no extra Python packages.
3. Preserve a byte-for-byte copy of every EA file you may edit and record the repository status before changing code. Compile the original EA with MetaEditor and run the baseline before editing its strategy. Use the project's existing inputs when available. The normal test command is:

~~~text
py -3 scripts/mt5_autotest.py run --ea C:\path\to\Experts\MyEA.mq5 --symbol EURUSD --period M15 --from 2021-01-01 --to 2026-01-01 --model real_ticks --forward-mode quarter --deposit 10000 --currency USD --leverage 1:100 --output-dir C:\path\to\project\artifacts\mt5-backtests\baseline
~~~

4. Read results.json, report.txt, report.htm, compile.log, and captured tester journals in the output directory. Check that the requested EA, symbol, dates, timeframe, tick model, and inputs were actually used. Use `tick_history.status` and the raw journal to identify gaps or generated-tick fallback. History Quality is an M1 history metric and does not prove real-tick coverage. If journal evidence is absent or unrecognized, treat coverage as unverified. Keep mixed or unverified reports for reference, but do not rank them as fully real-tick results.
5. Establish the user's objective before changing the EA. When no objective is given, a candidate is eligible only when reports are valid, the forward segment has at least 30 trades, forward net profit and profit factor are positive and above 1, in-sample net profit is positive, and forward equity drawdown is no greater than baseline. Rank eligible candidates by forward net profit divided by maximum forward equity drawdown, using forward profit factor and trade count as tie-breakers. Treat this as a practical screening rule, not statistical proof. Preserve the existing risk model and do not raise risk limits. Make one testable strategy change per iteration and retain a source snapshot plus report for each candidate.
6. Run at most five candidate iterations after the baseline. Keep a candidate only when its results improve the stated objective without materially degrading forward-period performance or risk. When a candidate fails to compile, cannot complete, or performs worse, restore the best snapshot by copying back only the files changed in this run. Stop early when two consecutive candidates fail to improve the objective. Never invent a successful result when MT5 did not produce a valid report.
7. Leave the best validated EA source in the working project. Summarize the baseline and best run, code changes, test settings, in-sample and forward results, drawdown, trade count, data/model limitations, and artifact paths. State clearly when the result is not an improvement or a run could not be completed.

## Runner

The runner is standard-library Python and uses MetaEditor's compile command plus the terminal's config-based Strategy Tester settings. It does not use a Python approximation of MT5 execution. If MT5 runs its configured forward segment but does not export a separate forward report, the runner executes that chronological segment again as an independent native Strategy Tester run. `forward_source` records whether the result came from MT5's forward report or a separate native run. Both `tick_history` and `forward_tick_history` must be checked before ranking a candidate.

~~~text
py -3 scripts/mt5_autotest.py discover
py -3 scripts/mt5_autotest.py run --help
~~~

Use --terminal and --data-dir when the machine has multiple MT5 installations or automatic discovery cannot pair the correct terminal with its data folder. The runner writes a unique tester configuration and report, disables live trading, and uses local test agents only. It does not enable DLL imports, remote agents, cloud agents, or account-password injection.

The native tester's real_ticks mode requests Every tick based on real ticks. Verify the Strategy Tester journal and report for the actual history available on the selected broker terminal. A configured mode alone does not prove that complete real-tick history existed.
