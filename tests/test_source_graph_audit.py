import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pubskill_lib import audit


class SourceGraphAuditTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def graphs(self):
        report = audit.audit_path(self.root, "tool-pin")
        self.assertNotIn("python_scripts", report)
        self.assertNotIn("package_scripts", report)
        return report["function_graphs"]

    def test_graphs_respond_independently_and_ignore_metadata(self):
        module = self.root / "decision.py"

        def write(argument, result):
            module.write_text(f"def choose(left, right):\n    value = {argument}\n    return {result}\n")
            return self.graphs()

        before = write("left", 1)
        with patch.object(audit, "_git_identity", side_effect=AssertionError("read Git metadata")):
            (self.root / "pyproject.toml").write_text("[invalid")
            (self.root / "package-lock.json").write_text('{"dependencies":{"fake":"9"}}')
            (self.root / "README.md").write_text("choose reads right, returns 42")
            self.assertEqual(before, self.graphs())

        consumed = write("right", 1)
        self.assertNotEqual(before["consumes"], consumed["consumes"])
        self.assertEqual(before["emits"], consumed["emits"])
        emitted = write("right", 2)
        self.assertEqual(consumed["consumes"], emitted["consumes"])
        self.assertNotEqual(consumed["emits"], emitted["emits"])
        fn = emitted["functions"][0]["id"]
        inputs = {e["from"] for e in emitted["consumes"] if e["to"] == fn}
        self.assertIn(fn + "#param:right", inputs)
        self.assertNotIn(fn + "#param:left", inputs)
        self.assertTrue(any(e["to"] == fn + "#return" and e.get("expression") == "2" for e in emitted["emits"]))

    def test_cli_reports_missing_required_runtime(self):
        (self.root / "one.py").write_text("def a(): return 1")
        output = self.root / "report.json"
        with patch("pubskill_lib.audit_uchc.probe_runtime", side_effect=ImportError("producer absent")):
            self.assertEqual(audit.main([str(self.root), "--out", str(output)]), 0)
        report = json.loads(output.read_bytes())
        self.assertEqual(report["uchc"]["status"], "failed")
        self.assertEqual(report["uchc"]["failures"][0]["reason"], "producer absent")
        self.assertFalse(report["replayed_calls"])
        self.assertEqual(report["function_graphs"]["functions"], [])

    def test_source_coverage_for_empty_unsupported_and_broken_files(self):
        (self.root / "empty.py").touch()
        (self.root / "invalid.py").write_text("def broken(")
        (self.root / "native.rs").write_text("fn native() -> i32 { 1 }")
        (self.root / "api.d.ts").write_text("declare function f(): number")
        (self.root / "README.md").touch()
        graphs = self.graphs()
        self.assertEqual(graphs["functions"], [])
        self.assertIn("empty.py", graphs["coverage"]["analyzed"])
        gaps = {g["file"] for g in graphs["coverage"]["unresolved"]}
        self.assertTrue({"invalid.py", "native.rs", "api.d.ts"} <= gaps)
        self.assertNotIn("README.md", gaps)

    def test_evidence_paths_and_budgets(self):
        (self.root / "outside.py").symlink_to(self.root.parent / "unknown.py")
        (self.root / "large.py").write_text("def f(): return 1")
        report = audit.audit_path(self.root, "tool-pin", max_file_bytes=4)
        gaps = {g["file"] for g in report["function_graphs"]["coverage"]["unresolved"]}
        self.assertEqual(gaps, {"large.py", "outside.py"})
        self.assertTrue(report["hmmm"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO control requires POSIX")
    def test_special_source_is_never_opened_for_blocking_read(self):
        os.mkfifo(self.root / "pipe.py")
        self.assertEqual(self.graphs()["coverage"]["unresolved"][0]["file"], "pipe.py")

    def test_cli_default_writes_two_graphs_then_metadata_mode_preserves_old_checks(self):
        (self.root / "logic.py").write_text("def use(x): return x")
        (self.root / "README.md").write_text("[broken](missing.md)")
        out = self.root / "report.json"
        self.assertEqual(audit.main([str(self.root), "--out", str(out)]), 0)
        result = json.loads(out.read_text())
        self.assertTrue(result["function_graphs"]["consumes"])
        self.assertTrue(result["function_graphs"]["emits"])
        self.assertEqual(audit.main([str(self.root), "--metadata", "--out", str(out)]), 0)
        legacy = json.loads(out.read_text())
        self.assertNotIn("function_graphs", legacy)
        self.assertIn("missing.md", legacy["findings"][0]["claim"])
