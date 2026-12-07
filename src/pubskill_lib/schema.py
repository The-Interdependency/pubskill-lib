"""Findings schema for pubskill-lib.

The schema is a public contract. The CLI writes it and the fixture test
compares against it. Absence of a finding is not health.
"""

from collections import Counter
from pathlib import PurePosixPath, PureWindowsPath

SCHEMA_VERSION = 1
TOOL = "pubskill-lib"

SURFACES = ("docs", "ci", "deps", "identity", "tests")
CLASSES = ("defect", "environment", "external", "policy", "hmmm")
OWNERS = ("repository", "environment", "external", "policy", "hmmm")


def new_document(source_pin, target_path):
    """Return an empty, schema-valid findings document."""
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "source_pin": source_pin,
        "target": {
            "path": str(target_path),
            "commit": "hmmm",
            "remote": "hmmm",
            "dirty": False,
        },
        "surfaces": [],
        "findings": [],
        "hmmm": [],
    }


def validate_finding(finding):
    if not isinstance(finding, dict):
        raise ValueError("finding must be an object")
    for key in ("id", "surface", "claim", "evidence", "class", "owner"):
        if key not in finding:
            raise ValueError(f"finding missing key: {key}")
    if finding["surface"] not in SURFACES:
        raise ValueError(f"unknown surface: {finding['surface']}")
    if finding["class"] not in CLASSES:
        raise ValueError(f"unknown class: {finding['class']}")
    if finding["owner"] not in OWNERS:
        raise ValueError(f"unknown owner: {finding['owner']}")
    if not isinstance(finding.get("verified", False), bool):
        raise ValueError("verified must be boolean")
    return finding


def supported_script_source(source):
    if not isinstance(source, str):
        return False
    path = PurePosixPath(source)
    windows_path = PureWindowsPath(source)
    return (path.suffix == ".py" and not path.is_absolute()
            and not windows_path.anchor and ".." not in windows_path.parts)


def _validate_python_entry(name, entry):
    status = entry.get("status")
    if status not in ("function_declared", "attribute_absent", "module_source_absent", "unresolved", "invalid_target"):
        raise ValueError(f"unknown python_scripts entry status for {name!r}")
    if "target" not in entry or (entry["target"] is not None and not isinstance(entry["target"], str)):
        raise ValueError(f"python_scripts entry {name!r} needs a target string or null")
    if status in ("function_declared", "attribute_absent", "module_source_absent") and not entry["target"]:
        raise ValueError(f"python_scripts entry {name!r} needs the declared target")
    if "source" in entry:
        if not supported_script_source(entry["source"]):
            raise ValueError(f"python_scripts entry {name!r} source must be a repository-relative Python path")
    elif status in ("function_declared", "attribute_absent"):
        raise ValueError(f"python_scripts entry {name!r} needs the inspected source")
    if "reason" in entry and not isinstance(entry["reason"], str):
        raise ValueError(f"python_scripts entry {name!r} reason must be a string")


def _validate_package_entry(name, entry, finding_id_counts):
    if set(entry) != {"status", "finding_ids"} or entry["status"] not in ("declared", "unresolved", "invalid_command"):
        raise ValueError(f"package_scripts entry {name!r} must contain a declaration status and finding_ids")
    ids = entry["finding_ids"]
    if not isinstance(ids, list) or any(not isinstance(key, str) or not key for key in ids):
        raise ValueError(f"package_scripts entry {name!r} finding_ids must be an array of nonempty strings")
    if len(set(ids)) != len(ids) or any(finding_id_counts[key] != 1 for key in ids):
        raise ValueError(f"package_scripts entry {name!r} finding_ids must uniquely identify report findings")


def _script_entries(record, field, source):
    """Validate manifest coverage before yielding declarations for their language-specific checks."""
    if not isinstance(record, dict) or record.get("source") != source:
        raise ValueError(f"{field} must identify {source}")
    manifest, status = record.get("manifest"), record.get("status")
    allowed = {
        "absent": ("not_applicable",),
        "unreadable": ("unresolved",),
        "invalid": ("unresolved",),
        "parsed": ("inspected", "unresolved"),
    }
    if not isinstance(manifest, str) or status not in allowed.get(manifest, ()):
        raise ValueError(f"{field} manifest and inspection status are inconsistent")
    if "reason" in record and not isinstance(record["reason"], str):
        raise ValueError(f"{field} reason must be a string")
    if status == "unresolved" and not record.get("reason", "").strip():
        raise ValueError(f"unresolved {field} needs a reason")
    if "entries" not in record:
        raise ValueError(f"{field} needs an explicit entries field")
    entries = record["entries"]
    if status == "inspected":
        if not isinstance(entries, dict):
            raise ValueError(f"inspected {field} needs an object of entries")
        for name, entry in entries.items():
            if not isinstance(name, str) or not isinstance(entry, dict):
                raise ValueError(f"each {field} entry must map a command name to an object")
            yield name, entry
    elif entries is not None:
        raise ValueError(f"{field} entries must be null until declarations are inspected")


def _graph_list(record, key):
    if not isinstance(record, dict) or not isinstance(record.get(key), list):
        raise ValueError(f"function_graphs needs a list for {key}")
    return record[key]


def _graph_text(record, key):
    if not isinstance(record, dict) or not isinstance(record.get(key), str) or not record[key].strip():
        raise ValueError(f"function_graphs needs a nonempty string for {key}")
    return record[key]


def _graph_path(value, *, allow_root=False):
    # Graph paths use POSIX separators on every host. A backslash or colon
    # may be part of a real source filename on a POSIX checkout.
    if not isinstance(value, str) or not value or "\0" in value:
        raise ValueError("function_graphs needs a repository-relative source path")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or (not path.parts and not allow_root):
        raise ValueError(f"invalid repository-relative graph path: {value!r}")
    return value


def _graph_location(record, *, gap=False):
    if not isinstance(record, dict) or "line" not in record:
        raise ValueError("function_graphs location needs a file and line")
    line = record["line"]
    if not (gap and line is None) and (type(line) is not int or line < 1):
        raise ValueError("function_graphs source lines start at 1")
    return _graph_path(record.get("file"), allow_root=gap and line is None)


def _validate_function_graphs(graphs):
    if not isinstance(graphs, dict):
        raise ValueError("function_graphs must be an object")
    coverage = graphs.get("coverage")
    analyzed = {_graph_path(path) for path in _graph_list(coverage, "analyzed")}
    if len(analyzed) != len(coverage["analyzed"]):
        raise ValueError("function_graphs coverage repeats an analyzed source")
    for gap in _graph_list(coverage, "unresolved"):
        _graph_location(gap, gap=True)
        _graph_text(gap, "reason")

    functions = {}
    for function in _graph_list(graphs, "functions"):
        file = _graph_location(function)
        identifier = _graph_text(function, "id")
        if file not in analyzed or identifier in functions:
            raise ValueError("function_graphs needs unique function IDs in analyzed files")
        functions[identifier] = file

    for graph_name, owner_key in (("consumes", "to"), ("emits", "from")):
        for edge in _graph_list(graphs, graph_name):
            file = _graph_location(edge)
            for field in ("from", "to", "kind"):
                _graph_text(edge, field)
            if "expression" in edge:
                _graph_text(edge, "expression")
            if functions.get(edge[owner_key]) != file:
                raise ValueError(f"{graph_name} edge must identify its owning function and source file")


def validate_document(document):
    if not isinstance(document, dict):
        raise ValueError("document must be an object")
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported schema_version")
    if document.get("tool") != TOOL:
        raise ValueError("unsupported tool")
    if not isinstance(document.get("target"), dict):
        raise ValueError("target must be an object")
    for key in ("path", "commit", "remote"):
        if key not in document["target"]:
            raise ValueError(f"target missing key: {key}")
    if not isinstance(document.get("surfaces"), list):
        raise ValueError("surfaces must be a list")
    if not isinstance(document.get("findings"), list):
        raise ValueError("findings must be a list")
    for finding in document["findings"]:
        validate_finding(finding)
    if not isinstance(document.get("hmmm"), list):
        raise ValueError("hmmm must be a list")
    if "function_graphs" in document:
        _validate_function_graphs(document["function_graphs"])
    if "python_scripts" in document:
        for name, entry in _script_entries(document["python_scripts"], "python_scripts", "pyproject.toml"):
            _validate_python_entry(name, entry)
    if "package_scripts" in document:
        finding_id_counts = Counter(f["id"] for f in document["findings"] if isinstance(f["id"], str))
        for name, entry in _script_entries(document["package_scripts"], "package_scripts", "package.json"):
            _validate_package_entry(name, entry, finding_id_counts)
    return document
