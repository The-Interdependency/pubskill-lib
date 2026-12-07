"""Source-declaration evidence and refusal boundaries for console scripts."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pubskill_lib.python_entrypoint import inspect_attribute


class EntrypointAttributeTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.module = Path(directory.name, "cli.py")

    def check(self, source, attribute="main"):
        self.module.write_bytes(source.encode() if isinstance(source, str) else source)
        return inspect_attribute(self.module, attribute)

    def test_direct_function_and_absent_sibling(self):
        source = '"""Commands."""\nVERSION = 1\ndef main():\n    raise RuntimeError("never executed")\n'
        self.assertEqual("observed", self.check(source))
        self.assertEqual("missing", self.check(source, "typo"))

    def test_source_cookie_and_script_guard(self):
        source = "# coding: latin-1\ndef café(): pass\nif __name__ == '__main__':\n    café()\n"
        self.assertEqual("observed", self.check(source.encode("latin-1"), "café"))
        self.assertEqual("missing", self.check(source.encode("latin-1"), "typo"))

    def test_script_guard_requires_the_original_module_name(self):
        guarded = "def main(): pass\nif __name__ == '__main__':\n    del main\n"
        for mutation in ("__name__ = '__main__'", "globals().update(__name__='__main__')", "from settings import *"):
            with self.subTest(mutation=mutation):
                self.assertEqual("unresolved", self.check(mutation + "\n" + guarded))
        self.assertEqual("observed", self.check(guarded))

    def test_nested_definitions_do_not_supply_module_attributes(self):
        self.assertEqual("missing", self.check("def outer():\n    def main(): pass\n"))
        self.assertEqual("unresolved", self.check("class App:\n    def main(self): pass\n", "App.main"))

    def test_unresolved_source_and_invalid_scopes(self):
        self.assertEqual("unresolved", inspect_attribute(self.module, "main"))
        for source in (b"def main(:", b"# coding: not-a-charset\ndef main(): pass",
                       b"\xff", b"def main(): pass\nreturn 1\n"):
            with self.subTest(source=source):
                self.assertEqual("unresolved", self.check(source))

    def test_rebinding_and_open_namespaces(self):
        for source in (
            "from other import main",
            "from other import *",
            "def __getattr__(name): return lambda: 0",
            "def start(): pass\nmain = start",
            "if enabled:\n    def main(): pass",
            "def main(): pass\ndel main",
            "def main(): pass\nmain = 0",
            "@decorator\ndef main(): pass",
            "def other(arg=install()): pass",
            "def main(): pass\nglobals().update(settings)",
        ):
            with self.subTest(source=source):
                self.assertEqual("unresolved", self.check(source))

    def test_source_is_never_executed(self):
        marker = self.module.with_suffix(".marker")
        source = f"open({str(marker)!r}, 'w').close()\ndef main(): pass\n"
        self.assertEqual("observed", self.check(source))
        self.assertFalse(marker.exists())

    def test_implicit_module_attributes_require_other_evidence(self):
        self.assertEqual("unresolved", self.check("pass", "__dict__"))
