import textwrap
import unittest

from pubskill_lib.function_graphs import FunctionGraphs
from pubskill_lib.python_flow import analyze_python


def graphs(source, **other):
    graph = FunctionGraphs()
    files = {"main.py": source, **other}
    analyze_python({k: textwrap.dedent(v).encode() for k, v in files.items()}, graph)
    return graph.report()


def endpoints(report, direction, name):
    key = "to" if direction == "emits" else "from"
    owner = "from" if direction == "emits" else "to"
    return {(row["kind"], row[key]) for row in report[direction] if row[owner] == name}


class PythonFlowTests(unittest.TestCase):
    def test_inputs_and_outputs_can_change_independently(self):
        template = 'def f(a, b):\n    x = {read}\n    return {output}\n'
        original = graphs(template.format(read="a", output="1"))
        read_change = graphs(template.format(read="b", output="1"))
        output_change = graphs(template.format(read="a", output="2"))
        self.assertEqual(original["emits"], read_change["emits"])
        self.assertNotEqual(original["consumes"], read_change["consumes"])
        self.assertEqual(original["consumes"], output_change["consumes"])
        self.assertNotEqual(original["emits"], output_change["emits"])
        self.assertEqual(endpoints(original, "consumes", "main.py::f"), {("parameter", "main.py::f#param:a")})

    def test_explicit_calls_wire_argument_to_actual_parameter_and_result_to_user(self):
        report = graphs("""
            from provider import choose
            def run(given):
                choose(given)
                return choose(value=given)
        """, **{"provider.py": "def choose(value): return value"})
        caller, callee = "main.py::run", "provider.py::choose"
        rows = [r for r in report["consumes"] if r["to"] == caller and r["kind"] == "call_result"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["from"], callee + "#return")
        self.assertIn(("argument", callee + "#param:value"), endpoints(report, "emits", caller))
        self.assertIn(("parameter", callee + "#param:value"), endpoints(report, "consumes", callee))
        self.assertTrue(all(r["expression"] == "given" for r in report["emits"] if r["kind"] == "argument"))

    def test_state_shares_endpoints_across_modules_and_outer_functions(self):
        report = graphs("""
            import store as s
            def put(value):
                s.counter = value
            def wrap(item):
                def read():
                    return item
                return read
        """, **{"store.py": "counter = 1\ndef get(): return counter"})
        self.assertIn(("state_write", "store.py::<module>#name:counter"), endpoints(report, "emits", "main.py::put"))
        self.assertIn(("global", "store.py::<module>#name:counter"), endpoints(report, "consumes", "store.py::get"))
        self.assertIn(("closure", "main.py::wrap#param:item"), endpoints(report, "consumes", "main.py::wrap.read"))
        self.assertNotIn(("parameter", "main.py::wrap#param:item"), endpoints(report, "consumes", "main.py::wrap"))

    def test_module_attribute_replacement_invalidates_direct_call(self):
        report = graphs("""
            import store
            store.get = replacement
            def read():
                return store.get()
        """, **{"store.py": "def get(): return 1"})
        self.assertFalse(any(k in ("call_target", "call_result") for k, _ in endpoints(report, "consumes", "main.py::read")))
        self.assertTrue(report["coverage"]["unresolved"])

    def test_mutation_global_loop_target_and_read_only_inputs(self):
        report = graphs("""
            def step(acc, receipts):
                global latest
                for latest in receipts:
                    acc["last"] = latest
        """)
        self.assertIn(("state_write", "main.py::step#param:acc['last']"), endpoints(report, "emits", "main.py::step"))
        self.assertIn(("state_write", "main.py::<module>#name:latest"), endpoints(report, "emits", "main.py::step"))

    def test_rebound_inputs_and_comprehensions(self):
        report = graphs("""
            def step(item, records):
                item = {}
                item["x"] = 1
                return [item for item in records]
        """)
        self.assertEqual(endpoints(report, "consumes", "main.py::step"), {("parameter", "main.py::step#param:records")})
        self.assertFalse(any("param:item" in edge["to"] for edge in report["emits"]))
        self.assertTrue(report["coverage"]["unresolved"])

    def test_raises_caught_locally_and_replaced_returns_stay_unresolved(self):
        report = graphs("""
            def process(err):
                try:
                    raise err
                except ValueError:
                    pass
                try:
                    return 12
                finally:
                    return 14
        """)
        rows = [r for r in report["emits"] if r["from"] == "main.py::process"]
        self.assertEqual([(r["kind"], r["expression"]) for r in rows], [("return", "14")])
        self.assertTrue(report["coverage"]["unresolved"])

    def test_streams_and_files_separate_external_reads_and_writes(self):
        report = graphs("""
            def collect(target):
                with open("source") as incoming, open(target, "w") as outgoing:
                    outgoing.write(incoming.read())
                print(input("prompt"))
        """)
        reads = endpoints(report, "consumes", "main.py::collect")
        writes = endpoints(report, "emits", "main.py::collect")
        self.assertIn(("file_read", "file:'source'"), reads)
        self.assertIn(("file_write", "file-at:main.py::collect#param:target"), writes)
        self.assertIn(("read", "stdio:stdin"), reads)
        self.assertIn(("write", "stdio:stdout"), writes)

    def test_shadowed_stream_and_conditional_callee_stay_open(self):
        report = graphs("""
            def run(print, arg):
                if arg:
                    def maybe(): return 1
                print(arg)
                return maybe()
        """)
        self.assertFalse(any(r["to"] == "stdio:stdout" for r in report["emits"]))
        self.assertFalse(any(r["kind"] == "call_target" for r in report["consumes"]))
        self.assertTrue(report["coverage"]["unresolved"])

    def test_lambda_and_generator_have_their_own_emissions(self):
        report = graphs("""
            encode = lambda x: x + 1
            def steps(value):
                yield value
        """)
        ids = [r["id"] for r in report["functions"]]
        name, = (i for i in ids if "<lambda>" in i)
        self.assertIn(("parameter", name + "#param:x"), endpoints(report, "consumes", name))
        self.assertIn(("return", name + "#return"), endpoints(report, "emits", name))
        self.assertIn(("yield", "main.py::steps#yield"), endpoints(report, "emits", "main.py::steps"))

    def test_opaque_calls_keep_observed_arguments_and_only_consumed_results(self):
        report = graphs("""
            def relay(sink, value, options):
                sink.send(value)
                return sink.send(value, code=4, **options)
        """)
        caller = "main.py::relay"
        inputs = endpoints(report, "consumes", caller)
        outputs = endpoints(report, "emits", caller)
        self.assertIn(("callsite_argument", caller + "#call:3:4#arg:0"), outputs)
        self.assertIn(("callsite_argument", caller + "#call:4:11#arg:code"), outputs)
        self.assertIn(("callsite_argument", caller + "#call:4:11#arg:**1"), outputs)
        self.assertNotIn(("callsite_result", caller + "#call:3:4#result"), inputs)
        self.assertIn(("callsite_result", caller + "#call:4:11#result"), inputs)
        self.assertTrue(report["coverage"]["unresolved"])
        self.assertFalse(any(kind == "call_target" for kind, _ in inputs))

    def test_nested_chained_calls_receive_distinct_callsite_results(self):
        report = graphs("def f(factory): return factory()(1)")
        call_results = [r["from"] for r in report["consumes"] if r["kind"] == "callsite_result"]
        self.assertEqual(len(call_results), 2)
        self.assertEqual(len(set(call_results)), 2)

    def test_iteration_consumes_yields_and_building_an_iterator_consumes_its_handle(self):
        report = graphs("""
            def stream(n): yield n
            def make(): return stream(4)
            def read():
                for value in stream(4): print(value)
        """)
        endpoint = "main.py::stream#yield"
        self.assertIn(("iteration_value", endpoint), endpoints(report, "consumes", "main.py::read"))
        self.assertNotIn(("iteration_value", endpoint), endpoints(report, "consumes", "main.py::make"))
        self.assertIn(("call_result", "main.py::stream#generator"), endpoints(report, "consumes", "main.py::make"))
        self.assertIn(("generator_object", "main.py::stream#generator"), endpoints(report, "emits", "main.py::stream"))

    def test_opaque_file_keeps_other_function_evidence(self):
        for malformed in ("def (:", "def f(): return " + "-" * 3000 + "1"):
            with self.subTest(malformed=malformed[:12]):
                report = graphs(malformed, **{"good.py": "def f(): return 1"})
                self.assertEqual(report["coverage"]["analyzed"], ["good.py"])
                self.assertIn(("return", "good.py::f#return"), endpoints(report, "emits", "good.py::f"))

    def test_never_executes_or_uses_annotations_and_docstrings_as_inputs(self):
        report = graphs("""
            raise RuntimeError("import executed")
            def empty(x: AnUndeclaredType) -> AnUndeclaredType:
                """ + "'''text referring to other.library'''" + """
                pass
        """)
        self.assertEqual(report["functions"][0]["id"], "main.py::empty")
        self.assertEqual(report["consumes"], [])
        self.assertEqual(report["emits"], [])
