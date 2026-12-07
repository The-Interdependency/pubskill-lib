from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pubskill_lib import javascript_flow as reader


class RecordingGraph:
    def __init__(self):
        self.events = []

    def __getattr__(self, event):
        def record(*args, **kwargs):
            self.events.append((event, *args, kwargs.get("expression")))
        return record


def inspect(sources):
    graph = RecordingGraph()
    reader.analyze_javascript({k: v.encode() for k, v in sources.items()}, graph)
    return graph.events


class JavaScriptReaderAvailabilityTests(unittest.TestCase):
    def test_unverified_compiler_cannot_run(self):
        with TemporaryDirectory() as temp:
            path = Path(temp, "typescript.js")
            marker = Path(temp, "called")
            path.write_text(f"require('node:fs').writeFileSync({str(marker)!r}, 'called')")
            with patch.dict("os.environ", {"PUBSKILL_TYPESCRIPT": str(path)}):
                events = inspect({"app.js": "function work() { return 1 }"})
            self.assertEqual([e[0] for e in events], ["gap"])
            self.assertIn("5.8.3", events[0][3])
            self.assertFalse(marker.exists())


class JavaScriptFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            reader._node()
            reader._compiler_bytes()
        except (ValueError, OSError) as exc:
            raise unittest.SkipTest(str(exc))

    def test_zero_argument_console_call_preserves_complete_report(self):
        from pubskill_lib.audit import audit_path

        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "console.js").write_text("export function newline() { console.log() }")
            (root / "writer.py").write_text("def send(): print('hello')")
            graph = audit_path(root)["function_graphs"]
        stdout = {edge["expression"] for edge in graph["emits"] if edge["to"] == "stdio:stdout"}
        self.assertEqual(stdout, {"console.log()", "print('hello')"})
        self.assertEqual(graph["coverage"]["unresolved"], [])

    def test_cross_file_actual_reads_arguments_result_effects_and_unused_return(self):
        events = inspect({
            "lib.ts": "export const inc = (v: number) => v + 1",
            "main.ts": 'import {inc as plus} from "./lib";\n'
                       'function run(input: number, unused: number) {\n'
                       '  plus(0);\n  console.log(input);\n  return plus(input);\n}',
        })
        self.assertIn(("consume", "main.ts::run", "main.ts::run#param:input", "read", "main.ts", 4, None), events)
        self.assertFalse(any("#param:unused" in e for e in events))
        self.assertIn(("emit", "main.ts::run", "lib.ts::inc#param:v", "argument", "main.ts", 5, "input"), events)
        result_reads = [e[5] for e in events if e[:4] == ("consume", "main.ts::run", "lib.ts::inc#return", "call_result")]
        self.assertEqual(result_reads, [5])
        self.assertIn(("emit", "lib.ts::inc", "lib.ts::inc#return", "return", "lib.ts", 1, "v + 1"), events)
        self.assertIn(("emit", "main.ts::run", "stdio:stdout", "write", "main.ts", 4, "console.log(input)"), events)

    def test_independent_graph_changes_and_metadata_invariance(self):
        def read(body):
            return inspect({"main.ts": "function f(left: number, right: number) { " + body + " }"})
        base = read("left; return 1;")
        changed_read = read("right; return 1;")
        changed_output = read("left; return 2;")
        comment = read("/** claims f writes a file */ left; return (1 as number);")
        rows = lambda events, kind: [e for e in events if e[0] == kind]
        self.assertNotEqual(rows(base, "consume"), rows(changed_read, "consume"))
        self.assertEqual(rows(base, "emit"), rows(changed_read, "emit"))
        self.assertEqual(rows(base, "consume"), rows(changed_output, "consume"))
        self.assertNotEqual(rows(base, "emit"), rows(changed_output, "emit"))
        self.assertEqual(rows(base, "consume"), rows(comment, "consume"))
        self.assertEqual(rows(base, "emit"), rows(comment, "emit"))

    def test_nested_scope_global_writes_yield_throw(self):
        events = inspect({"main.js": "let shared = 0;\nfunction* outer(x) {\n"
                          "  function inner() { return x; }\n  shared = 2; x.field += 1;\n"
                          "  yield x; throw shared;\n}"})
        self.assertIn(("consume", "main.js::outer.inner", "main.js::outer#param:x", "read", "main.js", 3, None), events)
        self.assertIn(("emit", "main.js::outer", "main.js#binding:shared", "write", "main.js", 4, "2"), events)
        self.assertIn(("emit", "main.js::outer", "main.js::outer#param:x.field", "write", "main.js", 4, "x.field += 1"), events)
        self.assertIn(("emit", "main.js::outer", "main.js::outer#yield", "yield", "main.js", 5, "x"), events)
        self.assertIn(("emit", "main.js::outer", "main.js::outer#throw", "throw", "main.js", 5, "shared"), events)

    def test_refuses_unresolved_shadowed_mutable_and_type_only_targets(self):
        events = inspect({"main.ts": 'import type {external} from "./lib";\nfunction f() { return 1; }\n'
                          'f = other;\nfunction tested(f: any) { return f() + external(); }\n'
                          'function touched() { return f(); }',
                          "lib.ts": "export function external() { return 1; }",
                          "bad.ts": "function broken( !!!;"})
        self.assertFalse(any(e[0] == "consume" and e[3] == "call_result" for e in events))
        self.assertTrue(any(e[0] == "gap" and e[1] == "bad.ts" for e in events))
        self.assertFalse(any(e[0] == "analyzed" and e[1] == "bad.ts" for e in events))
        self.assertTrue(any(e[:3] == ("gap", "main.ts", 5) for e in events))

    def test_target_code_and_import_are_never_executed(self):
        with TemporaryDirectory() as temp:
            marker = Path(temp, "ran.js")
            payload = f"require('node:fs').writeFileSync({str(marker)!r}, 'executed');"
            events = inspect({"side-effect.js": payload + "\nexport function f() { return 1; }",
                              "main.js": 'import {f} from "./side-effect.js";\nfunction g() {return f();}'})
            self.assertFalse(marker.exists())
            self.assertIn(("consume", "main.js::g", "side-effect.js::f#return", "call_result", "main.js", 2, None), events)

    def test_rebound_receiver_caught_throw_and_finally(self):
        events = inspect({"f.js": "function set(hold,value) { hold={}; hold.x=value; }\n"
                          "function caught(x) { try { throw x; } catch(e) { return e; } }\n"
                          "function override() { try { return 1; } finally { return 2; } }"})
        self.assertFalse(any(e[0] in ("emit", "consume") and e[2].startswith("f.js::set#param:hold") for e in events))
        self.assertTrue(any(e[0] == "gap" and e[2] == 1 for e in events))
        self.assertFalse(any(e[0] == "emit" and e[2] == "f.js::caught#throw" for e in events))
        self.assertEqual([e[-1] for e in events if e[0] == "emit" and e[2] == "f.js::override#return"], ["2"])

    def test_discard_contexts_and_file_local_functions(self):
        events = inspect({"a.js": "function read() { return 1; }\nfunction show() { return 2; }\n"
                          "function go() { (read(), show()); void show(); return (show(), read()); }",
                          "b.js": "function read() { return 9; }\nfunction other() { return read(); }"})
        results = [(e[1], e[2]) for e in events if e[0] == "consume" and e[3] == "call_result"]
        self.assertEqual(results, [("a.js::go", "a.js::read#return"), ("b.js::other", "b.js::read#return")])

    def test_generator_and_async_call_results_are_distinct_from_body_returns(self):
        events = inspect({"v.ts": "function* values() { yield 1; return 2; }\nasync function fetchOne() { return 3; }\n"
                          "function use() { return [values(),fetchOne()]; }\nasync function wait() { return await fetchOne(); }"})
        reads = [e[2:4] for e in events if e[0] == "consume" and e[1] == "v.ts::use"]
        self.assertIn(("v.ts::values#iterator", "call_result"), reads)
        self.assertIn(("v.ts::fetchOne#promise", "call_result"), reads)
        self.assertNotIn(("v.ts::values#return", "call_result"), reads)
        self.assertNotIn(("v.ts::fetchOne#return", "call_result"), reads)
        self.assertTrue(any(e[:4] == ("consume","v.ts::wait","v.ts::fetchOne#return","await_result") for e in events))

    def test_opaque_callsite_keeps_arguments_and_only_used_results(self):
        events = inspect({"net.js": "function post(sink, value) {\n  sink.send(value);\n  return sink.send(value);\n}"})
        fn = "net.js::post"
        for ln, col in ((2, 2), (3, 9)):
            site = f"{fn}#call:{ln}:{col}"
            self.assertIn(("emit", fn, site + "#arg:0", "callsite_argument", "net.js", ln, "value"), events)
            self.assertTrue(any(e[:3] == ("gap", "net.js", ln) for e in events))
        results = [e[2] for e in events if e[0] == "consume" and e[3] == "callsite_result"]
        self.assertEqual(results, [fn + "#call:3:9#result"])
        emitted = [e for e in events if e[0] == "emit"]
        self.assertFalse(any(e[3] == "write" or e[3] == "argument" for e in emitted))

    def test_chained_calls_have_distinct_ports_and_spread_binding_is_unknown(self):
        events = inspect({"net.js": "function route(factory, args) { return factory(1)(...args); }"})
        rows = [e for e in events if e[0] == "emit" and e[3] == "callsite_argument"]
        self.assertEqual({e[-1] for e in rows}, {"1", "...args"})
        self.assertEqual(len({e[2] for e in rows}), 2)
        self.assertTrue(any(e[0] == "gap" and "spread argument binding" in e[3] for e in events))
