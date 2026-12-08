"""Hosted static repository inspection service.

Usage: python service.py

This service clones supported public Git repositories and runs pubskill's
source-only function graph inspector. Source links use the cloned revision.
"""

from __future__ import annotations

import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from pubskill_lib.audit import audit_path
from pubskill_lib.checkout import public_checkout, valid_repo_url

MAX_REQUEST_BYTES = 1024 * 1024


def run_inspection(repo_url):
    """Clone one public repository and run static inspection only."""
    repo_url = str(repo_url or "").strip()
    with public_checkout(repo_url) as (target, revision):
        checkout = {"url": repo_url, "commit": revision}
        result = audit_path(target, checkout=checkout)
        result["source_checkout"] = checkout
        result["inspection_scope"] = {
            "static_only": True,
            "executes_target_code": False,
            "installs_target_dependencies": False,
            "runs_target_tests": False,
            "runtime_verified": False,
        }
        return result


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def page(self):
        data = Path("index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def request_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > MAX_REQUEST_BYTES:
            raise ValueError("invalid request")
        return json.loads(self.rfile.read(length))

    def do_GET(self):
        if urlsplit(self.path).path == "/":
            return self.page()
        return self.reply(404, {"error": "not found"})

    def do_POST(self):
        path = urlsplit(self.path).path

        if path == "/inspect":
            try:
                body = self.request_json()
                result = run_inspection(body["repo_url"])
                return self.reply(200, result)
            except (ValueError, KeyError, json.JSONDecodeError) as exc:
                return self.reply(400, {"error": str(exc) or "invalid request"})
            except subprocess.TimeoutExpired:
                return self.reply(504, {"error": "repository inspection timed out"})
            except subprocess.CalledProcessError:
                return self.reply(400, {"error": "repository could not be cloned"})
            except Exception as exc:
                print(f"inspection failure: {exc!r}", flush=True)
                return self.reply(500, {"error": "inspection failed"})

        if path in {"/audit", "/checkout", "/paid", "/operator/audit"}:
            return self.reply(
                410,
                {
                    "error": "retired endpoint",
                    "replacement": "/inspect",
                    "reason": "static inspection is not a complete repository audit",
                },
            )

        return self.reply(404, {"error": "not found"})


def main():
    ThreadingHTTPServer(
        ("0.0.0.0", int(os.environ.get("PORT", "8080"))),
        Handler,
    ).serve_forever()


if __name__ == "__main__":
    main()
