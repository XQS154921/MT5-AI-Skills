# MT5 AI Skills

让 Codex 通过 MetaTrader 5 原生 Strategy Tester 编译、回测、分析并有限迭代修改 MQL5 Expert Advisor。

这个仓库提供 `mt5-ea-autopilot` Skill 和本地 Python runner。runner 调用 MetaEditor 与 MT5 测试器执行回测，不用 Python 模拟成交。每次运行都会保存设置、源码哈希、报告、指标和测试日志，便于 Codex 分析与复核。

## 功能

- 自动查找本机 MT5、MetaEditor 和数据目录，也支持手动指定路径。
- 默认请求 `Every tick based on real ticks`，并从测试器日志判断真实 Tick 历史覆盖状态。
- 解析 MT5 HTML 报告，输出 JSON 指标、易读文本报告和成交 CSV。
- 按时间切分样本内和样本外测试。若 MT5 没有导出单独的 forward 报告，runner 会用原生测试器再运行对应的样本外区间，并标明报告来源。
- 支持 Codex 在基线之后有限次修改 EA、复测、比较结果，并在候选表现不佳时恢复最佳版本。
- 测试配置关闭实盘交易、DLL、远程代理和云代理。

`History Quality` 表示 M1 历史数据质量，不能单独证明真实 Tick 覆盖。结果中的 `tick_history.status` 和 `forward_tick_history.status` 会依据测试器日志标为 `verified`、`mixed`、`unverified` 或 `not_real_ticks`。只有证据充分且测试设置可比时，才应比较候选结果。

## 环境要求

- Windows 电脑上已安装并能启动的 MetaTrader 5 终端和 MetaEditor。
- Python 3，可从命令行通过 `py -3` 调用。
- MQL5 EA 源码 `.mq5`。需要使用与目标经纪商相符的交易品种名称和可用历史数据。
- Codex，用于加载 Skill、检查 EA、分析报告和执行迭代。

runner 不需要额外安装 Python 套件。没有可用的经纪商历史数据时，MT5 可能无法完成回测或无法验证真实 Tick 覆盖。

## 安装 Skill

克隆仓库：

```powershell
git clone https://github.com/XQS154921/MT5-AI-Skills.git
```

将 Skill 文件夹复制到当前用户的 Codex Skills 目录，然后启动新的 Codex 会话：

```powershell
New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse ".\MT5-AI-Skills\mt5-ea-autopilot" "$HOME\.agents\skills\mt5-ea-autopilot"
```

在 Codex 中打开包含 EA 的项目，并提出类似请求：

```text
使用 mt5-ea-autopilot 检查并回测这个项目中的 EA，分析结果后在限定迭代范围内改进它。
```

Skill 会先检查源码、输入参数、项目已有设置和历史结果，再确定回测配置。信息不足时会记录采用的默认值。每轮迭代都保留独立的结果目录。

## 检查 MT5 与运行器

在仓库根目录运行：

```powershell
py -3 .\mt5-ea-autopilot\scripts\mt5_autotest.py discover
py -3 .\mt5-ea-autopilot\scripts\mt5_autotest.py run --help
```

手动运行一次回测的示例：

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

日期、交易品种、周期、账户参数和 `.set` 文件应与实际 EA 及经纪商设置相符。runner 不会登录终端或注入账户密码。若本机有多个 MT5 安装，可以使用 `--terminal` 和 `--data-dir` 指定对应终端及数据目录。

## 回测产物

每次运行使用独立输出目录，主要文件包括：

- `run.json`：运行状态、EA 源码 SHA-256、测试设置、Tick 状态及报告路径。
- `results.json`：结构化指标、样本内与样本外指标、解析后的报告表格。
- `report.htm` 和 `forward-report.htm`：MT5 原始 HTML 报告。
- `report.txt` 和 `forward-report.txt`：便于查看的文本报告。
- `deals.csv`：测试报告中可解析到的成交明细。
- `compile.log` 和 `logs/`：编译器输出及本次运行新增的 MT5 日志内容。

`status` 为 `completed` 只表示报告流程完成。分析结果时仍需检查 Tick 状态、交易笔数、利润因子、回撤、成本和样本外表现。短期历史回测不能保证未来收益。

## 开发与测试

```powershell
py -3 -m unittest discover -s .\mt5-ea-autopilot\tests -v
```

仓库中的 `.mt5-backtests/` 用于本机测试产物，已加入 `.gitignore`。

## 目录结构

```text
mt5-ea-autopilot/
├── SKILL.md
├── agents/openai.yaml
├── scripts/mt5_autotest.py
└── tests/test_mt5_autotest.py
```

## License

本项目采用 MIT License，详见 [LICENSE](LICENSE)。

---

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
