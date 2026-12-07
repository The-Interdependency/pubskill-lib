import codecs
import hashlib
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest

from pubskill_lib.operator_location import PROJECTOR_REVISION, _bundled_projector, locate


READER = os.environ.get("PUBSKILL_SKILL_LIB")
PROVENANCE = {"repo": "example/repair", "revision": "a" * 40, "path": "pkg/rules.py"}


class ProjectorPinTests(unittest.TestCase):
    def test_wrong_reader_is_rejected_before_it_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "msdmd").mkdir()
            (root / "msdmd/module_projection.py").write_text('raise AssertionError("reader ran")')
            with self.assertRaisesRegex(ValueError, "differs from"):
                locate(b"def f(): return 1 < 2", line=1, column=19, skill_lib=root, **PROVENANCE)

    def test_tampering_with_any_bundled_input_is_rejected(self):
        names = ("module_projection.py", "module-projection.schema.json", "python-module-reader.json")
        trusted = _bundled_projector()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in names:
                (root / name).write_bytes((trusted / name).read_bytes())
            for name in names:
                with self.subTest(name=name), patch("pubskill_lib.operator_location._bundled_projector", return_value=root):
                    original = (root / name).read_bytes()
                    (root / name).write_bytes(original + b"\n")
                    with self.assertRaisesRegex(ValueError, "differs from"):
                        locate(b"def f(x): return x < 2", line=1, column=20, **PROVENANCE)
                    (root / name).write_bytes(original)

    @unittest.skipUnless(READER, "set PUBSKILL_SKILL_LIB to compare a canonical checkout")
    def test_bundled_and_explicit_reader_agree(self):
        source = b"def f(x): return x < 2"
        args = {**PROVENANCE, "line": 1, "column": 20}
        bundled = locate(source, **args)
        self.assertEqual(bundled["projector_revision"], PROJECTOR_REVISION)
        self.assertEqual(bundled, locate(source, skill_lib=READER, **args))


class OperatorLocationTests(unittest.TestCase):
    def pick(self, source, line, column):
        return locate(source, line=line, column=column, **PROVENANCE)

    def test_same_name_and_signature_have_distinct_owners_and_docs(self):
        source = (b'def step(x):\n    """First."""\n    return x < 2\n'
                  b'def step(x):\n    """Second."""\n    return x <= 2\n')
        first = self.pick(source, 3, 14)
        second = self.pick(source, 6, 15)
        self.assertNotEqual(first["owner"], second["owner"])
        self.assertEqual((first["docstring"], second["docstring"]), ("First.", "Second."))
        for hit in (first, second):
            self.assertEqual(hit["documentation"]["subject"], hit["owner"])
            self.assertEqual(hit["symbol"]["qualified_name"], "step")

    def test_nested_method_and_local_function_identified_by_native_owner(self):
        source = (b"class Gate:\n def step(self, x):\n  async def step(x):\n"
                  b"   return x >= 2\n  return x != 2\n")
        local = self.pick(source, 4, 14)
        method = self.pick(source, 5, 13)
        self.assertEqual(local["owner"], "python:example/repair:pkg/rules.py::async_function:Gate.step.step")
        self.assertEqual(method["owner"], "python:example/repair:pkg/rules.py::method:Gate.step")
        self.assertIsNone(method["docstring"])

    def test_grouped_chained_gaps_exclude_comment_tokens(self):
        source = (b"def step(a, b, c):\n    return (a # <= false token\n"
                  b"            ) <= (b) < c\n")
        line = source.splitlines()[2]
        first = self.pick(source, 3, line.index(b"=") + 1)["operator"]
        self.assertEqual((first["left"], first["spelling"], first["right"]), ("a", "<=", "b"))
        second = self.pick(source, 3, line.rindex(b"<") + 1)["operator"]
        self.assertEqual((second["left"], second["spelling"], second["right"]), ("b", "<", "c"))
        with self.assertRaisesRegex(ValueError, "select a Python comparison"):
            self.pick(source, 2, source.splitlines()[1].index(b"<") + 1)

    def test_columns_are_decoded_characters_and_span_uses_decoded_utf8(self):
        for encoding, cookie, prefix in (
            ("utf-8", "", codecs.BOM_UTF8), ("latin-1", "# coding: latin-1\r\n", b""),
        ):
            with self.subTest(encoding=encoding):
                text = cookie + "def step(é):\r\n    return é <= 2\r\n"
                source = prefix + text.encode(encoding)
                line = len(text.splitlines())
                column = text.splitlines()[-1].index("<") + 1
                result = self.pick(source, line, column + 1)
                token = result["operator"]
                self.assertEqual(result["source_sha256"], hashlib.sha256(source).hexdigest())
                self.assertEqual((token["line"], token["column"], token["end_column"]),
                                 (line, column, column + 2))
                offset = text.encode("utf-8").index(b"<=")
                self.assertEqual(token["decoded_utf8_span"], [offset, offset + 2])

    def test_unsupported_operators_and_selections_fail(self):
        for source, char in (
            ("def f(): return 1 ^ 2", "^"),
            ("def f(): return '<='", "<"),
            ("def f(x=1 < 2): return x", "<"),
            ("def f(): return lambda: 1 < 2", "<"),
            ("class C: x = 1 < 2", "<"),
        ):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.pick(source.encode(), 1, source.index(char) + 1)


if __name__ == "__main__":
    unittest.main()
