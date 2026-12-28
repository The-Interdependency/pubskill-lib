"""Bounded regression checks for the METAPAT publication and offline exporter."""
from pathlib import Path
import copy
import io
import json
import py_compile
import tempfile
import zipfile

from pubskill_lib.metapat_bundle import (
    BundleError, PACKET, default_root, main, read_files,
    sha256, verify, write_file, zip_bytes,
)
from pubskill_lib.fill import FillError, write_output


def refused(operation):
    try:
        operation()
    except (BundleError, FillError):
        return
    raise AssertionError("operation accepted invalid material")


def main_check():
    original = verify(default_root())
    manifest = json.loads(original["bundle.json"])
    export = json.loads(original["EXPORT_SOURCE.json"])
    for name in manifest["packet_sources"]:
        marker = f"<!-- BEGIN EXACT SOURCE: {name} -->\n".encode()
        segment = original[PACKET].split(marker)
        assert len(segment) == 2, name
        expected = original["source/" + name]
        assert segment[1][:len(expected)] == expected, name
    first_zip = zip_bytes(original)
    assert first_zip == zip_bytes(dict(reversed(list(original.items()))))
    with zipfile.ZipFile(io.BytesIO(first_zip)) as archive:
        assert {name.removeprefix("metapat-agent/"): archive.read(name)
                for name in archive.namelist()} == original
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        bundle = base / "bundle"
        assert write_output(bundle, original, force=False) == "written"
        assert write_output(bundle, original, force=False) == "unchanged"
        assert verify(bundle) == original

        # Same-length mutation, omission, addition, guide drift and packet drift.
        for name in ("source/AXIOMS.md", "AGENTS.md", PACKET):
            file = bundle / name
            data = file.read_bytes()
            file.write_bytes(b"X" + data[1:])
            refused(lambda: verify(bundle))
            file.write_bytes(data)
        file = bundle / "source/AXIOMS.md"
        file.unlink()
        refused(lambda: verify(bundle))
        file.write_bytes(original["source/AXIOMS.md"])
        extra = bundle / "source/ADDITION.md"
        extra.write_text("not canon")
        refused(lambda: verify(bundle))
        extra.unlink()
        extra.symlink_to(bundle / "source/AXIOMS.md")
        refused(lambda: verify(bundle))
        extra.unlink()

        # Alter both local manifests: semantic completeness/order
        # must still be checked rather than trusting self-consistent hashes.
        for mutation in ("omit", "duplicate", "reorder", "traverse", "bad-pin"):
            changed = copy.deepcopy(manifest)
            if mutation == "omit":
                changed["reading_order"].pop()
            elif mutation == "duplicate":
                changed["reading_order"][-1] = changed["reading_order"][0]
            elif mutation == "reorder":
                changed["sources"][0], changed["sources"][1] = changed["sources"][1], changed["sources"][0]
            elif mutation == "traverse":
                changed["sources"][0]["path"] = "../AXIOMS.md"
            else:
                changed["source"]["commit"] = "main"
            data = json.dumps(changed).encode()
            modified_export = copy.deepcopy(export)
            modified_export["files"]["bundle.json"] = sha256(data)
            (bundle / "bundle.json").write_bytes(data)
            (bundle / "EXPORT_SOURCE.json").write_text(json.dumps(modified_export))
            refused(lambda: verify(bundle))
        (bundle / "bundle.json").write_bytes(original["bundle.json"])
        (bundle / "EXPORT_SOURCE.json").write_bytes(original["EXPORT_SOURCE.json"])
        assert verify(bundle) == original

        script = bundle / "source/docs/graphics/domain-status-transfer/render.py"
        py_compile.compile(str(script), doraise=True)
        assert verify(bundle) == original, "installer bytecode entered source export"

        target = base / "packet.md"
        assert write_file(target, original[PACKET]) == "written"
        assert write_file(target, original[PACKET]) == "unchanged"
        refused(lambda: write_file(target, b"changed"))
        refused(lambda: write_output(bundle, {"replacement": b"changed"}, force=False))
        target.unlink()
        target.symlink_to(bundle / PACKET)
        refused(lambda: write_file(target, original[PACKET]))
        assert main(["export", "--bundle", str(bundle), "--zip", str(base / "out.zip")]) == 0
        assert (base / "out.zip").read_bytes() == first_zip
        assert main(["export", "--bundle", str(bundle), "--packet", str(base / "out.md")]) == 0
        assert (base / "out.md").read_bytes() == original[PACKET]
        assert main(["export", "--bundle", str(bundle), "--out", str(base / "out")]) == 0
        assert read_files(base / "out") == original
    print("ok: exact packet segments, ZIP replay, drift refusals, and offline exports")


if __name__ == "__main__":
    main_check()
