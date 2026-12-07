"""Locate a Python comparison in a committed source file and read its evidence."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from .operator_evidence import attach_evidence, evidence_subject
from .operator_location import locate
from .operator_meaning import read_comparison


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


class Snapshot:
    """Use Git object IDs for every subsequent read, including evidence tests."""

    def __init__(self, root: Path, revision: str, repo_id: str | None):
        self.root = root.resolve(strict=True)
        self.revision = self.git("rev-parse", "--verify", "--end-of-options",
                                 f"{revision}^{{commit}}").decode("ascii").strip()
        remote = self.git("config", "--local", "--get", "remote.origin.url", optional=True)
        match = re.fullmatch(
            r"(?:https?://github\.com/|git@github\.com:|ssh://git@github\.com/)"
            r"([\w.-]+/[\w.-]+?)(?:\.git)?/?", os.fsdecode(remote).strip(), re.ASCII,
        )
        from_origin = match.group(1) if match else None
        if from_origin and repo_id and repo_id.casefold() != from_origin.casefold():
            raise ValueError("--repo-id disagrees with the configured GitHub origin")
        self.repo = repo_id or from_origin
        if not self.repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", self.repo, re.ASCII):
            raise ValueError("Supply an owner/name with --repo-id for this local repository")

    def git(self, *args: str, optional: bool = False) -> bytes:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="")
        proc = subprocess.run(
            ["git", "--no-replace-objects", "--literal-pathspecs", "-C", str(self.root), *args],
            env=env, capture_output=True,
        )
        if optional and proc.returncode == 1:
            return b""
        if proc.returncode:
            raise ValueError(proc.stderr.decode("utf-8", "replace").strip() or "Git lookup failed")
        return proc.stdout

    def read_blob(self, path: str) -> bytes:
        parts = path.split("/")
        if any(part in {"", ".", ".."} for part in parts) or "\x00" in path or "\\" in path:
            raise ValueError(f"Expected a repository-relative POSIX file path, got {path!r}")
        entry = self.git("ls-tree", "-z", "--full-tree", self.revision, "--", path)
        header, _, found = entry.partition(b"\t")
        if found != os.fsencode(path) + b"\0":
            raise ValueError(f"No exact file {path!r} at {self.revision}")
        mode, kind, oid = header.split()
        if mode not in {b"100644", b"100755"} or kind != b"blob":
            raise ValueError(f"Expected a regular Git file at {path!r}")
        return self.git("cat-file", "blob", oid.decode("ascii"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="repository-relative .py file")
    parser.add_argument("--repo", type=Path, default=Path("."), help="local Git checkout")
    parser.add_argument("--repo-id", help="owner/name, required without a GitHub origin")
    parser.add_argument("--revision", default="HEAD", help="target commit or ref (default HEAD)")
    parser.add_argument("--skill-lib", type=Path, help="override the bundled projector with a matching skill-lib checkout")
    parser.add_argument("--line", required=True, type=int, help="1-based source line")
    parser.add_argument("--column", required=True, type=int, help="1-based character within the token")
    parser.add_argument("--profile", help="explicit UCHC reading, such as rational")
    parser.add_argument("--bindings", help='JSON object of source operand names to values')
    parser.add_argument("--evidence", type=Path, help="local JSON declaration or observation report")
    args = parser.parse_args(argv)
    try:
        if PurePosixPath(args.path).suffix != ".py":
            raise ValueError("Select a .py source file")
        snapshot = Snapshot(args.repo, args.revision, args.repo_id)
        source = snapshot.read_blob(args.path)
        location = locate(source, repo=snapshot.repo, revision=snapshot.revision,
                          path=args.path, line=args.line, column=args.column, skill_lib=args.skill_lib)
        bindings = json.loads(args.bindings, object_pairs_hook=_json_object) if args.bindings is not None else None
        if args.bindings is not None and not isinstance(bindings, dict):
            raise ValueError("--bindings requires a JSON object")
        document = None
        if args.evidence is not None:
            document = json.loads(args.evidence.read_text(encoding="utf-8"), object_pairs_hook=_json_object)
            if not isinstance(document, dict):
                raise ValueError("--evidence requires a JSON object")
        report = {
            "schema": "pubskill.operator-location.v1",
            "location": location,
            "subject": evidence_subject(location),
            "meaning": read_comparison(location, profile=args.profile, bindings=bindings),
            "evidence": attach_evidence(location, document, snapshot.read_blob),
        }
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
