"""Check the source-to-UCHC comparison boundary with the installed resolver."""
import importlib.util
import sys
import unittest
from unittest.mock import patch

from pubskill_lib.operator_meaning import read_comparison


def occurrence(left="score", spelling="<=", right="cutoff"):
    return {"repo": "example/repo", "revision": "1" * 40, "path": "rules.py",
            "source_sha256": "2" * 64, "owner": "python:example/repo:rules.py::function:step",
            "operator": {"line": 3, "column": 18, "end_column": 18 + len(spelling),
                         "left": left, "spelling": spelling, "right": right}}


class ComparisonBoundaryTests(unittest.TestCase):
    def test_other_python_operators_and_operand_expressions_are_outside_the_bridge(self):
        for location in (occurrence(spelling="^"), occurrence(spelling="≤"),
                         occurrence(left="side_effect()"), occurrence(left="'blue'"),
                         occurrence(right="0.1"), occurrence(right="thing.score")):
            with self.subTest(location=location):
                result = read_comparison(location, profile="rational")
                self.assertEqual(result["status"], "unsupported")
                self.assertNotIn("reading", result)

    def test_bindings_cannot_replace_source_literals_or_unselected_names(self):
        result = read_comparison(occurrence(right="10"), bindings={"cutoff": 3})
        self.assertEqual(result["status"], "invalid")

    def test_absent_dependency_is_visible(self):
        with patch.dict(sys.modules, {"uchc_operators": None}):
            result = read_comparison(occurrence())
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["anchor"]["spelling"], "<=")


@unittest.skipUnless(importlib.util.find_spec("uchc_operators"), "install the UCHC operator dependency")
class UCHCComparisonTests(unittest.TestCase):
    def test_comparisons_keep_their_distinct_meanings_at_equality(self):
        from uchc_operators import replay
        for spelling, operation, expected in (
                ("<=", "less_equal", True), ("<", "less", False), ("==", "equal", True),
                ("!=", "unequal", False), (">=", "greater_equal", True), (">", "greater", False)):
            with self.subTest(spelling=spelling):
                result = read_comparison(occurrence(spelling=spelling), profile="rational",
                                         bindings={"score": "7/2", "cutoff": "3.5"})
                self.assertEqual(result["status"], "evaluated")
                self.assertIs(result["value"], expected)
                self.assertEqual(result["definition"]["name"], operation)
                self.assertEqual(result["anchor"]["spelling"], spelling)
                reading = result["reading"]
                self.assertEqual(replay(reading), reading)
                self.assertEqual(reading["source"], f"score {spelling} cutoff")
                self.assertEqual(reading["operators"][0]["operation"], operation)

    def test_asks_for_profile_then_only_for_the_missing_operand(self):
        location = occurrence(right="0x10")
        result = read_comparison(location)
        self.assertEqual(result["question"]["field"], "profile")
        result = read_comparison(location, profile="rational")
        self.assertEqual(result["question"]["field"], "bindings.score")
        self.assertEqual(result["operands"]["right"], "0x10")
        result = read_comparison(location, profile="rational", bindings={"score": 16})
        self.assertIs(result["value"], True)

    def test_boolean_equality_and_source_literal(self):
        self.assertIs(read_comparison(occurrence("ready", "==", "True"), profile="boolean",
                                      bindings={"ready": True})["value"], True)
        self.assertEqual(read_comparison(occurrence(), profile="boolean")["status"], "unsupported")
        self.assertEqual(read_comparison(occurrence(), profile="rational",
                                         bindings={"score": 0.1})["status"], "invalid")

    def test_reserved_uchc_words_remain_python_names_and_can_repeat(self):
        location = occurrence("true", "<", "operand_0")
        partial = read_comparison(location, profile="rational")
        self.assertEqual(partial["question"]["field"], "bindings.true")
        full = read_comparison(location, profile="rational", bindings={"true": 1, "operand_0": 2})
        self.assertIs(full["value"], True)
        same = read_comparison(occurrence("xor", "==", "xor"), profile="boolean",
                               bindings={"xor": False})
        self.assertIs(same["value"], True)

    def test_signed_literal_value_is_preserved(self):
        result = read_comparison(occurrence("-0b11", "<", "-2"), profile="rational")
        self.assertIs(result["value"], True)
        self.assertEqual(result["operands"]["left"], "-0b11")
        self.assertEqual(result["reading"]["source"], "-3 < -2")

    def test_unicode_underscore_and_normalized_names_preserve_source_identity(self):
        for name in ("café", "变量", "_", "__xor__", "K", "𝕥𝕣𝕦𝕖"):
            with self.subTest(name=name):
                location = occurrence(name, "<=", "10")
                partial = read_comparison(location, profile="rational")
                self.assertEqual(partial["question"]["field"], f"bindings.{name}")
                full = read_comparison(location, profile="rational", bindings={name: 10})
                self.assertIs(full["value"], True)
                self.assertEqual(full["operands"]["left"], name)
        location = occurrence("K", "==", "K")
        for name in ("K", "K"):
            result = read_comparison(location, profile="rational", bindings={name: 10})
            self.assertIs(result["value"], True)
            self.assertEqual(result["reading"]["bindings"], {"K": 10})
        conflict = read_comparison(location, profile="rational", bindings={"K": 10, "K": 11})
        self.assertEqual(conflict["status"], "invalid")
