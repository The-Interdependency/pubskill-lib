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
            "https://github.com/owner/%2e%2e/repo",
            "https://github.com/owner/repo?",
            "https://github.com/owner//repo",
            "file:///tmp/fixture",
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
            url = "https://github.com/demo/fixture"
            run = subprocess.run

            def offline_git(args, **kwargs):
                if "clone" in args:
                    self.assertEqual(args[-2], url)
                    self.assertEqual(kwargs["env"]["GIT_ALLOW_PROTOCOL"], "https")
                    self.assertIn("http.followRedirects=false", args)
                    args = [*args[:-2], source.as_uri(), args[-1]]
                    kwargs["env"] = {**kwargs["env"], "GIT_ALLOW_PROTOCOL": "file"}
                return run(args, **kwargs)

            with patch("pubskill_lib.checkout.subprocess.run", side_effect=offline_git):
                result = service.run_inspection(url)
                with patch("pubskill_lib.audit_uchc.probe_runtime", side_effect=ImportError("missing producer")):
                    failed = service.run_inspection(url)
            self.assertEqual(failed["uchc"]["status"], "failed")
            self.assertEqual(failed["uchc"]["failures"][0]["stage"], "uchc_runtime")
            self.assertFalse(failed["function_graphs"]["functions"])
            self.assertFalse(Path(result["target"]["path"]).exists())

        self.assertEqual(result["source_checkout"], {"url": url, "commit": revision})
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
