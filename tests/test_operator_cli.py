"""Exercise the public entry point with immutable blobs and a real boundary witness."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from pubskill_lib.locate import Snapshot


STACK = os.environ.get("PUBSKILL_STACK")
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/operator-location/stack-capacity.json"


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def run_cli(root, path, *flags):
    return subprocess.run(
        [sys.executable, "-m", "pubskill_lib.locate", path, "--repo", str(root),
         *flags], text=True, capture_output=True,
    )


class SourceSelectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "Test")
        git(self.root, "config", "user.email", "test@example.org")
        for module in ("legacy", "current"):
            (self.root / f"{module}.py").write_text(
                f'def step(x, limit):\n    """{module} threshold."""\n    return x <= limit\n',
                encoding="utf-8",
            )
        (self.root / "link.py").symlink_to("current.py")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "Two same-named functions")
        self.sha = git(self.root, "rev-parse", "HEAD")

    def test_reads_only_regular_blobs_at_an_exact_revision(self):
        original = (self.root / "current.py").read_bytes()
        snapshot = Snapshot(self.root, "HEAD", "example/rules")
        (self.root / "current.py").write_text("different contents")
        git(self.root, "commit", "-qam", "Advance HEAD")
        self.assertEqual(self.sha, snapshot.revision)
        self.assertEqual(original, snapshot.read_blob("current.py"))
        for path in ("link.py", "../current.py", "*.py", "/current.py", "./current.py"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                snapshot.read_blob(path)

    def test_local_repo_identity_requires_a_name_and_rejects_a_conflicting_origin(self):
        with self.assertRaisesRegex(ValueError, "owner/name"):
            Snapshot(self.root, "HEAD", None)
        git(self.root, "remote", "add", "origin", "git@github.com:example/rules.git")
        self.assertEqual(Snapshot(self.root, "HEAD", None).repo, "example/rules")
        with self.assertRaisesRegex(ValueError, "disagrees"):
            Snapshot(self.root, "HEAD", "another/rules")

    def test_same_named_protected_function_and_dirty_worktree(self):
        (self.root / "current.py").write_text("raise AssertionError('worktree was executed')\n")
        flags = ("--repo-id", "example/rules", "--line", "3", "--column", "15")
        result = run_cli(self.root, "current.py", *flags)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["location"]["owner"], "python:example/rules:current.py::function:step")
        self.assertEqual(report["location"]["docstring"], "current threshold.")
        self.assertEqual(report["subject"]["revision"], self.sha)
        self.assertEqual(report["evidence"]["status"], "hmmm")
        declaration = {"schema": "pubskill.operator-evidence.v1", "subject": report["subject"],
                       "obligation": "Allow the threshold."}
        path = self.root / "obligation.json"
        path.write_text(json.dumps(declaration))
        self.assertEqual(json.loads(run_cli(self.root, "current.py", *flags,
                                            "--evidence", str(path)).stdout)["evidence"]["status"], "declared")
        wrong = run_cli(self.root, "legacy.py", *flags, "--evidence", str(path))
        self.assertEqual(wrong.returncode, 2)
        self.assertIn("subject", json.loads(wrong.stderr)["reason"])


@unittest.skipUnless(STACK, "set PUBSKILL_STACK for the published witness")
class PublishedWitnessTests(unittest.TestCase):
    def test_shipped_evidence_and_actual_documented_boundary_failure(self):
        evidence = json.loads(EXAMPLE.read_text())
        subject = evidence["subject"]
        args = ("--repo-id", subject["repo"], "--line", "18", "--column", "23",
                "--revision", subject["revision"], "--evidence", str(EXAMPLE))
        call = run_cli(STACK, subject["path"], *args, "--profile", "rational",
                       "--bindings", '{"used":4,"limit":4}')
        self.assertEqual(call.returncode, 0, call.stderr)
        report = json.loads(call.stdout)
        self.assertEqual(report["meaning"]["status"], "evaluated")
        self.assertIs(report["meaning"]["value"], True)
        self.assertEqual(report["evidence"]["status"], "reported")
        observation = report["evidence"]["observation"]
        self.assertEqual(observation["test"]["source"], "within_capacity(4, 4)")
        missing = json.loads(run_cli(STACK, subject["path"], *args, "--profile", "rational",
                                     "--bindings", '{"used":4}').stdout)
        self.assertEqual(missing["meaning"]["question"]["field"], "bindings.limit")

        # Execute only this reviewed, digest-pinned test fixture in temporary directories.
        original = Snapshot(Path(STACK), subject["revision"], subject["repo"]).read_blob(subject["path"])
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         "8084ca1b5acd8af8455651c95a01cd7356959a62b5661d2b373dd267880985ec")
        start, end = report["location"]["operator"]["decoded_utf8_span"]  # fixture is ASCII
        mutant = original[:start] + b"<" + original[end:]
        self.assertEqual(hashlib.sha256(mutant).hexdigest(), observation["mutation"]["mutant_sha256"])
        runner = (
            "import doctest, json, sys\n"
            "sys.path.insert(0, '.')\n"
            "import boundary\n"
            "result = doctest.testmod(boundary)\n"
            "print(json.dumps([result.attempted, result.failed]))\n"
            "sys.exit(bool(result.failed))"
        )
        for content, status, failures in ((original, 0, 0), (mutant, 1, 2)):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "boundary.py").write_bytes(content)
                check = subprocess.run([sys.executable, "-I", "-c", runner],
                                       cwd=tmp, text=True, capture_output=True, env={**os.environ, "NO_COLOR": "1"})
                self.assertEqual(check.returncode, status, check.stdout + check.stderr)
                self.assertEqual(json.loads(check.stdout.splitlines()[-1]), [5, failures])
                if status:
                    self.assertIn("within_capacity(4, 4)\nExpected:\n    True\nGot:\n    False", check.stdout)
