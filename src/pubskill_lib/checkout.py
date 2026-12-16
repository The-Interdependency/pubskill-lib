"""Acquire one disposable working tree from a supported public Git host."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


HOSTS = {"github.com", "gitlab.com", "bitbucket.org", "codeberg.org", "git.sr.ht"}


def valid_repo_url(value):
    if not isinstance(value, str) or not value.isascii() or any(ord(c) <= 32 for c in value):
        return False
    try:
        url = urlsplit(value)
    except ValueError:
        return False
    parts = url.path.removeprefix("/").removesuffix("/").split("/")
    return (url.scheme == "https" and url.netloc.lower() in HOSTS
            and "?" not in value and "#" not in value and len(parts) >= 2
            and all(re.fullmatch(r"[A-Za-z0-9_~.-]+", part) and part not in (".", "..")
                    for part in parts))


@contextmanager
def public_checkout(url):
    if not valid_repo_url(url):
        raise ValueError("expected a public HTTPS repository URL on a supported Git host")
    with TemporaryDirectory(prefix="pubskill-checkout-") as tmp:
        target = Path(tmp, "repo")
        # Drop user Git configuration, credentials, templates, helpers and alternate transports.
        env = {k: v for k, v in os.environ.items() if k.lower() in {
            "path", "https_proxy", "http_proxy", "all_proxy", "no_proxy", "ssl_cert_file", "ssl_cert_dir",
            "systemroot", "tmpdir", "git_ssl_cainfo",
        }}
        env.update(HOME=tmp, XDG_CONFIG_HOME=tmp, GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="https", GIT_TERMINAL_PROMPT="0")
        subprocess.run(
            ["git", "-c", "http.followRedirects=false", "clone", "--template=", "--no-tags",
             "--depth=1", "--single-branch", "--no-recurse-submodules", "--", url, str(target)],
            cwd=tmp, env=env, check=True, timeout=120,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        revision = subprocess.check_output(["git", "-C", str(target), "rev-parse", "--verify", "HEAD"],
                                           env=env, text=True, timeout=10).strip()
        yield target, revision
