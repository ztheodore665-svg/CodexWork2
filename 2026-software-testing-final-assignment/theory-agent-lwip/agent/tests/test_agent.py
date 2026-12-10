"""Fast unit tests for the deterministic, security-sensitive agent logic."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import run_agent


class PlannerValidationTests(unittest.TestCase):
    def test_extracts_json_from_plain_response(self) -> None:
        result = run_agent.extract_json_object('{"focus":"ipv6","rationale":"检查扩展头。"}')
        self.assertEqual(result["focus"], "ipv6")

    def test_extracts_json_from_fenced_response(self) -> None:
        result = run_agent.extract_json_object('```json\n{"focus":"control","rationale":"覆盖控制报文。"}\n```')
        self.assertEqual(result["focus"], "control")

    def test_rejects_unapproved_focus(self) -> None:
        with self.assertRaises(ValueError):
            run_agent.validate_plan_object({"focus": "../../tmp", "rationale": "不安全"})

    def test_rejects_extra_action_fields(self) -> None:
        with self.assertRaises(ValueError):
            run_agent.validate_plan_object({"focus": "ipv4", "rationale": "合法组", "command": "rm -rf"})

    def test_rejects_empty_rationale(self) -> None:
        with self.assertRaises(ValueError):
            run_agent.validate_plan_object({"focus": "all", "rationale": "  "})


class MeasurementTests(unittest.TestCase):
    def test_parses_libfuzzer_summary(self) -> None:
        text = (
            "#20000 DONE cov: 820 ft: 980 corp: 142/9070b lim: 102 exec/s: 100 rss: 48Mb\n"
            "Done 20000 runs in 8 second(s)\n"
            "stat::number_of_executed_units: 20000\n"
            "stat::new_units_added: 189\n"
            "stat::peak_rss_mb: 48\n"
        )
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "fuzz.log"
            log.write_text(text, encoding="utf-8")
            result = run_agent.parse_fuzzer_log(log, 20000)
        self.assertEqual(result["runs_executed"], 20000)
        self.assertEqual(result["libfuzzer_cov"], 820)
        self.assertEqual(result["libfuzzer_ft"], 980)
        self.assertEqual(result["peak_rss_mb"], 48)

    def test_parses_coverage_totals(self) -> None:
        result = run_agent.parse_coverage_report(
            "Filename Regions Missed Cover Functions Missed Cover Lines Missed Cover\n"
            "TOTAL 5601 3289 41.28% 91 33 63.74% 3932 1796 54.32% 2518 1705 32.29%\n"
        )
        self.assertEqual(result["total_lines"], 3932)
        self.assertEqual(result["covered_lines"], 2136)
        self.assertEqual(result["line_percent"], 54.32)

    def test_reports_sanitizer_presence(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "fuzz.log"
            log.write_text("ERROR: AddressSanitizer: stack-buffer-overflow", encoding="utf-8")
            result = run_agent.parse_fuzzer_log(log, 100)
        self.assertTrue(result["asan_report"])


class CorpusSelectionTests(unittest.TestCase):
    def test_focus_selection_is_allowlisted_and_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            corpus = project / "fuzz" / "corpus"
            corpus.mkdir(parents=True)
            for name in (
                "ipv4-udp.bin", "ipv6-neighbor-solicit.bin", "truncated-ethernet.bin",
                "arp-request.bin", "unknown-ethertype.bin",
            ):
                (corpus / name).write_bytes(b"seed")
            self.assertEqual(
                [p.name for p in run_agent.safe_focus_files(project, "ipv4")],
                ["ipv4-udp.bin"],
            )
            with self.assertRaises(ValueError):
                run_agent.safe_focus_files(project, "arbitrary-command")

    def test_rule_planner_uses_feedback_and_avoids_recent_focus(self) -> None:
        observations = [
            {"focus": "all", "coverage_after": {"core": {"covered_lines": 100}}, "coverage_delta": {"core": 100}},
            {"focus": "ipv4", "coverage_after": {"core": {"covered_lines": 101}}, "coverage_delta": {"core": 1}},
        ]
        plan = run_agent.rule_plan(2, observations)
        self.assertEqual(plan["focus"], "boundary")
        self.assertIn("1 行", plan["rationale"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
