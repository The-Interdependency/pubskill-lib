import copy
import hashlib
import unittest

from pubskill_lib.operator_evidence import SCHEMA, attach_evidence, evidence_subject


def sha(data):
    return hashlib.sha256(data).hexdigest()


SOURCE = (
    "# coding: latin-1\r\n"
    "def gate(x, limit):\r\n"
    "    café = x <= limit\r\n"
    "    return café\r\n"
).encode("latin-1")
TEST = b"""class TestGate:
    def test_equal(self):
        assert gate(1, 1)
        def helper():
            assert True
"""


class OperatorEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.location = {
            "repo": "example/repair", "revision": "a" * 40, "path": "gate.py",
            "source_sha256": sha(SOURCE), "owner": "python:example/repair:gate.py::function:gate",
            "operator": {"line": 3, "column": 14, "spelling": "<="},
        }
        self.blobs = {"gate.py": SOURCE, "tests/test_gate.py": TEST}
        self.document = {
            "schema": SCHEMA, "subject": evidence_subject(self.location),
            "obligation": "Accept the limit itself.",
            "observation": {
                "test": {"path": "tests/test_gate.py", "sha256": sha(TEST),
                         "node": "TestGate::test_equal", "assert_line": 3},
                "mutation": {"replacement": "<", "mutant_sha256": sha(SOURCE.replace(b"<=", b"<"))},
                "baseline": "passed", "mutant": "assertion-failed",
            },
        }

    def attach(self, doc):
        return attach_evidence(self.location, doc, self.blobs.__getitem__)

    def test_positive_report_and_standing(self):
        # These synthetic bytes and their one-token mutant are owned by this test.
        for code, fails in [(SOURCE, False), (SOURCE.replace(b"<=", b"<"), True)]:
            namespace = {}
            exec(compile(code, "gate.py", "exec"), namespace)
            exec(compile(TEST, "tests/test_gate.py", "exec"), namespace)
            run = namespace["TestGate"]().test_equal
            if fails:
                with self.assertRaises(AssertionError):
                    run()
            else:
                run()
        result = self.attach(self.document)
        self.assertEqual(result["status"], "reported")
        self.assertIn("did not run", result["hmmm"])

    def test_absence_and_declaration_only(self):
        self.assertEqual(self.attach(None)["status"], "hmmm")
        self.document.pop("observation")
        result = self.attach(self.document)
        self.assertEqual((result["status"], result["observation"]), ("declared", None))

    def test_mismatched_subjects(self):
        for key, replacement in {
            "repo": "other/repair", "revision": "b" * 40, "path": "old/gate.py",
            "source_sha256": "1" * 64, "owner": "python:example/repair:old.py::function:gate",
            "line": 4, "column": 15, "spelling": "<",
        }.items():
            with self.subTest(key=key):
                report = copy.deepcopy(self.document)
                report["subject"][key] = replacement
                with self.assertRaisesRegex(ValueError, "subject"):
                    self.attach(report)

    def test_test_identity_and_mutation(self):
        for group, key, wrong in [
            ("test", "sha256", sha(b"another test")),
            ("test", "path", "../tests/test_gate.py"),
            ("test", "node", "TestGate::test_above"),
            ("test", "assert_line", 5),  # An assertion in a nested function.
            ("test", "assert_line", True),
            ("mutation", "replacement", ">="),
            ("mutation", "mutant_sha256", sha(SOURCE)),
        ]:
            with self.subTest(key=key):
                report = copy.deepcopy(self.document)
                report["observation"][group][key] = wrong
                with self.assertRaises(ValueError):
                    self.attach(report)

    def test_no_promotion_on_unrelated_failure_or_missing_blob(self):
        self.document["observation"]["mutant"] = "collection-error"
        with self.assertRaisesRegex(ValueError, "mutant outcome"):
            self.attach(self.document)
        self.document["observation"]["mutant"] = "assertion-failed"
        del self.blobs["tests/test_gate.py"]
        with self.assertRaisesRegex(ValueError, "cannot read"):
            self.attach(self.document)

    def test_mutant_digest_binds_only_selected_occurrence(self):
        source = b"def gate(x, limit):\n    return x <= limit <= 10\n"
        self.location["operator"].update(line=2, column=23)
        self.blobs["gate.py"] = source
        self.location["source_sha256"] = sha(source)
        self.document["subject"] = evidence_subject(self.location)
        mutation = self.document["observation"]["mutation"]
        mutation["mutant_sha256"] = sha(source.replace(b"<=", b"<", 1))
        with self.assertRaisesRegex(ValueError, "mutant digest mismatch"):
            self.attach(self.document)
        mutation["mutant_sha256"] = sha(source.replace(b"<= 10", b"< 10"))
        self.assertEqual(self.attach(self.document)["status"], "reported")

    def doctest_fixture(self, doc):
        source = ('def gate(x, limit):\n    """' + doc + '"""\n    return x <= limit\n').encode()
        last = len(source.splitlines())
        self.location.update(source_sha256=sha(source), documentation={
            "subject": self.location["owner"], "text": doc,
            "source_span": {"start": {"line": 2}, "end": {"line": last - 1}},
        })
        self.location["operator"].update(line=last, column=14)
        self.blobs["gate.py"] = source
        self.document["subject"] = evidence_subject(self.location)
        obs = self.document["observation"]
        obs["mutant"] = "output-mismatch"
        obs["test"] = {"kind": "doctest", "node": "gate", "assert_line": 3,
                       "path": "gate.py", "sha256": sha(source)}
        obs["mutation"]["mutant_sha256"] = sha(source.replace(b"<=", b"<"))

    def test_doctest_binds_the_owner_prompt_and_explicit_answer(self):
        self.doctest_fixture("Equality passes.\n    >>> gate(4, 4)\n    True\n    ")
        test = self.attach(self.document)["observation"]["test"]
        self.assertEqual((test["source"], test["expected"]), ("gate(4, 4)", "True"))
        self.document["observation"]["test"]["assert_line"] = 4
        with self.assertRaisesRegex(ValueError, "prompt"):
            self.attach(self.document)
        self.document["observation"]["test"]["assert_line"] = 3
        self.location["documentation"]["subject"] += "-different-function"
        with self.assertRaisesRegex(ValueError, "owner"):
            self.attach(self.document)

    def test_prose_and_skipped_or_unrelated_examples_cannot_witness_mutation(self):
        for text in ("If >>> gate(4, 4) were run", ">>> gate(4, 4) # doctest: +SKIP",
                     ">>> unrelated(4, 4)"):
            with self.subTest(text=text):
                self.doctest_fixture(f"Equality passes.\n    {text}\n    True\n    ")
                with self.assertRaises(ValueError):
                    self.attach(self.document)

    def test_rejects_unrecognized_fields_and_unmatched_source_blob(self):
        self.document["verified"] = True
        with self.assertRaisesRegex(ValueError, "fields"):
            self.attach(self.document)
        self.document.pop("verified")
        self.blobs["gate.py"] += b"\n"
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.attach(self.document)


if __name__ == "__main__":
    unittest.main()
