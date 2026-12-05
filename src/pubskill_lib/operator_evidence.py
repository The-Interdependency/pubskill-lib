"""Attach a declared obligation and an optional, externally reported mutation outcome."""

import ast
import doctest
import hashlib
import io
import re
import tokenize
from collections.abc import Callable
from pathlib import PurePosixPath


SCHEMA = "pubskill.operator-evidence.v1"
# Each pair differs at equality or inverts a comparison. Keep the edit local.
_MUTATIONS = {"<=": "<", "<": "<=", ">=": ">", ">": ">=", "==": "!=", "!=": "=="}


def evidence_subject(location: dict) -> dict:
    """Extract the source identity shared by a location and its evidence."""
    subject = {k: location[k] for k in ("repo", "revision", "path", "source_sha256", "owner")}
    subject.update({k: location["operator"][k] for k in ("line", "column", "spelling")})
    return subject


def _fields(value: object, required: set[str], optional: set[str] = frozenset()) -> None:
    if not isinstance(value, dict) or not required <= value.keys() <= required | optional:
        raise ValueError(f"expected object with fields {', '.join(sorted(required))}")


def _blob(read_blob: Callable[[str], bytes], path: str, digest: str) -> bytes:
    if (not isinstance(path, str) or not path or "\x00" in path or "\\" in path
            or path.startswith("/") or any(p in ("", ".", "..") for p in path.split("/"))):
        raise ValueError("expected a repository-relative blob path")
    try:
        data = read_blob(path)
    except (KeyError, OSError) as exc:
        raise ValueError(f"cannot read evidence blob {path!r} at the selected revision") from exc
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"source digest mismatch for {path!r}")
    return data


def _decode_source(source: bytes) -> tuple[str, str]:
    # detect_encoding consumes physical Python lines, including on CR-only files.
    normalized = source.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    encoding, _ = tokenize.detect_encoding(io.BytesIO(normalized).readline)
    return source.decode(encoding), encoding


def _mutant_digest(source: bytes, subject: dict, replacement: str) -> str:
    spelling = subject["spelling"]
    if spelling not in _MUTATIONS or replacement != _MUTATIONS[spelling]:
        raise ValueError("unsupported comparison mutation for the selected spelling")
    text, encoding = _decode_source(source)
    if text.encode(encoding) != source:
        raise ValueError("source encoding cannot round-trip mutation bytes")
    # Python recognizes exactly LF, CRLF and CR as physical line endings.
    starts = [0, *(m.end() for m in re.finditer(r"\r\n|\r|\n", text))]
    line, column = subject["line"], subject["column"]
    if not 1 <= line <= len(starts) or column < 1:
        raise ValueError("invalid source coordinate for mutation")
    start = starts[line - 1] + column - 1
    stop = start + len(spelling)
    if stop > (starts[line] if line < len(starts) else len(text)) or text[start:stop] != spelling:
        raise ValueError("mutation does not select the claimed spelling")
    mutant = (text[:start] + replacement + text[stop:]).encode(encoding)
    return hashlib.sha256(mutant).hexdigest()


def _assertions(scope: ast.AST):
    """Yield assert statements in this test body, excluding nested definitions."""
    for child in ast.iter_child_nodes(scope):
        if isinstance(child, ast.Assert):
            yield child
        elif not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield from _assertions(child)


def _check_doctest(scope, test: dict, source: bytes, location: dict) -> dict:
    # The native projection supplies the attachment. The AST and physical prompt
    # independently bind the given test name and line to that exact docstring.
    metadata = location.get("documentation")
    doc = ast.get_docstring(scope, clean=False)
    if (not metadata or not doc or metadata["subject"] != location["owner"]
            or test["path"] != location["path"] or test["sha256"] != location["source_sha256"]
            or metadata["text"] != doc):
        raise ValueError("doctest must belong to the selected owner's native docstring")
    span = metadata["source_span"]
    stmt = scope.body[0]
    if (span["start"]["line"], span["end"]["line"]) != (stmt.lineno, stmt.end_lineno):
        raise ValueError("doctest owner docstring span mismatch")
    examples = doctest.DocTestParser().get_examples(doc)
    line = test["assert_line"]
    matches = [e for e in examples if stmt.lineno + e.lineno == line]
    if len(matches) != 1:
        raise ValueError("assert_line does not identify a doctest prompt in the selected docstring")
    example = matches[0]
    call, expected = example.source.rstrip("\n"), example.want.rstrip("\n")
    if example.options or example.exc_msg or not expected or "\n" in expected or "\n" in call:
        raise ValueError("expected a single-line doctest call and explicit result without directives")
    try:
        expr = ast.parse(call, mode="eval").body
    except SyntaxError as exc:
        raise ValueError("doctest prompt must call the named function") from exc
    if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Name) or expr.func.id != scope.name:
        raise ValueError("doctest prompt must call the named function")
    text, _ = _decode_source(source)
    lines = re.split(r"\r\n|\r|\n", text)
    if (not stmt.lineno <= line < stmt.end_lineno or line >= len(lines)
            or lines[line - 1].strip() != f">>> {call}" or lines[line].strip() != expected):
        raise ValueError("doctest prompt and expectation do not match the physical source lines")
    return {**test, "source": call, "expected": expected}


def _check_test(test: dict, read_blob: Callable[[str], bytes], location: dict) -> dict:
    _fields(test, {"path", "sha256", "node", "assert_line"}, {"kind"})
    kind = test.get("kind", "assert")
    if kind not in ("doctest", "assert"):
        raise ValueError("unknown operator evidence test kind")
    source = _blob(read_blob, test["path"], test["sha256"])
    if PurePosixPath(test["path"]).suffix != ".py":
        raise ValueError("test source must be a Python file")
    node = test["node"]
    if not isinstance(node, str) or not all(s.isidentifier() for s in node.split("::")):
        raise ValueError("expected a Python test function or Class::test_method")
    if type(test["assert_line"]) is not int or test["assert_line"] < 1:
        raise ValueError("assert_line must be a positive integer")
    try:
        module = ast.parse(source)
    except (SyntaxError, ValueError) as exc:
        raise ValueError("test blob is not valid Python source") from exc
    scope = module
    parts = node.split("::")
    for index, name in enumerate(parts):
        kinds = (ast.FunctionDef, ast.AsyncFunctionDef) if index == len(parts) - 1 else (ast.ClassDef,)
        matches = [item for item in scope.body if isinstance(item, kinds) and item.name == name]
        if len(matches) != 1:
            raise ValueError(f"test node {node!r} does not resolve uniquely in {test['path']!r}")
        scope = matches[0]
    if kind == "doctest":
        return _check_doctest(scope, test, source, location)
    assertions = [a for a in _assertions(scope) if a.lineno == test["assert_line"]]
    if len(assertions) != 1:
        raise ValueError("assert_line must identify one Python assert statement in the named test")
    return test


def attach_evidence(location: dict, document: dict | None, read_blob: Callable[[str], bytes]) -> dict:
    """Check bindings at the selected revision. Outcomes retain their reported standing."""
    if document is None:
        return {"status": "hmmm", "obligation": None, "observation": None,
                "hmmm": "Which declared obligation and test apply to this operator?"}
    _fields(document, {"schema", "subject", "obligation"}, {"observation"})
    subject = evidence_subject(location)
    if document["schema"] != SCHEMA:
        raise ValueError("unsupported operator evidence schema")
    given = document["subject"]
    _fields(given, set(subject))
    if any(type(given[k]) is not type(v) or given[k] != v for k, v in subject.items()):
        raise ValueError("evidence subject does not match the selected operator at this revision")
    obligation = document["obligation"]
    if not isinstance(obligation, str) or not obligation.strip():
        raise ValueError("obligation must contain a declared requirement")
    if "observation" not in document:
        return {"status": "declared", "obligation": obligation, "observation": None,
                "hmmm": "Which test detects a change at this occurrence?"}

    obs = document["observation"]
    _fields(obs, {"test", "baseline", "mutant", "mutation"})
    mutation = obs["mutation"]
    _fields(mutation, {"replacement", "mutant_sha256"})
    source = _blob(read_blob, subject["path"], subject["source_sha256"])
    if _mutant_digest(source, subject, mutation["replacement"]) != mutation["mutant_sha256"]:
        raise ValueError("mutant digest mismatch for the selected edit")
    test = _check_test(obs["test"], read_blob, location)
    expected_failure = "output-mismatch" if test.get("kind") == "doctest" else "assertion-failed"
    if obs["baseline"] != "passed" or obs["mutant"] != expected_failure:
        raise ValueError(f"expected a passing baseline and a mutant outcome of {expected_failure}")
    return {"status": "reported", "obligation": obligation, "observation": {**obs, "test": test},
            "hmmm": "The supplied report records the outcomes. This lookup did not run the test."}
