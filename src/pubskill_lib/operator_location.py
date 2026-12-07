"""Locate a Python comparison in one revision-bound source buffer."""

from __future__ import annotations

import ast
import hashlib
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
import re
import runpy
import tempfile


PROJECTOR_REVISION = "4efdbe850a2feed28edb2c1aae6ee5d7720c8083"
_PROJECTOR_FILES = {
    "module_projection.py": "e3f106f79a5856b8ef14d3aebd0fc295df29c5d52f01f75550032e2c08979fd9",
    "module-projection.schema.json": "4e973475096ba1f38de2cedadc6335af19d93ec6f7b6d591d832359a324d8eca",
    "python-module-reader.json": "c9cdc7dfe93cd7378820b37b25b672541c50faf8c42c41f36661fa55248dbadf",
}
_COMPARISONS = {
    ast.Lt: ("<", "less"),
    ast.LtE: ("<=", "less_equal"),
    ast.Eq: ("==", "equal"),
    ast.NotEq: ("!=", "unequal"),
    ast.Gt: (">", "greater"),
    ast.GtE: (">=", "greater_equal"),
}
# Each AST gap lies strictly between two operands. It may include grouping
# parentheses, comments and line continuations around the comparison token.
_GAP_TOKEN = re.compile(rb"\#[^\r\n]*|<=|>=|!=|==|<|>")
_PYTHON_NEWLINE = re.compile(rb"\r\n|\r|\n")


def _bundled_projector() -> Traversable:
    packaged = files("pubskill_lib") / "_projector" / "msdmd"
    if packaged.is_dir():
        return packaged
    # Editable installs load this module directly from the source layout.
    source = Path(__file__).resolve().parent.parent
    if source.name == "src":
        return source.parent / ".agents/skills/msdmd"
    raise ValueError("installed distribution lacks the canonical MSDMD projector")


def _project(source: bytes, projector: Traversable, repo: str, revision: str, path: str) -> list[dict]:
    # Use a private, byte-checked snapshot. Python never imports the checkout,
    # its bytecode cache, or any module from the inspected repository.
    with tempfile.TemporaryDirectory(prefix="pubskill-reader-") as temp:
        snapshot = Path(temp)
        for filename, expected in _PROJECTOR_FILES.items():
            try:
                content = (projector / filename).read_bytes()
            except OSError as exc:
                raise ValueError(f"cannot read canonical projector input {filename}: {exc}") from exc
            if hashlib.sha256(content).hexdigest() != expected:
                raise ValueError(f"canonical projector input {filename} differs from {PROJECTOR_REVISION}")
            (snapshot / filename).write_bytes(content)
        reader = runpy.run_path(str(snapshot / "module_projection.py"), run_name=snapshot.name)
        return reader["project_python_bytes"](source, source_path=path, repo=repo, revision=revision)


def _function_scope(node: ast.AST, parents: dict) -> ast.FunctionDef | ast.AsyncFunctionDef:
    """Return the nearest named function whose body owns this expression."""
    while node in parents:
        parent = parents[node]
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node in parent.body:
                return parent
            break
        if isinstance(parent, (ast.ClassDef, ast.Lambda)):
            break
        node = parent
    raise ValueError("comparison is outside a named function or method body")


def _find_comparison(
    tree: ast.Module, data: bytes, starts: list[int], selected: int,
) -> tuple[ast.Compare, dict]:
    def bounds(node: ast.expr) -> tuple[int, int]:
        return (
            starts[node.lineno - 1] + node.col_offset,
            starts[node.end_lineno - 1] + node.end_col_offset,
        )

    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        left = node.left
        for op, right in zip(node.ops, node.comparators):
            left_start, left_end = bounds(left)
            right_start, right_end = bounds(right)
            if left_end <= selected < right_start and type(op) in _COMPARISONS:
                spelling, operation = _COMPARISONS[type(op)]
                for match in _GAP_TOKEN.finditer(data, left_end, right_start):
                    if match.start() <= selected < match.end() and match.group() == spelling.encode():
                        return node, {
                            "spelling": spelling,
                            "operation": operation,
                            "left": data[left_start:left_end].decode(),
                            "right": data[right_start:right_end].decode(),
                            "decoded_utf8_span": [match.start(), match.end()],
                        }
            left = right
    raise ValueError("select a Python comparison token (<, <=, ==, !=, >, >=) in a named function body")


def locate(source: bytes, *, repo: str, revision: str, path: str, line: int,
           column: int, skill_lib: str | Path | None = None) -> dict:
    """Select an operator by 1-based Unicode character coordinates in the Git blob.

    The caller supplies bytes and provenance from the same Git revision. Columns
    are exclusive at the end. decoded_utf8_span addresses the decoded source
    re-encoded as UTF-8, following the native MSDMD projection convention.
    """
    projector = _bundled_projector() if skill_lib is None else Path(skill_lib) / "msdmd"
    records = _project(source, projector, repo, revision, path)
    header = records[0]
    if header["status"] != "complete":
        raise ValueError(f"canonical Python projection failed: {', '.join(header['hmmm'])}")
    decoded = source.decode(header["source_encoding"])
    data = decoded.encode("utf-8")
    starts = [0, *(m.end() for m in _PYTHON_NEWLINE.finditer(data))]
    if not 1 <= line <= len(starts):
        raise ValueError("line is outside the source")
    line_start = starts[line - 1]
    line_end = starts[line] if line < len(starts) else len(data)
    line_text = data[line_start:line_end].decode().rstrip("\r\n")
    if not 1 <= column <= len(line_text):
        raise ValueError("column is outside the source line")
    selected = line_start + len(line_text[:column - 1].encode("utf-8"))
    tree = ast.parse(decoded, filename=path, type_comments=True)
    node, operator = _find_comparison(tree, data, starts, selected)
    start, end = operator["decoded_utf8_span"]
    operator.update({
        "line": line,
        "column": len(data[line_start:start].decode()) + 1,
        "end_column": len(data[line_start:end].decode()) + 1,
    })

    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    function = _function_scope(node, parents)
    first_line = min([function.lineno, *(item.lineno for item in function.decorator_list)])
    function_end = starts[function.end_lineno - 1] + function.end_col_offset
    symbols = [
        row for row in records if row["record_type"] == "symbol"
        and row["source_span"]["start"]["line"] == first_line
        and row["source_span"]["end"]["byte"] == function_end
        and row["qualified_name"].split(".")[-1] == function.name
    ]
    if len(symbols) != 1:
        raise ValueError("canonical projection did not identify one owning function")
    symbol = symbols[0]
    if sum(row.get("id") == symbol["id"] for row in records) != 1:
        raise ValueError("canonical projection returned an ambiguous owning symbol ID")
    documents = [
        row for row in records
        if row.get("attachment") == "native_docstring" and row["subject"] == symbol["id"]
    ]
    if len(documents) > 1:
        raise ValueError("canonical projection returned multiple docstrings for the owning symbol")
    documentation = documents[0] if documents else None
    return {
        "repo": repo,
        "revision": revision,
        "path": path,
        "source_sha256": header["source_sha256"],
        "owner": symbol["id"],
        "symbol": symbol,
        "operator": operator,
        "docstring": documentation["text"] if documentation else None,
        "documentation": documentation,
        "projector_revision": PROJECTOR_REVISION,
        "projection": header,
    }
