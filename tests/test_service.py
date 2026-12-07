from __future__ import annotations

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import service


class ServiceBoundaryTests(unittest.TestCase):
    def test_repo_url_allowlist_accepts_supported_https_hosts(self) -> None:
        accepted = (
            "https://github.com/owner/repo",
            "https://github.com/owner/repo.git",
            "https://gitlab.com/group/subgroup/repo.git",
            "https://bitbucket.org/owner/repo",
            "https://codeberg.org/owner/repo",
            "https://git.sr.ht/~owner/repo",
        )
        for value in accepted:
            with self.subTest(value=value):
                self.assertTrue(service.valid_repo_url(value))

    def test_repo_url_allowlist_rejects_credential_and_routing_escapes(self) -> None:
        rejected = (
            "http://github.com/owner/repo",
            "https://user@github.com/owner/repo",
            "https://github.com:443/owner/repo",
            "https://github.com/owner/../repo",
            "https://github.com/owner/repo?ref=main",
            "https://github.com/owner/repo#fragment",
            "https://github.com.evil.example/owner/repo",
            "https://example.com/owner/repo",
            "https://github.com/owner",
        )
        for value in rejected:
            with self.subTest(value=value):
                self.assertFalse(service.valid_repo_url(value))

    def test_hosted_inspection_returns_source_graphs_bound_to_checkout(self) -> None:
        with TemporaryDirectory() as tmp:
            source = Path(tmp, "fixture")
            source.mkdir()
            (source / "main.py").write_text("def same(value):\n    return value\n")
            (source / "package.json").write_text("deliberately invalid")
            subprocess.run(["git", "init", "-q", source], check=True)
            subprocess.run(["git", "-C", source, "add", "."], check=True)
            subprocess.run(["git", "-C", source, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                            "commit", "-qm", "Source fixture"], check=True)
            revision = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
            # Exercise the real clone and analyzer using only a local transport.
            with patch.object(service, "valid_repo_url", return_value=True):
                result = service.run_inspection(str(source))

        self.assertEqual(result["source_checkout"], {"url": str(source), "commit": revision})
        graphs = result["function_graphs"]
        function, = graphs["functions"]
        self.assertEqual(function["file"], "main.py")
        self.assertTrue(any(edge["to"] == function["id"] for edge in graphs["consumes"]))
        self.assertTrue(any(edge["from"] == function["id"] for edge in graphs["emits"]))
        self.assertNotIn("package_scripts", result)
        scope = result["inspection_scope"]
        self.assertTrue(scope["static_only"])
        self.assertFalse(scope["executes_target_code"])
        self.assertFalse(scope["installs_target_dependencies"])
        self.assertFalse(scope["runs_target_tests"])
        self.assertFalse(scope["runtime_verified"])

    def test_paid_audit_functions_are_removed(self) -> None:
        for name in (
            "audit_pricing",
            "create_checkout",
            "stripe_api",
            "stripe_session",
            "paid_order",
            "paid_repos",
            "operator_authorized",
            "run_audit_batch",
        ):
            with self.subTest(name=name):
                self.assertFalse(hasattr(service, name))

    def test_invalid_repository_is_rejected_before_clone(self) -> None:
        with patch.object(service.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                service.run_inspection("https://example.com/owner/repo")
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
