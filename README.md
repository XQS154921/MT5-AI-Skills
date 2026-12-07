[简体中文](README.zh-CN.md) | **English**

# MT5 AI Skills

Use Codex to compile, backtest, analyze, and iteratively improve MQL5 Expert Advisors with the native MetaTrader 5 Strategy Tester.

This repository provides the `mt5-ea-autopilot` Skill and a local Python runner. The runner invokes MetaEditor and the MT5 Strategy Tester instead of simulating trades in Python. Each run saves its settings, source hash, reports, metrics, and tester logs so Codex can analyze and review the results.

## Features

- Discovers the local MT5 terminal, MetaEditor, and data directory, with command-line overrides when needed.
- Requests `Every tick based on real ticks` by default and assesses real-tick history coverage from tester logs.
- Parses MT5 HTML reports and produces JSON metrics, readable text reports, and a deals CSV when available.
- Splits testing chronologically into in-sample and out-of-sample periods. If MT5 does not export a separate forward report, the runner executes the corresponding out-of-sample dates again through the native tester and records the report source.
- Lets Codex make a bounded number of EA changes after establishing a baseline, rerun tests, compare candidates, and restore the best version when a candidate performs worse.
- Disables live trading, DLL imports, remote agents, and cloud agents in generated tester settings.

`History Quality` describes M1 price-history quality and does not by itself prove real-tick coverage. The `tick_history.status` and `forward_tick_history.status` fields use tester-log evidence to report `verified`, `mixed`, `unverified`, or `not_real_ticks`. Compare candidates only when the evidence is sufficient and the test settings are comparable.

## Requirements

- Windows with an installed and usable MetaTrader 5 terminal and MetaEditor.
- Python 3 available through `py -3` in PowerShell.
- MQL5 Expert Advisor source (`.mq5`) and broker history for the requested symbol and date range.
- Codex to load the Skill, inspect the EA, analyze reports, and run the improvement loop.

The runner uses only the Python standard library. MT5 may fail to complete a test or may be unable to verify real-tick coverage when the broker has insufficient historical data.

## Install the Skill

Clone the repository:

```powershell
git clone https://github.com/XQS154921/MT5-AI-Skills.git
```

Copy the Skill folder into the current user's Codex Skills directory, then start a new Codex session:

```powershell
New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse ".\MT5-AI-Skills\mt5-ea-autopilot" "$HOME\.agents\skills\mt5-ea-autopilot"
```

Open the project containing the EA in Codex and make a request such as:

```text
Use mt5-ea-autopilot to inspect and backtest the EA in this project, analyze the results, and improve it within the bounded iteration limit.
```

The Skill inspects the source, input parameters, project settings, and prior results before selecting test settings. It records defaults when required information cannot be inferred. Each iteration gets a separate artifact directory.

## Check MT5 and the Runner

Run these commands from the repository root:

```powershell
py -3 .\mt5-ea-autopilot\scripts\mt5_autotest.py discover
py -3 .\mt5-ea-autopilot\scripts\mt5_autotest.py run --help
```

Example manual backtest:

```powershell
py -3 .\mt5-ea-autopilot\scripts\mt5_autotest.py run `
  --ea "C:\Projects\MyEA\MyEA.mq5" `
  --symbol EURUSD `
  --period M15 `
  --from 2021-01-01 `
  --to 2026-01-01 `
  --model real_ticks `
  --forward-mode quarter `
  --deposit 10000 `
  --currency USD `
  --leverage 1:100 `
  --output-dir "C:\Projects\MyEA\artifacts\baseline"
```

Choose dates, symbol, timeframe, account parameters, and any `.set` file to match the EA and broker. The runner does not log in to the terminal or inject account passwords. If multiple MT5 installations are present, pass `--terminal` and `--data-dir` to select the matching terminal and data directory.

## Backtest Artifacts

Each run uses a unique output directory. Main files include:

- `run.json` for run status, EA source SHA-256, settings, tick-history status, and report paths.
- `results.json` for structured metrics, in-sample and out-of-sample results, and parsed report tables.
- `report.htm` and `forward-report.htm` for the original MT5 HTML reports.
- `report.txt` and `forward-report.txt` for readable text versions of those reports.
- `deals.csv` for deal details parsed from the tester report when available.
- `compile.log` and `logs/` for compiler output and MT5 log content appended during each run.

`status: completed` means the report workflow completed. Check tick-history status, trade count, profit factor, drawdown, costs, and out-of-sample performance before drawing conclusions. Historical backtests cannot guarantee future returns.

## Development and Tests

```powershell
py -3 -m unittest discover -s .\mt5-ea-autopilot\tests -v
```

The local `.mt5-backtests/` directory is used for test artifacts and is excluded by `.gitignore`.

## Repository Layout

```text
mt5-ea-autopilot/
├── SKILL.md
├── agents/openai.yaml
├── scripts/mt5_autotest.py
└── tests/test_mt5_autotest.py
```

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
