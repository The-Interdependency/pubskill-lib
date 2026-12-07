import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pubskill_lib.audit import audit_path


class PackageScriptAcquisitionTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name, "repo")
        self.root.mkdir()
        self.manifest = self.root / "package.json"

    def audit(self):
        return audit_path(self.root, "fixture", metadata=True)

    def write_manifest(self, value):
        self.manifest.write_text(json.dumps(value), encoding="utf-8")

    def assert_gap(self, report, manifest):
        record = report["package_scripts"]
        self.assertEqual(record["source"], "package.json")
        self.assertEqual((record["manifest"], record["status"]), (manifest, "unresolved"))
        self.assertIsNone(record["entries"])
        self.assertTrue(any("package.json" in reason for reason in report["hmmm"]))

    def test_absent_manifest_and_parsed_zero_scripts(self):
        record = self.audit()["package_scripts"]
        self.assertEqual(record["source"], "package.json")
        self.assertEqual((record["manifest"], record["status"], record["entries"]),
                         ("absent", "not_applicable", None))
        for package in ({}, {"name": "example", "scripts": {}}):
            with self.subTest(package=package):
                self.write_manifest(package)
                report = self.audit()
                record = report["package_scripts"]
                self.assertEqual((record["source"], record["manifest"], record["status"], record["entries"]),
                                 ("package.json", "parsed", "inspected", {}))
                self.assertFalse(report["findings"])
                self.assertFalse(any("package.json" in reason for reason in report["hmmm"]))

    def test_wrong_type_and_invalid_json_preserve_independent_findings(self):
        (self.root / "README.md").write_text("[guide](absent.md)\n", encoding="utf-8")
        (self.root / "pyproject.toml").write_text(
            '[project]\nname="demo"\nversion="1"\n[project.scripts]\nbroken="demo:gone"', encoding="utf-8")
        (self.root / "demo.py").write_text("def main(): pass\n", encoding="utf-8")
        for raw, state in ((b"{", "invalid"), (b'{"scripts":{"test":"\xff"}}', "invalid"),
                           (b'{"scripts":null}', "parsed"), (b'{"scripts":""}', "parsed"),
                           (b'{"scripts":false}', "parsed"), (b'{"scripts":[]}', "parsed"),
                           (b'{"scripts":42}', "parsed"), (b'[]', "parsed")):
            with self.subTest(raw=raw):
                self.manifest.write_bytes(raw)
                report = self.audit()
                self.assert_gap(report, state)
                evidence = [f["evidence"] for f in report["findings"] if f["class"] == "defect"]
                for source in ("README.md", "pyproject.toml", "package.json"):
                    self.assertTrue(any(source in location for location in evidence), source)
                self.assertEqual(report["python_scripts"]["entries"]["broken"]["status"], "attribute_absent")

    def test_unreadable_manifest_preserves_unknown(self):
        # A directory is unreadable as a manifest even under privileged CI.
        self.manifest.mkdir()
        self.assert_gap(self.audit(), "unreadable")

    def test_external_and_dangling_manifest_stay_unreadable(self):
        outside = self.root.parent / "outside.json"
        outside.write_text('{"scripts": {"outside": "node outside.js"}}', encoding="utf-8")
        self.manifest.symlink_to(outside)
        self.assert_gap(self.audit(), "unreadable")
        outside.unlink()
        self.assert_gap(self.audit(), "unreadable")

    def test_cli_keeps_each_declaration_without_executing_it(self):
        marker = self.root / "target-ran"
        (self.root / "probe.py").write_text(
            "from pathlib import Path\nPath(__file__).with_name('target-ran').touch()\n", encoding="utf-8")
        self.write_manifest({"scripts": {"probe": "python probe.py", "mixed": "node absent.js && $RUNNER",
                                         "bad": 7}})
        out = self.root.parent / "report.json"
        cmd = subprocess.run([sys.executable, "-m", "pubskill_lib.audit", str(self.root), "--metadata", "--out", str(out)],
                             capture_output=True, text=True)
        self.assertEqual(cmd.returncode, 0, cmd.stderr)
        self.assertFalse(marker.exists(), "inspector executed target code")
        report = json.loads(out.read_text(encoding="utf-8"))
        record = report["package_scripts"]
        self.assertEqual((record["source"], record["manifest"], record["status"]),
                         ("package.json", "parsed", "inspected"))
        self.assertEqual({name: value["status"] for name, value in record["entries"].items()},
                         {"probe": "declared", "mixed": "unresolved", "bad": "invalid_command"})
        self.assertTrue(any("mixed" in reason for reason in report["hmmm"]))
        claims = [f["claim"] for f in report["findings"] if f["class"] == "defect"]
        self.assertTrue(any("absent.js" in claim for claim in claims))
        self.assertTrue(any("bad" in claim for claim in claims))
        self.assertTrue(all(not f["verified"] for f in report["findings"]))

    def test_finding_ids_bind_known_failures_despite_an_unresolved_sibling_step(self):
        self.write_manifest({"scripts": {"mixed": "node absent.js && $RUNNER", "later": "node present.js"}})
        (self.root / "present.js").touch()
        report = self.audit()
        rows = report["package_scripts"]["entries"]
        findings = {item["id"]: item for item in report["findings"]}
        self.assertEqual(rows["later"], {"status": "declared", "finding_ids": []})
        self.assertEqual(rows["mixed"]["status"], "unresolved")
        finding_id, = rows["mixed"]["finding_ids"]
        self.assertIn("absent.js", findings[finding_id]["claim"])

    def test_large_json_numbers_do_not_hide_script_declarations(self):
        digits = "9" * 4500
        self.manifest.write_text('{"buildId":' + digits + ',"scripts":{"bad":' + digits + ',"check":"node absent.js"}}')
        report = self.audit()
        rows = report["package_scripts"]["entries"]
        self.assertEqual(rows["bad"]["status"], "invalid_command")
        self.assertEqual(len(rows["check"]["finding_ids"]), 1)
