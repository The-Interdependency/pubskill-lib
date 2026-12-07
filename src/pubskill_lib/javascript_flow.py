"""Read function flow from JS/TS syntax using the trusted TypeScript worker."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


# The standalone TypeScript 5.8.3 compiler distributed by npm.
TYPESCRIPT_SHA256 = "dd17428736a07e1db1a138d8a14295ddb2699ba780ee15038acdd2c6da5373a0"


def _compiler_bytes():
    configured = os.environ.get("PUBSKILL_TYPESCRIPT")
    candidates = ([Path(configured)] if configured else [
        Path(sys.base_prefix) / "lib/node_modules/typescript/lib/typescript.js",
        Path("/usr/local/lib/node_modules/typescript/lib/typescript.js"),
        Path("/usr/share/nodejs/typescript/lib/typescript.js"),
        Path("/usr/lib/node_modules/typescript/lib/typescript.js"),
    ])
    for candidate in candidates:
        if candidate.is_absolute() and candidate.is_file():
            blob = candidate.read_bytes()
            if hashlib.sha256(blob).hexdigest() == TYPESCRIPT_SHA256:
                return blob
    raise ValueError("set PUBSKILL_TYPESCRIPT to the absolute path of TypeScript 5.8.3 lib/typescript.js")


def _node():
    node = os.environ.get("PUBSKILL_NODE")
    paths = ([node] if node else [
        str(Path(sys.base_prefix) / "bin/node"), "/usr/local/bin/node", "/usr/bin/node",
    ])
    for path in paths:
        if path and Path(path).is_absolute() and Path(path).is_file() and os.access(path, os.X_OK):
            return path
    raise ValueError("set PUBSKILL_NODE to a trusted absolute Node executable")


def analyze_javascript(sources, graph):
    if not sources:
        return
    texts = {}
    for path, content in sources.items():
        try:
            texts[path] = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            graph.gap(path, 1, "JS/TS source is not UTF-8")
    if not texts:
        return
    try:
        compiler = _compiler_bytes()
        node = _node()
        worker = Path(__file__).with_name("javascript_flow.cjs").resolve()
        with tempfile.TemporaryDirectory() as directory:
            # Load the verified bytes in isolation from any project node_modules.
            parser = Path(directory, "typescript.cjs")
            parser.write_bytes(compiler)
            proc = subprocess.run(
                [node, str(worker), str(parser)], input=json.dumps(texts),
                text=True, encoding="utf-8", capture_output=True, timeout=60,
                cwd=directory, env={"PATH": os.defpath},
            )
        if proc.returncode:
            raise ValueError("trusted JS/TS reader could not complete")
        events = json.loads(proc.stdout)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        for path in texts:
            graph.gap(path, 1, f"JS/TS reader unavailable: {error}")
        return
    for event, *args in events:
        if event == "analyzed":
            graph.analyzed(*args)
        elif event == "gap":
            graph.gap(*args)
        elif event == "function":
            graph.function(*args)
        else:
            write = graph.consume if event == "consume" else graph.emit
            if len(args) == 6:
                write(*args[:5], expression=args[5])
            else:
                write(*args)
