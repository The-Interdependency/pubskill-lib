"""Build two directed graphs from function bodies in a local source tree."""

import os
from pathlib import Path
import stat

from .audit_uchc import AuditSource, replay_calls
from .javascript_flow import analyze_javascript
from .python_flow import analyze_python

PYTHON = {".py", ".pyw"}
JAVASCRIPT = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
OTHER_SOURCE = {
    ".bash", ".bat", ".c", ".cc", ".clj", ".cpp", ".cs", ".cxx", ".dart",
    ".ex", ".exs", ".f", ".f90", ".go", ".h", ".hh", ".hpp", ".hs", ".java",
    ".jl", ".kt", ".kts", ".lua", ".m", ".mm", ".php", ".pl", ".ps1",
    ".r", ".rb", ".rs", ".scala", ".sh", ".sql", ".swift", ".vue", ".zig",
}
SKIP_DIRECTORIES = {".git", ".hg", ".svn", ".venv", "node_modules", "__pycache__"}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024


class FunctionGraphs:
    def __init__(self):
        self.functions = []
        self.consumes = []
        self.emits = []
        self.files = set()
        self.gaps = []
        self.excluded = []

    def function(self, identifier, file, line):
        self.functions.append({"id": identifier, "file": file, "line": line})

    def consume(self, function_id, endpoint, kind, file, line, *, expression=None):
        self._edge(self.consumes, endpoint, function_id, kind, file, line, expression)

    def emit(self, function_id, endpoint, kind, file, line, *, expression=None):
        self._edge(self.emits, function_id, endpoint, kind, file, line, expression)

    @staticmethod
    def _edge(edges, source, target, kind, file, line, expression):
        edge = {"from": source, "to": target, "kind": kind, "file": file, "line": line}
        if expression is not None:
            edge["expression"] = expression
        edges.append(edge)

    def analyzed(self, file):
        self.files.add(file)

    def gap(self, file, line, reason):
        self.gaps.append({"file": file, "line": line, "reason": reason})

    def report(self):
        def location(record):
            return record["file"], record["line"] or 0

        return {
            "functions": sorted(self.functions, key=location),
            "consumes": sorted(self.consumes, key=location),
            "emits": sorted(self.emits, key=location),
            "coverage": {
                "analyzed": sorted(self.files),
                "unresolved": sorted(self.gaps, key=location),
                "excluded_directories": sorted(self.excluded),
            },
        }


def _read_source(path, root, remaining, max_file_bytes):
    """Read only a regular source file within the audit root."""
    if path.resolve(strict=True) != path:
        raise ValueError("source symlink is outside traversal scope")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode):
            raise ValueError("source is not a regular file")
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(root) or not os.path.samestat(opened, path.stat()):
            raise ValueError("source changed during acquisition")
        limit = min(remaining, max_file_bytes)
        if opened.st_size <= limit:
            data = stream.read(limit + 1)
            if len(data) <= limit:
                return data
        raise ValueError("source exceeds --max-file-bytes or remaining --max-total-bytes")


def collect_graphs(root, max_file_bytes=MAX_FILE_BYTES, max_total_bytes=MAX_TOTAL_BYTES, *, exclude_files=(), checkout=None):
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("source graph target must be a directory")
    if min(max_file_bytes, max_total_bytes) < 1:
        raise ValueError("source byte limits must be positive")
    graph = FunctionGraphs()
    source = AuditSource()
    python, javascript = {}, {}
    remaining = max_total_bytes

    def walk_error(error):
        file = Path(error.filename).relative_to(root).as_posix()
        graph.gap(file, None, f"directory unreadable ({type(error).__name__})")

    for directory, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        base = Path(directory)
        keep = []
        for name in sorted(dirs):
            path = base / name
            rel = path.relative_to(root).as_posix()
            if name in SKIP_DIRECTORIES:
                graph.excluded.append(rel)
            elif path.is_symlink():
                graph.gap(rel, None, "directory symlink was not traversed")
            else:
                keep.append(name)
        dirs[:] = keep
        for name in sorted(files):
            path = base / name
            ext = path.suffix.lower()
            rel = path.relative_to(root).as_posix()
            if rel in exclude_files:
                continue
            if ext == ".pyi" or name.lower().endswith((".d.ts", ".d.mts", ".d.cts")):
                graph.gap(rel, None, "declarations only; function bodies unavailable")
                continue
            extra_source = ext in source.extensions
            if ext not in PYTHON and ext not in JAVASCRIPT and not extra_source:
                if ext in OTHER_SOURCE:
                    graph.gap(rel, None, f"no function-body reader for {ext}")
                continue
            try:
                data = _read_source(path, root, remaining, max_file_bytes)
            except (OSError, ValueError, RuntimeError) as error:
                reason = str(error) if isinstance(error, ValueError) else type(error).__name__
                graph.gap(rel, None, f"source unavailable: {reason}")
                continue
            remaining -= len(data)
            data = source.read(rel, data, graph)
            if data is None:
                continue
            sources = python if ext in PYTHON else javascript
            sources[rel] = data

    analyze_python(python, graph)
    if javascript:
        analyze_javascript(javascript, graph)
    result = graph.report()
    scope_flow_edges(result)
    identity = checkout if checkout is not None else sorted(
        (file, row["source_sha256"]) for file, row in source.files.items())
    calls, index = replay_calls(result, identity, source)
    result["uchc"] = {**source.evidence(), "call_index": index}
    result["replayed_calls"] = calls
    return result


def scope_flow_edges(graphs):
    """Label function ports, module state and call-site evidence with their source file scope."""
    owners = {fn["id"]: fn["file"] for fn in graphs["functions"]}
    for file in graphs["coverage"]["analyzed"]:
        owners[file] = file
        owners[file + "::<module>"] = file
    for side, end in (("consumes", "from"), ("emits", "to")):
        for edge in graphs[side]:
            endpoint = edge[end]
            owner = owners.get(endpoint)
            if owner is None:
                # A path can itself contain '#'. Only cut at a known owner boundary.
                pos = endpoint.find("#")
                while pos >= 0:
                    candidate = owners.get(endpoint[:pos])
                    if candidate is not None:
                        owner = candidate
                    pos = endpoint.find("#", pos + 1)
            if owner is None:
                scope = "external_or_unresolved"
            elif owner == edge["file"]:
                scope = "intrafile"
            else:
                scope = "interfile"
            edge.update(scope=scope, endpoint_file=owner)
