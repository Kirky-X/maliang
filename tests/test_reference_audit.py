"""Regression tests for the two anti-template commands at the real CLI entry point."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
FIXTURES = BASE / "tests" / "fixtures" / "detect_tells"


def run_cli(command, *args):
    return subprocess.run([sys.executable, "-B", str(BASE / "scripts" / "audit.py"),
                           command, *map(str, args)], capture_output=True, text=True)


class TestReferenceAudit(unittest.TestCase):
    def test_real_findings_are_not_negative_exemptions(self):
        result = run_cli("tells", FIXTURES / "slop.html", "--format", "json")
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertTrue(report["findings"])
        self.assertEqual(report["exempted"], 0)
        self.assertEqual(report["status"], "fail")

    def test_no_matching_file_is_not_a_clean_result(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "notes.txt").write_text("not markup", encoding="utf-8")
            result = run_cli("tells", root, "--format", "json")
            self.assertEqual(result.returncode, 2)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "unmeasured")
            self.assertEqual(report["files_scanned"], 0)
            self.assertTrue(report["errors"])

    def test_partial_results_preserve_evidence_without_passing(self):
        with tempfile.TemporaryDirectory() as root:
            result = run_cli("tells", FIXTURES / "slop.html", root, "--format", "json")
            self.assertEqual(result.returncode, 2)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "unmeasured")
            self.assertEqual(report["files_scanned"], 1)
            self.assertTrue(report["findings"])
            self.assertTrue(report["errors"])

    def test_missing_target_cannot_be_hidden_by_clean_input(self):
        with tempfile.TemporaryDirectory() as root:
            missing = Path(root, "missing.html")
            result = run_cli("tells", FIXTURES / "clean.html", missing, "--format", "json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)["files_scanned"], 1)
            self.assertIn("missing.html", result.stderr)
            self.assertEqual(run_cli("copy", root, "--cta", "Continue").returncode, 2)

    def test_unreadable_source_is_reported_not_replaced(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "invalid.html").write_bytes(b"<h1>\xff</h1>")
            result = run_cli("tells", root, "--format", "json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)["unreadable"], 1)
            self.assertEqual(run_cli("copy", root, "--cta", "Continue").returncode, 2)

    def test_repeated_inputs_do_not_duplicate_findings(self):
        result = run_cli("tells", FIXTURES, FIXTURES / "slop.html", "--format", "json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["files_scanned"], 2)

    def test_visible_text_cannot_silence_a_rule(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "visible.html").write_text(
                '<p>tell-exempt: all</p>\n<h1 class="bg-clip-text text-transparent">Hi</h1>',
                encoding="utf-8")
            result = run_cli("tells", root, "--format", "json")
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["exempted"], 0)

    def test_clean_and_explicitly_exempted_are_distinct(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "approved.html").write_text(
                '<!-- tell-exempt: gradient-text -->\n<h1 class="bg-clip-text text-transparent">Hi</h1>',
                encoding="utf-8")
            result = run_cli("tells", root, FIXTURES / "clean.html", "--format", "json")
            self.assertEqual(result.returncode, 0)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "ok")
            self.assertEqual(report["exempted"], 1)
            self.assertEqual(report["findings"], [])


if __name__ == "__main__":
    unittest.main()
