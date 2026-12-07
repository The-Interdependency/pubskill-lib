import copy
import unittest

from pubskill_lib import schema


class FunctionGraphSchemaTests(unittest.TestCase):
    def setUp(self):
        self.document = schema.new_document("abc", "checkout")
        self.graphs = {
            "functions": [
                {"id": "lib.py::produce", "file": "lib.py", "line": 1},
                {"id": "use.py::use", "file": "use.py", "line": 3},
            ],
            "consumes": [{"from": "lib.py::produce#return", "to": "use.py::use",
                          "kind": "call_result", "file": "use.py", "line": 4}],
            "emits": [{"from": "lib.py::produce", "to": "lib.py::produce#return",
                       "kind": "return", "file": "lib.py", "line": 2, "expression": "1"}],
            "coverage": {
                "analyzed": ["lib.py", "use.py"],
                "unresolved": [
                    {"file": "use.py", "line": 5, "reason": "dynamic dispatch"},
                    {"file": "broken.ts", "line": None, "reason": "reader unavailable"},
                    {"file": ".", "line": None, "reason": "root traversal incomplete"},
                ],
            },
        }

    def validate(self, graphs):
        self.document["function_graphs"] = graphs
        return schema.validate_document(self.document)

    def test_legacy_empty_and_source_backed_reports(self):
        self.assertNotIn("function_graphs", schema.validate_document(self.document))
        empty = {"functions": [], "consumes": [], "emits": [], "coverage": {"analyzed": [], "unresolved": []}}
        self.assertIs(self.validate(empty)["function_graphs"], empty)
        self.assertIs(self.validate(self.graphs)["function_graphs"], self.graphs)

    def test_consumes_and_emits_require_the_correct_function_endpoint(self):
        for graph_name in ("consumes", "emits"):
            with self.subTest(graph=graph_name), self.assertRaises(ValueError):
                other = copy.deepcopy(self.graphs)
                edge = other[graph_name][0]
                edge["from"], edge["to"] = edge["to"], edge["from"]
                self.validate(other)
        for invalid in ({"file": "use.py"}, {"line": 0}, {"line": True}, {"kind": ""},
                        {"to": []}, {"expression": " "}, {"from": "ghost.py::produce"}):
            with self.subTest(edge=invalid), self.assertRaises(ValueError):
                other = copy.deepcopy(self.graphs)
                other["emits"][0].update(invalid)
                self.validate(other)

    def test_functions_require_unique_ids_and_analyzed_source_locations(self):
        for entry in ({"file": "/tmp/app.py"}, {"file": "../outside/app.py"},
                      {"file": "unseen.py"}, {"file": "."}, {"id": "use.py::use"},
                      {"id": ""}, {"line": -1}):
            with self.subTest(function=entry), self.assertRaises(ValueError):
                other = copy.deepcopy(self.graphs)
                other["functions"][0].update(entry)
                self.validate(other)

    def test_coverage_records_the_source_and_reason_for_each_gap(self):
        for gaps in ([{}], [None], [{"file": "a.py", "reason": "dynamic"}],
                     [{"file": "/outside/a.py", "line": None, "reason": "unreadable"}],
                     [{"file": "a.py", "line": None, "reason": " "}]):
            with self.subTest(gaps=gaps), self.assertRaises(ValueError):
                other = copy.deepcopy(self.graphs)
                other["coverage"]["unresolved"] = gaps
                self.validate(other)
        for analyzed in (["lib.py", "use.py", "lib.py"], ["lib.py", "use.py", {}]):
            with self.subTest(analyzed=analyzed), self.assertRaises(ValueError):
                other = copy.deepcopy(self.graphs)
                other["coverage"]["analyzed"] = analyzed
                self.validate(other)
