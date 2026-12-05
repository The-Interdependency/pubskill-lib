"""Interpret one located Python comparison in a caller-declared UCHC profile.

A reading describes the selected relation under the supplied bindings. Python's
runtime dispatch, other links of a comparison chain, and the containing
function's return value are outside that claim. Target code is never evaluated.
"""
from __future__ import annotations

import ast


COMPARISONS = frozenset(("<", "<=", "==", "!=", ">=", ">"))


def _operand(source: str) -> tuple[str, str]:
    """Return a Python binding name or an exact literal in UCHC notation."""
    node = ast.parse(source.strip(), mode="eval").body
    if isinstance(node, ast.Name):
        return "name", node.id
    if isinstance(node, ast.Constant) and type(node.value) is bool:
        return "literal", str(node.value)
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        sign = -1 if isinstance(node.op, ast.USub) else 1
        node = node.operand
    if isinstance(node, ast.Constant) and type(node.value) is int:
        # Bound conversion before converting arbitrarily large Python hex literals.
        if node.value.bit_length() > 4096:
            raise OverflowError("Integer literal exceeds the UCHC rational component limit.")
        return "literal", str(sign * node.value)
    raise ValueError("The bridge accepts Python names, integer literals, and Boolean literals.")


def read_comparison(location: dict, *, profile: str | None = None,
                    bindings: dict | None = None) -> dict:
    """Join a source location to UCHC's replayable reading of its two operands.

    Binding keys are Python identifiers. For example, score <= 10 accepts
    profile='rational', bindings={'score': 10}. A UCHC span is relative to
    reading.source. The anchor retains the file coordinates of the operator.
    """
    occurrence = location["operator"]
    anchor = {k: location[k] for k in ("repo", "revision", "path", "source_sha256", "owner")}
    anchor.update({k: occurrence[k] for k in ("line", "column", "end_column", "spelling")})
    operands = {side: occurrence[side] for side in ("left", "right")}
    out = {"anchor": anchor, "operands": operands}
    spelling = occurrence["spelling"]
    if spelling not in COMPARISONS:
        return {**out, "status": "unsupported", "reason": "Choose a Python value comparison."}
    parsed = {}
    for side, source in operands.items():
        try:
            parsed[side] = _operand(source)
        except (SyntaxError, ValueError, RecursionError) as error:
            return {**out, "status": "unsupported", "operand": side, "reason": str(error)}
        except OverflowError as error:
            return {**out, "status": "limit", "operand": side, "reason": str(error)}

    # Python normalizes identifiers (e.g. K to K). Keep the written name in
    # questions while treating both spellings as one variable in a reading.
    source_names = {operands[side]: name for side, (kind, name) in parsed.items() if kind == "name"}
    names = list(dict.fromkeys(source_names.values()))
    spellings = {name: name for name in names} | source_names
    bindings = {} if bindings is None else bindings
    if type(bindings) is not dict or any(name not in spellings for name in bindings):
        return {**out, "status": "invalid",
                "reason": f"Supply bindings keyed by the selected Python names {list(source_names)!r}."}
    canonical_bindings = {spellings[key]: value for key, value in bindings.items()}
    if len(canonical_bindings) != len(bindings):
        return {**out, "status": "invalid", "reason": "Two binding keys name the same Python variable."}
    try:
        from uchc_operators import definitions, resolve
    except ModuleNotFoundError as error:
        if error.name != "uchc_operators":
            raise
        return {**out, "status": "unavailable", "reason": "Install the UCHC operators dependency."}

    # Python names such as 'true' and 'xor' are reserved tokens in UCHC.
    # Rename every variable together in this case so user names cannot collide.
    catalog = {p: definitions(p) for p in ("rational", "boolean")}
    reserved = {alias for table in catalog.values() for op in table for alias in op["aliases"]}
    reserved.update(("true", "false", "True", "False"))
    rename = any(name in reserved for name in names)
    aliases = {name: f"operand_{index}" if rename else name for index, name in enumerate(names)}
    left, right = (aliases[text] if kind == "name" else text for kind, text in parsed.values())
    reading_source = f"{left} {spelling} {right}"
    try:
        reading = resolve(reading_source, profile=profile,
                          bindings={aliases[name]: value for name, value in canonical_bindings.items()})
    except (TypeError, ValueError) as error:
        return {**out, "status": "invalid", "reason": str(error)}

    out.update(status=reading["status"], reading=reading)
    binding_names = {source: aliases[name] for source, name in source_names.items()}
    if any(source != alias for source, alias in binding_names.items()):
        out["binding_names"] = binding_names
    if profile in catalog:
        definition = next((op for op in catalog[profile] if spelling in op["aliases"]), None)
        if definition:
            out["definition"] = definition
    if "question" in reading:
        question = dict(reading["question"])
        for name, alias in binding_names.items():
            if question["field"] == f"bindings.{alias}":
                question["field"] = f"bindings.{name}"
                if alias != name:
                    question["text"] = f"What value does {name!r} have in the {profile} profile?"
                break
        out["question"] = question
    for field in ("value", "reason"):
        if field in reading:
            out[field] = reading[field]
    return out
