import importlib.util
from pathlib import Path
import tempfile
import unittest


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "mt5_autotest.py"
SPEC = importlib.util.spec_from_file_location("mt5_autotest", SCRIPT_PATH)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class TickHistoryAssessmentTests(unittest.TestCase):
    def assess(self, metrics=None, log_text="", model="real_ticks"):
        return runner.assess_tick_history(
            model, metrics or {}, log_text, "2025-01-01", "2025-01-31"
        )

    def test_real_tick_fallback_log_is_mixed_even_with_full_history_quality(self):
        result = self.assess(
            {"history_quality": "100%"},
            "Every tick generation used\nEURUSD: real ticks begin from 2025.01.10",
        )

        self.assertEqual("mixed", result["status"])
        self.assertEqual("100%", result["history_quality"])
        self.assertTrue(result["reasons"])

    def test_clean_real_ticks_require_log_evidence(self):
        result = self.assess(
            {"history_quality": "100%"},
            "EURUSD,M15: generating based on real ticks\n"
            "EURUSD: history ticks synchronized from 2025.01.01 to 2025.01.30\n"
            "EURUSD: real ticks begin from 2025.01.01 00:00:00",
        )

        self.assertEqual("verified", result["status"])

    def test_short_synchronized_range_is_mixed(self):
        result = self.assess(
            {},
            "EURUSD,M15: generating based on real ticks\n"
            "EURUSD: history ticks synchronized from 2025.01.03 to 2025.01.30\n"
            "EURUSD: real ticks begin from 2025.01.03 00:00:00",
        )

        self.assertEqual("mixed", result["status"])

    def test_unrecognized_log_is_unverified_even_with_full_quality(self):
        result = self.assess({"history_quality": "100%"}, "Tester finished")

        self.assertEqual("unverified", result["status"])

    def test_quality_percentage_is_not_used_as_tick_coverage(self):
        result = self.assess({"history_quality": "61%"}, "Tester finished")

        self.assertEqual("unverified", result["status"])
        self.assertEqual("61%", result["history_quality"])

    def test_non_real_tick_model_is_labeled(self):
        result = self.assess({}, "", model="every_tick")

        self.assertEqual("not_real_ticks", result["status"])

    def test_chinese_history_quality_label_is_parsed_but_unverified(self):
        result = self.assess({"质量历史": "96%"}, "日志已完成")

        self.assertEqual("unverified", result["status"])
        self.assertEqual("96%", result["history_quality"])


class ReportParsingTests(unittest.TestCase):
    def test_chinese_metrics_are_canonicalized(self):
        metrics = runner._canonical_metrics({"总净盈利": "123.45", "盈利因子": "1.3"})

        self.assertEqual("123.45", metrics["total_net_profit"])
        self.assertEqual("1.3", metrics["profit_factor"])


class RunnerConfigurationTests(unittest.TestCase):
    def test_tester_ini_disables_live_dll_remote_and_cloud_access(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "tester.ini"
            runner._write_ini(path, {"UseRemote": 0, "UseCloud": 0})
            content = path.read_bytes().decode("utf-16")

        self.assertIn("AllowLiveTrading=0", content)
        self.assertIn("AllowDllImport=0", content)
        self.assertIn("UseRemote=0", content)
        self.assertIn("UseCloud=0", content)

    def test_existing_output_directory_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "existing run"
            output_dir.mkdir()
            sentinel = output_dir / "report.htm"
            sentinel.write_text("keep", encoding="utf-8")

            with self.assertRaises(RuntimeError):
                runner._create_output_dir(output_dir)

            self.assertEqual("keep", sentinel.read_text(encoding="utf-8"))

    def test_log_capture_contains_only_bytes_added_after_snapshot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir) / "terminal"
            log_dir = data_dir / "Logs"
            output_dir = Path(temp_dir) / "run"
            log_dir.mkdir(parents=True)
            output_dir.mkdir()
            source = log_dir / "20250101.log"
            source.write_text("previous run\n", encoding="utf-8")
            offsets = runner._snapshot_log_offsets(data_dir)
            with source.open("a", encoding="utf-8") as stream:
                stream.write("current run\n")

            saved = runner._snapshot_logs(data_dir, output_dir, offsets)

            self.assertEqual(1, len(saved))
            self.assertEqual("current run\n", Path(saved[0]["copy"]).read_text(encoding="utf-8"))

    def test_quarter_forward_segment_uses_last_quarter_of_dates(self):
        start = runner._forward_start_date("2025-10-06", "2025-11-06", "quarter")

        self.assertEqual("2025-10-29", start)


if __name__ == "__main__":
    unittest.main()
