# ratios: loc_comments=109:8 imports_exports=4:1 calls_definitions=44:6
"""Create test candidates and inspect required declarations in a supplied MSDMD collection.

Use obligation_plan(collection, required_fields) with a schema-2 collection
and an optional list of FILE::BLOCK::ID::FIELD requirements. The function
only inspects supplied records. Candidate assertions and execution belong to
the consumer. Run python -m msdmd.obligation_plan against a checkout for CLI use.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from msdmd.parsers.universal import marker_for


def obligation_plan(collection, required_fields=()):
    """Return a read-only plan. Reject incompatible collections or selectors with ValueError."""
    if not isinstance(collection, dict):
        raise ValueError("collection must be an MSDMD schema-2 JSON object")
    if not isinstance(required_fields, (list, tuple)) or not all(isinstance(s, str) for s in required_fields):
        raise ValueError("required_fields must be a list of FILE::BLOCK::ID::FIELD strings")
    for name in ("source", "coverage"):
        if not isinstance(collection.get(name), dict):
            raise ValueError(f"collection.{name} must be an object")
    if not isinstance(collection["coverage"].get("block_adoption"), dict):
        raise ValueError("collection.coverage.block_adoption must identify the inspected blocks")
    for name in ("declarations", "discovery", "edges", "conflicts", "requirements", "diagnostics"):
        rows = collection.get(name)
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"collection.{name} must be a list of objects")
    try:
        return _plan(collection, required_fields)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"invalid MSDMD schema-2 record: {exc}") from exc


def _known(value):
    return bool(value and value.strip() and value.strip().casefold() != "hmmm")


def _selector(value):
    parts = value.split("::")
    if len(parts) != 4 or not all(part.strip() for part in parts):
        raise ValueError("expected FILE::BLOCK::ID::FIELD")
    return tuple(parts)


def _plan(collection, required_fields):
    """Return scoped candidates, explicit required-field results and native requirements."""
    if (collection["schema"], collection["schema_version"]) != (
        "the-interdependency.msdmd-collection", "2.0.0",
    ):
        raise ValueError("expected an MSDMD schema-2 collection")
    selected = collection["coverage"]["block_adoption"]
    if "CONTRACTS" not in selected:
        raise ValueError("collection did not inspect CONTRACTS")
    sources = {s["file"]: s for s in collection["discovery"] if s.get("entry_kind", "file") == "file"}
    by_owner = defaultdict(list)
    for entry in collection["declarations"]:
        by_owner[entry["file"], entry["block"], entry["id"]].append(entry)
    conflicts = {item["identity"] for item in collection["conflicts"]}
    incomplete_block_files = {
        diagnostic["source"]["file"] for diagnostic in collection["diagnostics"]
        if diagnostic["code"] in {"undecodable_block_source", "supplemental_comment_extraction_unavailable"}
    }

    def inspected(path, block):
        return (block in selected and sources.get(path, {}).get("status") == "supported"
                and path not in incomplete_block_files and marker_for(Path(path)) is not None)

    def identified(entry):
        source = entry["source"]
        path = entry["file"]
        return (entry["address"] not in conflicts and source["file"] == path
                and source["content_sha256"] == sources[path]["content_sha256"]
                and source["repository"] == collection["source"]["repository"]
                and source["revision"] == collection["source"]["revision"])

    active_witnesses = {
        entries[0]["address"] for (path, block, _), entries in by_owner.items()
        if block == "CHECKS" and len(entries) == 1 and inspected(path, block)
        and identified(entries[0]) and "deprecated" not in entries[0]["fields"]
    }
    witnesses = defaultdict(set)
    for edge in collection["edges"]:
        if (edge.get("source_block") == "CHECKS" and edge["kind"] == "claims_proves"
                and edge["target_resolution"] == "resolved-unique-entry-id"
                and edge["from"] in active_witnesses):
            witnesses[edge["to"]].add(edge["from"])

    candidates, unresolved = [], []
    for (path, block, _), entries in sorted(by_owner.items()):
        if block != "CONTRACTS":
            continue
        entry = entries[0]
        address, fields = entry["address"], entry["fields"]
        if len(entries) != 1 or not inspected(path, block) or not identified(entry):
            unresolved.append({"contract": address, "reason": "ambiguous identity, mismatched source, or incomplete extraction"})
        elif "deprecated" in fields:
            continue
        elif not all(_known(fields.get(key)) for key in ("given", "then")):
            unresolved.append({"contract": address, "reason": "missing or unresolved given/then"})
        else:
            candidates.append({
                "contract": address, "source": entry["source"], "given": fields["given"],
                "then": fields["then"], "declared_witnesses": sorted(witnesses[address]),
            })

    field_results = []
    for path, block, identifier, field in sorted({_selector(s) for s in required_fields}):
        entries = by_owner[path, block, identifier]
        value = entries[0]["fields"].get(field) if len(entries) == 1 else None
        if (not inspected(path, block) or len(entries) > 1
                or (entries and (not identified(entries[0]) or "deprecated" in entries[0]["fields"]))):
            status = "unresolved"
        elif value is None:
            status = "missing-in-selected-declaration"
        else:
            status = "declared" if _known(value) else "unresolved"
        field_results.append({
            "file": path, "block": block, "id": identifier, "field": field, "status": status,
            "value": value, "source_sha256": sources.get(path, {}).get("content_sha256"),
        })
    source_gaps = [issue for issue in collection["diagnostics"]
                   if issue["code"] == "required_source_not_supported"]
    return {
        "source": collection["source"], "execution": "not-run",
        "candidate_scope": "active supplemental CONTRACTS with explicit given/then",
        "witness_scope": "uniquely resolved CHECKS claims" if "CHECKS" in selected else "CHECKS not collected",
        "candidates": candidates, "unresolved_contracts": unresolved,
        "required_fields": field_results, "native_requirements": collection["requirements"],
        "required_source_gaps": source_gaps,
    }
# ratios: loc_comments=109:8 imports_exports=4:1 calls_definitions=44:6
