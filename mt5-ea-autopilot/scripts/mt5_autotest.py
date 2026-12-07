#!/usr/bin/env python3
"""Compile an MQL5 EA and run it in the native MetaTrader 5 Strategy Tester."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta


MODELS = {
    "real_ticks": 4,
    "every_tick": 0,
    "m1_ohlc": 1,
    "open_prices": 2,
    "math": 3,
}
PERIODS = {
    "M1", "M2", "M3", "M4", "M5", "M6", "M10", "M12", "M15", "M20",
    "M30", "H1", "H2", "H3", "H4", "H6", "H8", "H12", "D1", "W1", "MN1",
}
FORWARD_MODES = {"none": 0, "half": 1, "third": 2, "quarter": 3}
RUN_ROOT_NAME = "CodexRuns"
METRIC_ALIASES = {
    "total_net_profit": {"totalnetprofit", "总净盈利"},
    "profit_factor": {"profitfactor", "盈利因子"},
    "relative_equity_drawdown": {"relativeequitydrawdown", "相对净值亏损"},
    "maximum_equity_drawdown": {"maximumequitydrawdown", "最大净值亏损"},
    "total_trades": {"totaltrades", "交易总计"},
    "total_deals": {"totaldeals", "总成交"},
    "history_quality": {"historyquality", "质量历史"},
}


class ReportParser(HTMLParser):
    """Collect HTML report tables without third-party parsers."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self._table = None
        self._table_depth = 0
        self._row = None
        self._cell = None
        self._cell_text = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "table":
            if self._table_depth == 0:
                self._table = []
            self._table_depth += 1
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = tag
            self._cell_text = []
        elif tag == "br" and self._cell is not None:
            self._cell_text.append(" ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell_text).split()))
            self._cell = None
            self._cell_text = []
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table_depth:
            self._table_depth -= 1
            if self._table_depth == 0:
                if self._table:
                    self.tables.append(self._table)
                self._table = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell_text.append(data)


def _normal_path(path):
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def _terminal_from_path(path):
    path = Path(path).expanduser()
    if path.is_dir():
        path = path / "terminal64.exe"
    return path.resolve() if path.is_file() else None


def _registry_terminal_paths():
    if os.name != "nt":
        return []
    try:
        import winreg
    except ImportError:
        return []

    candidates = []
    uninstall_roots = (
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
    )
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for root in uninstall_roots:
            try:
                with winreg.OpenKey(hive, root) as key:
                    count = winreg.QueryInfoKey(key)[0]
                    for index in range(count):
                        try:
                            subkey_name = winreg.EnumKey(key, index)
                            with winreg.OpenKey(key, subkey_name) as item:
                                display_name = winreg.QueryValueEx(item, "DisplayName")[0]
                                if not re.search(r"\b(?:mt\s*5|metatrader\s*5)\b", display_name, re.IGNORECASE):
                                    continue
                                install_dir = winreg.QueryValueEx(item, "InstallLocation")[0]
                                terminal = _terminal_from_path(install_dir)
                                if terminal:
                                    candidates.append(terminal)
                        except OSError:
                            continue
            except OSError:
                continue
    return candidates


def _terminal_candidates():
    candidates = []
    for env_name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(env_name)
        if not base:
            continue
        root = Path(base)
        if env_name == "LOCALAPPDATA":
            root = root / "Programs"
        try:
            for folder in root.iterdir():
                if folder.is_dir() and "metatrader" in folder.name.lower():
                    terminal = _terminal_from_path(folder)
                    if terminal:
                        candidates.append(terminal)
        except OSError:
            pass

    path_terminal = shutil.which("terminal64.exe")
    if path_terminal:
        terminal = _terminal_from_path(path_terminal)
        if terminal:
            candidates.append(terminal)
    candidates.extend(_registry_terminal_paths())

    unique = {}
    for terminal in candidates:
        unique[_normal_path(terminal)] = terminal
    return sorted(unique.values(), key=lambda item: str(item).lower())


def _matching_data_dir(terminal):
    roaming = os.environ.get("APPDATA")
    if roaming:
        root = Path(roaming) / "MetaQuotes" / "Terminal"
        try:
            for candidate in root.iterdir():
                origin = candidate / "origin.txt"
                if not origin.is_file():
                    continue
                try:
                    origin_text = _read_text(origin).strip()
                except OSError:
                    continue
                if origin_text and _normal_path(origin_text) == _normal_path(terminal.parent):
                    if (candidate / "MQL5").is_dir():
                        return candidate.resolve()
        except OSError:
            pass

    if (terminal.parent / "MQL5").is_dir():
        return terminal.parent.resolve()
    return None


def discover(terminal_arg=None, data_dir_arg=None):
    if terminal_arg:
        terminal = _terminal_from_path(terminal_arg)
    else:
        candidates = _terminal_candidates()
        terminal = candidates[0] if len(candidates) == 1 else None

    data_dir = None
    metaeditor = None
    if terminal:
        metaeditor = terminal.parent / "metaeditor64.exe"
        data_dir = Path(data_dir_arg).expanduser().resolve() if data_dir_arg else _matching_data_dir(terminal)
    return {
        "platform": sys.platform,
        "found": bool(terminal and metaeditor.is_file() and data_dir and (data_dir / "MQL5").is_dir()),
        "terminal": str(terminal) if terminal else None,
        "metaeditor": str(metaeditor) if metaeditor and metaeditor.is_file() else None,
        "data_dir": str(data_dir) if data_dir else None,
        "candidates": [str(item) for item in _terminal_candidates()] if not terminal_arg else [],
    }


def _parse_date(value, option_name):
    for fmt in ("%Y-%m-%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError("{} must use YYYY-MM-DD or YYYY.MM.DD".format(option_name))


def _read_text(path):
    raw = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return raw.decode(encoding)
        except (UnicodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _hidden_process_options():
    if os.name != "nt":
        return {}
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    return {"startupinfo": startup}


def _compile_ea(metaeditor, ea_source, mql5_dir, output_dir, timeout):
    log_path = ea_source.with_suffix(".log")
    original_log = log_path.read_bytes() if log_path.exists() else None
    binary_path = ea_source.with_suffix(".ex5")
    original_binary = output_dir / "original-compiled-ea.ex5"
    had_original_binary = binary_path.is_file()
    if had_original_binary:
        shutil.copy2(binary_path, original_binary)
    command = [
        str(metaeditor),
        "/compile:{}".format(ea_source),
        "/include:{}".format(mql5_dir),
        "/log",
    ]
    start = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            cwd=str(metaeditor.parent),
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
            **_hidden_process_options()
        )
        compiler_log = _read_text(log_path) if log_path.is_file() else ""
        stdout = (completed.stdout or "") + (completed.stderr or "")
        log_text = compiler_log or stdout
        (output_dir / "compile.log").write_text(log_text, encoding="utf-8")
        errors = re.search(r"\b(\d+)\s+errors?\b", log_text, re.IGNORECASE)
        binary_exists = binary_path.is_file()
        has_errors = bool(errors and int(errors.group(1)) > 0)
        reports_success = bool(re.search(r"\b0\s+errors?\b", log_text, re.IGNORECASE))
        if has_errors or not binary_exists or not reports_success:
            raise RuntimeError(
                "MetaEditor compilation was not confirmed successful (process exit {}). Review {}".format(
                    completed.returncode, output_dir / "compile.log"
                )
            )
        staged_binary = output_dir / "compiled-ea.ex5"
        shutil.copy2(binary_path, staged_binary)
        return staged_binary, time.monotonic() - start, completed.returncode
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("MetaEditor compilation timed out after {} seconds".format(timeout)) from exc
    finally:
        if original_log is None:
            try:
                log_path.unlink()
            except OSError:
                pass
        else:
            log_path.write_bytes(original_log)
        if had_original_binary:
            shutil.copy2(original_binary, binary_path)
            original_binary.unlink()
        else:
            try:
                binary_path.unlink()
            except OSError:
                pass


def _html_tables(report_path):
    parser = ReportParser()
    parser.feed(_read_text(report_path))
    return parser.tables


def _table_text(tables):
    lines = []
    for table_index, table in enumerate(tables, start=1):
        lines.append("Table {}".format(table_index))
        for row in table:
            lines.append(" | ".join(row))
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _summary_metrics(tables):
    metrics = {}
    for table in tables:
        for row in table:
            for index in range(0, len(row) - 1, 2):
                label = html.unescape(row[index]).strip().rstrip(":")
                value = row[index + 1].strip()
                if label and value:
                    metrics[label] = value
    return metrics


def _canonical_metrics(metrics):
    normalized = {}
    for label, value in metrics.items():
        key = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", label.lower())
        for canonical_name, aliases in METRIC_ALIASES.items():
            if key in aliases:
                normalized[canonical_name] = value
                break
    return normalized


def assess_tick_history(model, metrics, log_text, from_date, to_date):
    """Assess real-tick evidence from tester logs, not the report quality percentage."""
    normalized_metrics = _canonical_metrics(metrics)
    history_quality = normalized_metrics.get("history_quality")
    reasons = []
    if model != "real_ticks":
        return {
            "status": "not_real_ticks",
            "history_quality": history_quality,
            "reasons": ["The configured tick model was {}.".format(model)],
        }

    lowered_log = log_text.lower()
    fallback_markers = (
        "every tick generation used",
        "tick data absent",
        "ticks absent",
        "ticks discarded",
        "bars skipped",
    )
    matched_fallback = [marker for marker in fallback_markers if marker in lowered_log]
    if "every tick generation used" in lowered_log or "tick data absent" in lowered_log or "ticks absent" in lowered_log:
        reasons.extend("Tester log contains fallback evidence: {}.".format(marker) for marker in matched_fallback)
        status = "mixed"
    elif re.search(r"\b[1-9]\d*\s+ticks?\s+discarded\b", lowered_log):
        reasons.append("Tester log reports discarded real ticks.")
        status = "mixed"
    elif re.search(r"\b[1-9]\d*\s+bars?\s+skipped\b", lowered_log):
        reasons.append("Tester log reports skipped bars.")
        status = "mixed"
    else:
        start_match = re.search(
            r"real ticks begin from\s+(\d{4})[.\-/](\d{2})[.\-/](\d{2})",
            log_text,
            re.IGNORECASE,
        )
        sync_match = re.search(
            r"history ticks synchronized from\s+(\d{4})[.\-/](\d{2})[.\-/](\d{2})"
            r"\s+to\s+(\d{4})[.\-/](\d{2})[.\-/](\d{2})",
            log_text,
            re.IGNORECASE,
        )
        has_generation = "generating based on real ticks" in lowered_log
        if start_match and sync_match and has_generation:
            tick_start = "{}-{}-{}".format(*start_match.groups())
            sync_start = "{}-{}-{}".format(*sync_match.groups()[:3])
            sync_end = "{}-{}-{}".format(*sync_match.groups()[3:])
            last_requested_day = (datetime.fromisoformat(to_date) - timedelta(days=1)).date().isoformat()
            if tick_start > from_date or sync_start > from_date or sync_end < last_requested_day:
                status = "mixed"
                reasons.append(
                    "Synchronized real-tick range {} through {} does not cover requested interval {} through {}."
                    .format(sync_start, sync_end, from_date, last_requested_day)
                )
            else:
                status = "verified"
                reasons.append(
                    "Tester log confirms real-tick generation and synchronized tick history from {} through {}."
                    .format(sync_start, sync_end)
                )
        else:
            status = "unverified"
            reasons.append("Tester log does not contain enough recognized real-tick coverage evidence.")

    if not history_quality:
        reasons.append("The report does not contain a recognized history-quality metric.")
    else:
        reasons.append("Reported history quality is {}, and does not establish real-tick coverage.".format(history_quality))
    return {"status": status, "history_quality": history_quality, "reasons": reasons}


def _captured_log_text(saved_logs):
    contents = []
    for item in saved_logs:
        try:
            contents.append(_read_text(Path(item["copy"])))
        except OSError:
            continue
    return "\n".join(contents)


def _create_output_dir(output_dir):
    if output_dir.exists():
        raise RuntimeError("Output directory already exists; choose a new path: {}".format(output_dir))
    output_dir.mkdir(parents=True)


def _write_deals_csv(tables, output_path):
    wanted = {
        "time": {"time", "时间"},
        "deal": {"deal", "成交"},
        "symbol": {"symbol", "交易品种"},
        "type": {"type", "类型"},
        "direction": {"direction", "方向", "趋势"},
        "volume": {"volume", "交易量"},
        "price": {"price", "价位"},
        "order": {"order", "订单"},
    }
    for table in tables:
        for row_index, row in enumerate(table):
            headers = [cell.strip() for cell in row]
            normalized = {re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", header.lower()) for header in headers}
            if sum(bool(normalized & aliases) for aliases in wanted.values()) < 5:
                continue
            with output_path.open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(headers)
                writer.writerows(table[row_index + 1:])
            return True
    return False


def _log_roots(data_dir):
    roots = [data_dir / "Logs", data_dir / "Tester"]
    roaming = os.environ.get("APPDATA")
    if roaming:
        roots.append(Path(roaming) / "MetaQuotes" / "Tester" / data_dir.name)
    return roots


def _snapshot_log_offsets(data_dir):
    offsets = {}
    for root in _log_roots(data_dir):
        if not root.is_dir():
            continue
        try:
            for item in root.rglob("*.log"):
                try:
                    offsets[_normal_path(item)] = item.stat().st_size
                except OSError:
                    continue
        except OSError:
            continue
    return offsets


def _snapshot_logs(data_dir, output_dir, previous_offsets, phase="main"):
    candidates = []
    for root in _log_roots(data_dir):
        if not root.is_dir():
            continue
        try:
            for item in root.rglob("*.log"):
                try:
                    current_size = item.stat().st_size
                    previous_size = previous_offsets.get(_normal_path(item), 0)
                    if current_size > previous_size or current_size < previous_size:
                        candidates.append((item, previous_size if current_size > previous_size else 0))
                except OSError:
                    continue
        except OSError:
            continue

    candidates.sort(key=lambda item: item[0].stat().st_mtime, reverse=True)
    saved = []
    logs_dir = output_dir / "logs"
    for index, (source, offset) in enumerate(candidates[:20], start=1):
        destination = logs_dir / "{}-{:02d}-{}".format(phase, index, source.name)
        try:
            logs_dir.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes()[offset:])
            saved.append({"source": str(source), "copy": str(destination)})
        except OSError:
            continue
    return saved


def _write_ini(path, values):
    lines = ["[Experts]", "AllowLiveTrading=0", "AllowDllImport=0", "Enabled=1", "", "[Tester]"]
    lines.extend("{}={}".format(key, value) for key, value in values.items())
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-16")


def _forward_start_date(from_date, to_date, forward_mode):
    divisors = {"half": 2, "third": 3, "quarter": 4}
    if forward_mode not in divisors:
        raise ValueError("A separate forward segment requires half, third, or quarter mode")
    start = datetime.fromisoformat(from_date)
    end = datetime.fromisoformat(to_date)
    total_days = (end - start).days
    forward_days = (total_days + divisors[forward_mode] - 1) // divisors[forward_mode]
    return (end - timedelta(days=forward_days)).date().isoformat()


def _run_separate_forward(terminal, data_dir, output_dir, run_id, args, ini_values, from_date, to_date):
    forward_start = _forward_start_date(from_date, to_date, args.forward_mode)
    forward_report_rel = "{}\\{}-forward.htm".format(RUN_ROOT_NAME, run_id)
    forward_values = dict(ini_values)
    forward_values.update({
        "FromDate": datetime.fromisoformat(forward_start).strftime("%Y.%m.%d"),
        "ToDate": datetime.fromisoformat(to_date).strftime("%Y.%m.%d"),
        "ForwardMode": FORWARD_MODES["none"],
        "Report": forward_report_rel,
    })
    config_path = output_dir / "forward-tester.ini"
    _write_ini(config_path, forward_values)
    offsets = _snapshot_log_offsets(data_dir)
    started_at = time.time()
    try:
        return_code = _run_terminal(terminal, config_path, output_dir, args.timeout)
    except RuntimeError as exc:
        logs = _snapshot_logs(data_dir, output_dir, offsets, phase="forward")
        return {"status": "failed", "error": str(exc), "captured_logs": logs}

    report_path = None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        report_path = _find_report(data_dir, terminal.parent, forward_report_rel, started_at)
        if report_path:
            break
        time.sleep(1)
    logs = _snapshot_logs(data_dir, output_dir, offsets, phase="forward")
    if not report_path:
        return {
            "status": "failed",
            "error": "MT5 did not produce a report for the independent forward segment.",
            "captured_logs": logs,
            "terminal_return_code": return_code,
            "from": forward_start,
            "to": to_date,
        }

    saved_report = output_dir / "forward-report.htm"
    shutil.copy2(report_path, saved_report)
    tables = _html_tables(saved_report)
    metrics = _summary_metrics(tables)
    (output_dir / "forward-report.txt").write_text(_table_text(tables), encoding="utf-8")
    tick_history = assess_tick_history(
        args.model, metrics, _captured_log_text(logs), forward_start, to_date
    )
    return {
        "status": "completed" if tables and metrics else "failed",
        "source": "separate_native_test",
        "from": forward_start,
        "to": to_date,
        "report": str(report_path),
        "saved_report": str(saved_report),
        "metrics": metrics,
        "canonical_metrics": _canonical_metrics(metrics),
        "tables": tables,
        "tick_history": tick_history,
        "captured_logs": logs,
        "terminal_return_code": return_code,
    }


def _find_report(data_dir, terminal_dir, report_rel, started_at, forward=False):
    report_name = Path(report_rel)
    if forward:
        report_name = report_name.with_name(report_name.stem + ".forward" + report_name.suffix)
    candidates = []
    for root in (data_dir, terminal_dir):
        candidate = root / report_name
        try:
            if candidate.is_file() and candidate.stat().st_mtime >= started_at - 2:
                candidates.append(candidate)
        except OSError:
            continue
    if not candidates:
        return None
    return max(candidates, key=lambda item: item.stat().st_mtime)


def _run_terminal(terminal, config_path, output_dir, timeout):
    command = [str(terminal), "/config:{}".format(os.path.abspath(os.fspath(config_path)))]
    process = subprocess.Popen(
        command,
        cwd=str(terminal.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **_hidden_process_options()
    )
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
        raise RuntimeError(
            "MetaTrader did not finish within {} seconds; the runner stopped its terminal process. "
            "Review the tester journal in {}.".format(timeout, output_dir)
        ) from exc


def _validate_run_args(args):
    ea_source = Path(args.ea).expanduser().resolve()
    if not ea_source.is_file() or ea_source.suffix.lower() != ".mq5":
        raise ValueError("--ea must point to an existing .mq5 source file")
    if args.period not in PERIODS:
        raise ValueError("Unsupported MT5 period: {}".format(args.period))
    if not re.fullmatch(r"[A-Za-z0-9._-]+", args.symbol):
        raise ValueError("--symbol may contain only letters, digits, dot, underscore, and hyphen")
    from_date = _parse_date(args.from_date, "--from")
    to_date = _parse_date(args.to_date, "--to")
    if from_date >= to_date:
        raise ValueError("--from must be earlier than --to")
    if args.deposit <= 0:
        raise ValueError("--deposit must be greater than zero")
    if not re.fullmatch(r"[A-Z]{3}", args.currency.upper()):
        raise ValueError("--currency must be a three-letter code")
    if not re.fullmatch(r"1:[1-9]\d*", args.leverage):
        raise ValueError("--leverage must use the form 1:100")
    if args.execution_delay < -1 or args.execution_delay > 600000:
        raise ValueError("--execution-delay must be -1 or between 0 and 600000 milliseconds")
    if args.set_file:
        set_file = Path(args.set_file).expanduser().resolve()
        if not set_file.is_file() or set_file.suffix.lower() != ".set":
            raise ValueError("--set must point to an existing .set file")
    if args.timeout < 1 or args.compile_timeout < 1:
        raise ValueError("Timeouts must be positive integers")
    return ea_source, from_date, to_date


def run_backtest(args):
    if os.name != "nt":
        raise RuntimeError("The native MT5 command-line runner requires Windows.")
    ea_source, from_date, to_date = _validate_run_args(args)
    found = discover(args.terminal, args.data_dir)
    if not found["terminal"] or not found["metaeditor"]:
        raise RuntimeError("MT5 terminal or MetaEditor was not found. Run discover and set --terminal if needed.")
    if not found["data_dir"]:
        raise RuntimeError("Could not match the terminal to an MT5 data folder. Set --data-dir explicitly.")

    terminal = Path(found["terminal"])
    metaeditor = Path(found["metaeditor"])
    data_dir = Path(found["data_dir"])
    mql5_dir = data_dir / "MQL5"
    experts_dir = mql5_dir / "Experts"
    if not experts_dir.is_dir():
        raise RuntimeError("The selected data directory has no MQL5\\Experts folder: {}".format(data_dir))

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    output_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else Path.cwd() / ".mt5-backtests" / run_id
    _create_output_dir(output_dir)

    source_hash = hashlib.sha256(ea_source.read_bytes()).hexdigest()
    manifest = {
        "run_id": run_id,
        "status": "preparing",
        "created_at_local": datetime.now().astimezone().isoformat(),
        "ea_source": str(ea_source),
        "ea_sha256": source_hash,
        "terminal": str(terminal),
        "metaeditor": str(metaeditor),
        "data_dir": str(data_dir),
        "symbol": args.symbol,
        "period": args.period,
        "from": from_date.isoformat(),
        "to": to_date.isoformat(),
        "model": args.model,
        "model_id": MODELS[args.model],
        "forward_mode": args.forward_mode,
        "deposit": args.deposit,
        "currency": args.currency.upper(),
        "leverage": args.leverage,
        "execution_delay_ms": args.execution_delay,
        "data_agents": {"local": True, "remote": False, "cloud": False},
        "live_trading": False,
        "dll_import": False,
    }
    (output_dir / "run.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    try:
        binary, compile_seconds, compile_return_code = _compile_ea(
            metaeditor, ea_source, mql5_dir, output_dir, args.compile_timeout
        )
    except RuntimeError as exc:
        manifest["status"] = "failed_compile"
        manifest["error"] = str(exc)
        (output_dir / "run.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        raise
    staged_expert_dir = experts_dir / RUN_ROOT_NAME / run_id
    staged_expert_dir.mkdir(parents=True, exist_ok=False)
    staged_binary = staged_expert_dir / binary.name
    shutil.copy2(binary, staged_binary)

    expert_parameter_name = None
    if args.set_file:
        set_file = Path(args.set_file).expanduser().resolve()
        tester_profiles = terminal.parent / "MQL5" / "Profiles" / "Tester"
        tester_profiles.mkdir(parents=True, exist_ok=True)
        copied_set = tester_profiles / "Codex-{}.set".format(run_id)
        shutil.copy2(set_file, copied_set)
        expert_parameter_name = copied_set.name
        shutil.copy2(set_file, output_dir / "inputs.set")

    report_rel = "{}\\{}.htm".format(RUN_ROOT_NAME, run_id)
    for root in (data_dir, terminal.parent):
        try:
            (root / RUN_ROOT_NAME).mkdir(parents=True, exist_ok=True)
        except OSError:
            continue

    ini_values = {
        "Expert": "{}\\{}\\{}".format(RUN_ROOT_NAME, run_id, binary.stem),
        "Symbol": args.symbol,
        "Period": args.period,
        "Model": MODELS[args.model],
        "ExecutionMode": args.execution_delay,
        "Optimization": 0,
        "FromDate": from_date.strftime("%Y.%m.%d"),
        "ToDate": to_date.strftime("%Y.%m.%d"),
        "ForwardMode": FORWARD_MODES[args.forward_mode],
        "Deposit": args.deposit,
        "Currency": args.currency.upper(),
        "Leverage": args.leverage,
        "Report": report_rel,
        "ReplaceReport": 1,
        "ShutdownTerminal": 1,
        "UseLocal": 1,
        "UseRemote": 0,
        "UseCloud": 0,
        "Visual": 0,
    }
    if expert_parameter_name:
        ini_values["ExpertParameters"] = expert_parameter_name
    config_path = output_dir / "tester.ini"
    _write_ini(config_path, ini_values)
    manifest["status"] = "running"
    manifest["compile_seconds"] = round(compile_seconds, 3)
    manifest["compile_return_code"] = compile_return_code
    manifest["staged_expert"] = str(staged_binary)
    manifest["config"] = str(config_path)
    (output_dir / "run.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    log_offsets = _snapshot_log_offsets(data_dir)
    started_at = time.time()
    try:
        return_code = _run_terminal(terminal, config_path, output_dir, args.timeout)
    except RuntimeError as exc:
        saved_logs = _snapshot_logs(data_dir, output_dir, log_offsets)
        manifest["status"] = "failed_terminal_run"
        manifest["error"] = str(exc)
        manifest["captured_logs"] = saved_logs
        (output_dir / "run.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        raise
    report_path = None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        report_path = _find_report(data_dir, terminal.parent, report_rel, started_at)
        if report_path:
            break
        time.sleep(1)
    saved_logs = _snapshot_logs(data_dir, output_dir, log_offsets)
    if not report_path:
        manifest["status"] = "failed_no_report"
        manifest["terminal_return_code"] = return_code
        manifest["captured_logs"] = saved_logs
        (output_dir / "run.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        raise RuntimeError(
            "MT5 exited without producing a tester report. Review tester.ini and captured logs in {}".format(output_dir)
        )

    saved_report = output_dir / "report.htm"
    shutil.copy2(report_path, saved_report)
    tables = _html_tables(saved_report)
    metrics = _summary_metrics(tables)
    (output_dir / "report.txt").write_text(_table_text(tables), encoding="utf-8")
    has_deals_table = _write_deals_csv(tables, output_dir / "deals.csv")
    if not tables or not metrics:
        tick_history = assess_tick_history(
            args.model, metrics, _captured_log_text(saved_logs), from_date.isoformat(), to_date.isoformat()
        )
        manifest.update({
            "status": "failed_unparseable_report",
            "terminal_return_code": return_code,
            "actual_report": str(report_path),
            "saved_report": str(saved_report),
            "captured_logs": saved_logs,
            "tables_parsed": len(tables),
            "tick_history": tick_history,
        })
        (output_dir / "run.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        (output_dir / "results.json").write_text(json.dumps({"run": manifest, "tables": tables}, indent=2, ensure_ascii=False), encoding="utf-8")
        raise RuntimeError("MT5 produced an HTML file that could not be parsed as a tester report. Review {}".format(saved_report))

    forward_report_path = None
    forward_source = None
    forward_run = None
    forward_metrics = {}
    forward_tables = []
    forward_tick_history = None
    if args.forward_mode != "none":
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            forward_report_path = _find_report(data_dir, terminal.parent, report_rel, started_at, forward=True)
            if forward_report_path:
                break
            time.sleep(1)
        if forward_report_path:
            forward_source = "mt5_forward_report"
            saved_forward_report = output_dir / "forward-report.htm"
            shutil.copy2(forward_report_path, saved_forward_report)
            forward_tables = _html_tables(saved_forward_report)
            forward_metrics = _summary_metrics(forward_tables)
            (output_dir / "forward-report.txt").write_text(_table_text(forward_tables), encoding="utf-8")
            forward_tick_history = assess_tick_history(
                args.model, forward_metrics, _captured_log_text(saved_logs),
                _forward_start_date(from_date.isoformat(), to_date.isoformat(), args.forward_mode),
                to_date.isoformat(),
            )
        else:
            forward_run = _run_separate_forward(
                terminal, data_dir, output_dir, run_id, args, ini_values,
                from_date.isoformat(), to_date.isoformat(),
            )
            saved_logs.extend(forward_run.get("captured_logs", []))
            forward_source = forward_run.get("source")
            forward_report_path = Path(forward_run["report"]) if forward_run.get("report") else None
            forward_metrics = forward_run.get("metrics", {})
            forward_tables = forward_run.get("tables", [])
            forward_tick_history = forward_run.get("tick_history")

    status = "completed"
    if args.forward_mode != "none" and (not forward_tables or not forward_metrics):
        status = "incomplete_missing_forward_report"
    if forward_run and forward_run.get("status") != "completed":
        status = "incomplete_forward_run"
    canonical_metrics = _canonical_metrics(metrics)
    canonical_forward_metrics = _canonical_metrics(forward_metrics)
    tick_history = assess_tick_history(
        args.model, metrics, _captured_log_text(saved_logs), from_date.isoformat(), to_date.isoformat()
    )
    manifest.update({
        "status": status,
        "terminal_return_code": return_code,
        "actual_report": str(report_path),
        "saved_report": str(saved_report),
        "actual_forward_report": str(forward_report_path) if forward_report_path else None,
        "saved_forward_report": str(output_dir / "forward-report.htm") if forward_tables else None,
        "forward_source": forward_source,
        "forward_run": forward_run,
        "captured_logs": saved_logs,
        "metrics": metrics,
        "canonical_metrics": canonical_metrics,
        "forward_metrics": forward_metrics,
        "canonical_forward_metrics": canonical_forward_metrics,
        "tick_history": tick_history,
        "forward_tick_history": forward_tick_history,
        "tables_parsed": len(tables),
        "forward_tables_parsed": len(forward_tables),
        "deals_csv_created": has_deals_table,
    })
    (output_dir / "results.json").write_text(json.dumps({
        "run": manifest,
        "metrics": metrics,
        "canonical_metrics": canonical_metrics,
        "forward_metrics": forward_metrics,
        "canonical_forward_metrics": canonical_forward_metrics,
        "tick_history": tick_history,
        "forward_tick_history": forward_tick_history,
        "tables": tables,
        "forward_tables": forward_tables,
        "captured_logs": saved_logs,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    (output_dir / "run.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "status": manifest["status"],
        "output_dir": str(output_dir),
        "report": str(saved_report),
        "results": str(output_dir / "results.json"),
        "forward_report": str(output_dir / "forward-report.htm") if forward_report_path else None,
        "deals_csv": str(output_dir / "deals.csv") if has_deals_table else None,
    }, indent=2, ensure_ascii=False))
    if status != "completed":
        raise RuntimeError("The main report was saved, but the configured forward report is missing or unreadable. Review {}".format(output_dir))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Compile an MQL5 EA and run the native MT5 Strategy Tester.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    discover_parser = subparsers.add_parser("discover", help="Find MT5 terminal, MetaEditor, and data folder.")
    discover_parser.add_argument("--terminal", help="Terminal executable or installation directory.")
    discover_parser.add_argument("--data-dir", help="Explicit MT5 data folder.")

    run_parser = subparsers.add_parser("run", help="Compile an EA, run one backtest, and parse the report.")
    run_parser.add_argument("--ea", required=True, help="Path to the main .mq5 source file.")
    run_parser.add_argument("--symbol", required=True, help="Broker symbol name, such as EURUSD.a.")
    run_parser.add_argument("--period", required=True, choices=sorted(PERIODS))
    run_parser.add_argument("--from", dest="from_date", required=True, help="Start date, YYYY-MM-DD.")
    run_parser.add_argument("--to", dest="to_date", required=True, help="End date, YYYY-MM-DD.")
    run_parser.add_argument("--model", choices=sorted(MODELS), default="real_ticks")
    run_parser.add_argument("--forward-mode", choices=sorted(FORWARD_MODES), default="quarter")
    run_parser.add_argument("--deposit", type=float, default=10000)
    run_parser.add_argument("--currency", default="USD")
    run_parser.add_argument("--leverage", default="1:100")
    run_parser.add_argument("--execution-delay", type=int, default=0, help="Milliseconds, or -1 for randomized delay.")
    run_parser.add_argument("--set", dest="set_file", help="Optional EA .set input file.")
    run_parser.add_argument("--terminal", help="Terminal executable or installation directory.")
    run_parser.add_argument("--data-dir", help="Explicit MT5 data folder.")
    run_parser.add_argument("--output-dir", help="New, unique run artifact directory.")
    run_parser.add_argument("--timeout", type=int, default=3600, help="Backtest timeout in seconds.")
    run_parser.add_argument("--compile-timeout", type=int, default=180, help="MetaEditor compile timeout in seconds.")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "discover":
            result = discover(args.terminal, args.data_dir)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0 if result["found"] else 1
        return run_backtest(args)
    except (OSError, RuntimeError, ValueError) as exc:
        print("mt5_autotest: {}".format(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
