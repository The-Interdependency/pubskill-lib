"""Use UCHC source and binding records as inputs to the repository audit."""

from __future__ import annotations

from bisect import bisect_right
from functools import lru_cache
from hashlib import sha256
from importlib import import_module
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import PurePosixPath
import re
from tokenize import detect_encoding
from typing import NamedTuple
from types import ModuleType


class Runtime(NamedTuple):
    construction: ModuleType
    trees: ModuleType
    halving: ModuleType
    version: str


def probe_runtime():
    import uchc_construction
    from uchc_construction import ordered_tree
    import uchc_halving

    installed = version("uchc")
    if installed != "0.2.0a13":
        raise ValueError(f"required UCHC 0.2.0a13, found {installed}")
    # Exercise the pinned UCNS producer even on an empty checkout.
    probe = uchc_halving.construct_text("x", source="skill-lib.audit/runtime")
    if tuple(uchc_halving.replay_closed(uchc_halving.closed_record(probe)).recover()) != ("x",):
        raise ValueError("UCHC runtime probe did not recover its input")
    return Runtime(uchc_construction, ordered_tree, uchc_halving, installed)


NATIVE = {
    ".c": ("c_gonol", "uint_function"),
    **dict.fromkeys((".cpp", ".cc", ".cxx"), ("cpp_gonol", "int_main")),
    ".java": ("java_gonol", "int_method"), ".rs": ("rust_gonol", "u32_function"),
}
LANGUAGES = {".py": "python", ".pyw": "python", ".ts": "typescript", ".mts": "typescript",
             ".cts": "typescript", ".rb": "ruby", ".f": "fortran", ".f90": "fortran"}
CALL_PROFILE = "skill-lib.repository-audit/call-sites/1"


@lru_cache(maxsize=2048)
def _read_scalar(runtime, language, char):
    if language == "unicode":
        # JS, JSX and TSX have no dedicated language void in the pinned catalog.
        halving = runtime.halving
        node = halving.replay_closed(halving.closed_record(halving.construct_text(char, source="skill-lib.audit/unicode")))
        return "".join(node.recover()), node.receipt
    owner = runtime.construction
    glyph = owner.recover_glyph(owner.LanguageVoid(language)[char].record())
    if glyph.language != language:
        raise ValueError("UCHC replay returned a foreign language slot")
    return glyph.identity.participants[1].identity, glyph.identity.receipt


def _replayed_text(runtime, data, encoding, language):
    text = data.decode(encoding)
    slots = {char: _read_scalar(runtime, language, char) for char in set(text)}
    recovered_text = "".join(slots[char][0] for char in text)
    if recovered_text != text:
        raise ValueError("UCHC source occurrence replay differs from acquired bytes")
    # This digest indexes the ordered producer roots; it is not a new UCHC closure.
    digest = sha256()
    roots = {char: bytes.fromhex(row[1]) for char, row in slots.items()}
    for char in text:
        digest.update(roots[char])
    receipt = {"profile": "ordered-replayed-scalar-slots/1", "language": language,
               "occurrences": len(text), "occurrence_roots_sha256": digest.hexdigest()}
    recovered = recovered_text.encode(encoding)
    if recovered != data:
        # A stateful codec can have several byte spellings for the same scalar sequence.
        # Preserve the original byte choices through a second, reversible U+0000..U+00FF tape.
        recovered, byte_receipt = _replayed_text(runtime, data, "latin-1", "unicode")
        receipt["byte_spelling_roots_sha256"] = byte_receipt["occurrence_roots_sha256"]
    return recovered, receipt


def _binding_edges(graph, file, record, key, text):
    binding = record[key]
    scope = binding.get("function") or binding.get("name") or "main"
    if key == "int_method":
        scope = binding["class"] + "." + binding["method"]
    identifier = file + "::" + scope
    spans = binding.get("token_spans", binding.get("token_occurrences"))
    starts = [m.end() for m in re.finditer(r"\r\n|\r|\n", text)]

    def line(token):
        first = spans[token][0]
        offset = first if isinstance(first, int) else first[0]
        return 1 + bisect_right(starts, offset)

    def write_port(token):
        return f"{identifier}#write:{token}"

    graph.function(identifier, file, line(0))
    for event in binding["events"]:
        for read in event["reads"]:
            graph.consume(identifier, write_port(read["write"]), "reaching_write", file, line(read["token"]))
            graph.consumes[-1].update(token=read["token"], declaration_token=read["declaration"],
                                     write_token=read["write"], uchc_frame=event["frame"])
        if "target" in event:
            graph.emit(identifier, write_port(event["target"]), "binding_write", file, line(event["target"]))
            graph.emits[-1].update(token=event["target"], declaration_token=event["declaration"],
                                   uchc_frame=event["frame"])
        if event["kind"] in ("return", "tail"):
            graph.emit(identifier, identifier + "#return", "return", file, line(event["tokens"][0]))
            graph.emits[-1].update(uchc_frame=event["frame"], value=event["value"])
    graph.analyzed(file)


class AuditSource:
    """Replay one acquired file at a time and retain reproducible source evidence."""

    extensions = NATIVE.keys() | {".rb", ".f", ".f90"}

    def __init__(self):
        self.files = {}
        self.failures = []
        self.runtime = None
        try:
            self.runtime = probe_runtime()
        except Exception as exc:
            self.failure("uchc_runtime", exc)

    def failure(self, stage, exc, **location):
        self.failures.append({"stage": stage, "error_type": type(exc).__name__,
                              "reason": str(exc), **location})

    def read(self, file, data, graph):
        row = self.files[file] = {"source_sha256": sha256(data).hexdigest(), "status": "pending"}
        if self.runtime is None:
            row["status"] = "runtime_unavailable"
            graph.gap(file, None, "required UCHC runtime unavailable")
            return None
        try:
            return self._read(file, data, graph, row)
        except Exception as exc:
            stage = "binding_replay" if row["status"] == "source_replayed" else "source_replay"
            if stage == "source_replay":
                row["status"] = "source_failed"
            else:
                row["binding_status"] = "failed"
            self.failure(stage, exc, file=file)
            graph.gap(file, None, f"UCHC {stage}: {exc}")
            return None

    def _read(self, file, data, graph, row):
        suffix = PurePosixPath(file).suffix.lower()
        if suffix in NATIVE:
            module_name, key = NATIVE[suffix]
            owner = import_module(module_name)
            record = owner.construct(data, source_id=file)
            recovered = owner.replay(record, original=data)
            if recovered != data:
                raise ValueError("UCHC native source replay differs from acquired bytes")
            row.update(status="source_replayed", profile=record["profile"], receipt=record["receipt"])
            bound = owner.construct(recovered, source_id=file, bindings=True)
            verified = owner.replay(bound, original=data)
            if verified != data:
                raise ValueError("UCHC binding replay differs from acquired bytes")
            # Publish a complete frame only after every binding event has been decoded.
            frame = type(graph)()
            _binding_edges(frame, file, bound, key, verified.decode("utf-8"))
            graph.functions.extend(frame.functions)
            graph.consumes.extend(frame.consumes)
            graph.emits.extend(frame.emits)
            graph.analyzed(file)
            row.update(binding_status="replayed", binding_profile=bound[key]["profile"],
                       binding_receipt=bound["receipt"])
            return None
        language = LANGUAGES.get(suffix, "unicode")
        row["language"] = language
        encoding = detect_encoding(BytesIO(data).readline)[0] if language == "python" else "utf-8"
        recovered, receipt = _replayed_text(self.runtime, data, encoding, language)
        row.update(receipt, status="source_replayed", encoding=encoding)
        if language in ("ruby", "fortran"):
            graph.gap(file, None, "physical source replayed; no function-flow reader configured")
            return None
        return recovered

    def evidence(self):
        status = "complete"
        if self.failures:
            status = ("partial" if any(r["status"] == "source_replayed" for r in self.files.values())
                      else "failed")
        return {"package": "uchc", "required": True, "status": status,
                "version": self.runtime.version if self.runtime else None,
                "ucns_commit": self.runtime.halving.UCNS_COMMIT if self.runtime else None,
                "files": self.files, "failures": self.failures}


def replay_calls(graphs, checkout, source):
    """Project calls from replayed directed tuples bound to this checkout and symbol table."""
    symbols = sorted(fn["id"] for fn in graphs["functions"])
    ids = {name: i for i, name in enumerate(symbols)}
    namespace = sha256(json.dumps([checkout, symbols], ensure_ascii=True,
                                  separators=(",", ":")).encode()).hexdigest()
    profile = CALL_PROFILE + "/" + namespace
    rows = []
    site_index = 0
    for edge in graphs["consumes"]:
        if edge["kind"] not in {"call", "call_target"}:
            continue
        # The site index preserves multiple observations on the same source line.
        site = site_index
        site_index += 1
        try:
            expected = (ids[edge["to"]], ids[edge["from"]], edge["line"], site)
            packet = source.runtime.trees.close_tree(expected, profile)
            actual = source.runtime.trees.recover_tree(packet, profile)
            if actual != expected or any(type(i) is not int for i in actual):
                raise ValueError("UCHC replay differs from the observed call site")
            root = packet["closed_receipt"]
        except Exception as exc:
            source.failure("call_replay", exc, file=edge["file"], line=edge["line"], site=site,
                           caller=edge["to"], callee=edge["from"])
            edge["call_replay"] = "failed"
            continue
        caller, callee, line, site = actual
        rows.append({"caller": symbols[caller], "callee": symbols[callee], "line": line,
                     "site": site, "uchc_root": root})
    return rows, {"profile": profile, "symbols": symbols,
                  "tuple_fields": ["caller_index", "callee_index", "line", "site"]}
