from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pubskill_lib.audit import audit_path

PROJECT = '[project]\nname = "demo"\nversion = "1"\n'
SCRIPTS = '[project.scripts]\nworks = "demo.cli:main"\nbroken = "demo.cli:missing"\n'


class PythonScriptsTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name, "repo")
        self.root.mkdir()
        self.manifest = self.root / "pyproject.toml"

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def audit(self):
        return audit_path(self.root, "fixture", metadata=True)

    def test_absent_manifest_and_zero_static_declarations(self):
        record = self.audit()["python_scripts"]
        self.assertEqual((record["status"], record["entries"]), ("not_applicable", None))
        for suffix in ("", "[project.scripts]\n"):
            self.write("pyproject.toml", PROJECT + suffix)
            report = self.audit()
            self.assertEqual(report["python_scripts"], dict(source="pyproject.toml",
                             manifest="parsed", status="inspected", entries={}))
            self.assertFalse(report["findings"])

    def test_static_source_differential_in_conventional_and_mapped_layouts(self):
        for folder, config in (("src/demo", ""), ("lib/demo", '[tool.setuptools.package-dir]\n""="lib"\n')):
            with self.subTest(folder=folder):
                self.write("pyproject.toml", PROJECT + SCRIPTS + config)
                self.write(folder + "/cli.py", "def main(): pass\n")
                report = self.audit()
                entries = report["python_scripts"]["entries"]
                self.assertEqual(entries["works"], dict(target="demo.cli:main", status="function_declared",
                                                        source=folder + "/cli.py"))
                self.assertEqual(entries["broken"]["status"], "attribute_absent")
                finding, = report["findings"]
                self.assertIn(folder + "/cli.py", finding["evidence"])
                self.assertFalse(finding["verified"])

    def test_bad_manifest_keeps_independent_evidence(self):
        self.write("README.md", "[broken](absent.md)\n")
        self.write("package.json", '{"scripts": {"also-broken":"node missing.js"}}')
        for raw, state in ((b"[project", "invalid"), (b"\xff", "invalid"),
                           (b'[project]\nscripts = "bad"', "parsed")):
            self.manifest.write_bytes(raw)
            report = self.audit()
            record = report["python_scripts"]
            self.assertEqual((state, "unresolved", None), (record["manifest"], record["status"], record["entries"]))
            self.assertIn(record["reason"], " ".join(report["hmmm"]))
            self.assertEqual([item["surface"] for item in report["findings"]], ["docs", "deps", "deps"])

    def test_missing_or_dynamic_metadata_leaves_enumeration_unknown(self):
        for text in ('[tool.poetry]\n', PROJECT + 'dynamic = ["scripts"]\n',
                     PROJECT + 'dynamic = "scripts"\n', 'project = 2\n'):
            self.write("pyproject.toml", text)
            report = self.audit()
            self.assertEqual(report["python_scripts"]["status"], "unresolved")
            self.assertIsNone(report["python_scripts"]["entries"])
            self.assertTrue(any("project.scripts" in msg for msg in report["hmmm"]))

    def test_unreadable_and_external_manifest_stay_unresolved(self):
        self.write("pyproject.toml", PROJECT)
        with patch.object(Path, "open", side_effect=PermissionError):
            record = self.audit()["python_scripts"]
        self.assertEqual((record["manifest"], record["entries"]), ("unreadable", None))
        self.manifest.unlink()
        outside = self.root.parent / "external.toml"
        outside.write_text(PROJECT)
        self.manifest.symlink_to(outside)
        self.assertEqual(self.audit()["python_scripts"]["manifest"], "unreadable")
        outside.unlink()
        self.assertEqual(self.audit()["python_scripts"]["manifest"], "unreadable")

    def test_unresolved_entry_does_not_erase_or_invalidate_siblings(self):
        self.write("pyproject.toml", PROJECT + SCRIPTS +
                   'invalid = 12\nindirect = "demo.cli:factory.run"\n')
        self.write("demo/cli.py", "def main(): pass\n")
        report = self.audit()
        entries = report["python_scripts"]["entries"]
        self.assertEqual(entries["invalid"]["status"], "invalid_target")
        self.assertIsNone(entries["invalid"]["target"])
        self.assertEqual(entries["indirect"]["status"], "unresolved")
        self.assertIn("indirect", " ".join(report["hmmm"]))
        self.assertEqual(entries["works"]["status"], "function_declared")

    def test_external_and_ambiguous_module_sources_are_unresolved(self):
        self.write("pyproject.toml", PROJECT + SCRIPTS)
        self.write("src/demo/cli.py", "def main(): pass\n")
        other = self.root / "demo/cli.py"
        other.parent.mkdir()
        outside = self.root.parent / "outside.py"
        outside.write_text("def missing(): pass\n")
        other.symlink_to(outside)
        for external in (True, False):
            if not external:
                other.unlink()
                self.write("demo/cli.py", "def missing(): pass\n")
            report = self.audit()
            self.assertEqual({v["status"] for v in report["python_scripts"]["entries"].values()}, {"unresolved"})
            self.assertFalse(report["findings"])

    def test_unsupported_backend_and_external_dependency_do_not_claim_missing(self):
        for config in ('[build-system]\nbuild-backend="other.backend"\n',
                       'dependencies=["demo-cli"]\n'):
            self.write("pyproject.toml", PROJECT + config + SCRIPTS)
            report = self.audit()
            self.assertEqual(report["python_scripts"]["entries"]["broken"]["status"], "unresolved")
            self.assertFalse(report["findings"])

    def test_internal_symlink_keeps_module_path_and_report(self):
        self.write("pyproject.toml", PROJECT + SCRIPTS)
        self.write("demo/implementation", "def main(): pass")
        (self.root / "demo/cli.py").symlink_to("implementation")
        entry = self.audit()["python_scripts"]["entries"]["works"]
        self.assertEqual((entry["source"], entry["status"]), ("demo/cli.py", "function_declared"))

    def test_unrepresentable_mapped_path_preserves_independent_evidence(self):
        self.write("README.md", "[broken](absent.md)")
        self.write("pyproject.toml", PROJECT + SCRIPTS + '[tool.setuptools.package-dir]\ndemo="C:project"')
        self.write("C:project/cli.py", "def main(): pass")
        report = self.audit()
        self.assertEqual(report["python_scripts"]["entries"]["works"]["status"], "unresolved")
        self.assertEqual([finding["surface"] for finding in report["findings"]], ["docs"])

    def test_native_extension_and_optional_dependencies_need_other_evidence(self):
        for config in ('[tool.setuptools]\next-modules=[{name="demo.cli",sources=["cli.c"]}]',
                       '[project.optional-dependencies]\nextra=["cli-support"]'):
            self.write("pyproject.toml", PROJECT + SCRIPTS + config)
            report = self.audit()
            self.assertEqual(report["python_scripts"]["entries"]["works"]["status"], "unresolved")
            self.assertEqual(report["findings"], [])

    def test_conflicting_static_and_dynamic_metadata(self):
        self.write("pyproject.toml", PROJECT + 'dynamic = ["scripts"]\n' + SCRIPTS)
        report = self.audit()
        self.assertEqual(report["python_scripts"]["status"], "unresolved")
        self.assertIsNone(report["python_scripts"]["entries"])
        self.assertEqual(report["findings"][0]["class"], "defect")

    def test_normalization_dependent_target_needs_launcher_evidence(self):
        self.write("pyproject.toml", PROJECT + '[project.scripts]\nexample="demo:µ"\n')
        self.write("demo.py", "def µ(): pass")
        report = self.audit()
        row = report["python_scripts"]["entries"]["example"]
        self.assertEqual((row["target"], row["status"]), ("demo:µ", "unresolved"))
        self.assertFalse(report["findings"])

    def test_exact_package_dir_mapping_uses_package_init(self):
        self.write("pyproject.toml", PROJECT + '[project.scripts]\nexample="demo:main"\n'
                   + '[tool.setuptools.package-dir]\ndemo="lib/impl"\n')
        self.write("lib/impl/__init__.py", "def main(): pass")
        self.write("lib/impl.py", "def other(): pass")
        row = self.audit()["python_scripts"]["entries"]["example"]
        self.assertEqual((row["source"], row["status"]), ("lib/impl/__init__.py", "function_declared"))
