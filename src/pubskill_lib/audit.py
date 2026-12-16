"""Inspect CLI for pubskill-lib.

Usage:
    python -m pubskill_lib.audit PATH --out findings.json

Inspect function bodies by default. --metadata selects declaration and repository
checks. Neither mode executes the target's code.
"""

import argparse
import json
from importlib.resources import files
import re
import shlex
from urllib.parse import unquote, urlsplit
import subprocess
import sys
from pathlib import Path

from .function_graphs import MAX_FILE_BYTES, MAX_TOTAL_BYTES, collect_graphs
from .manifests import read_manifest
from .python_scripts import inspect_python_scripts
from .readme_links import check_readme_links
from .schema import new_document, validate_document

README_NAMES = ("README.md", "readme.md", "README", "README.txt", "Readme.md")
WORKFLOW_SUFFIXES = (".yml", ".yaml")
TEST_LABEL = re.compile(r"(?<![a-z0-9])tests?(?![a-z0-9])", re.I)
# Only literal output, true and exit 0 qualify as shell no-ops. Expansions,
# redirects, pipelines, shell control and non-literal arguments need inspection.
NOOP_STEP = re.compile(
    r"""(?:echo|printf)(?: +(?:[\w.,:/-]+|"[\w .,;:/-]*"|'[\w .,;:/-]*'))*|true|exit +0"""
)
DIRECT_STEP = re.compile(r"(?:python3?|node|pytest|npm|cargo|make|go|bash|git) [\w ./-]+|pytest")
PIN_PATTERN = re.compile(r"`([0-9a-f]{40})`")
LOCAL_SCRIPT_INTERPRETERS = {"node", "python", "python3", "bash", "sh"}
NON_FILE_MODES = {
    "node": {"-e", "--eval", "-p", "--print", "--run", "-h", "--help", "-v", "--version", "--v8-options", "--completion-bash"},
    "python": {"-c", "-m", "-h", "-?", "--help", "-V", "--version", "--help-env", "--help-xoptions", "--help-all"},
    "python3": {"-c", "-m", "-h", "-?", "--help", "-V", "--version", "--help-env", "--help-xoptions", "--help-all"},
    "bash": {"-c", "--help", "--version"},
    "sh": {"-c", "--help", "--version"},
}
BOOLEAN_OPTIONS = {
    "node": {"--trace-warnings", "--inspect", "--inspect-brk", "--inspect-wait", "--watch", "--test", "--no-warnings", "--enable-source-maps", "--experimental-strip-types", "--experimental-transform-types", "--abort-on-uncaught-exception", "--check", "--interactive", "-c", "-i"},
    "python": {"-" + character for character in "bBdEiIOPqRsSuvx"},
    "python3": {"-" + character for character in "bBdEiIOPqRsSuvx"},
    "bash": {"-" + character for character in "abefhkmnptuvxBCEHPTlirs"} | {"+" + character for character in "abefhkmnptuvxBCEHPTlirs"} | {"--debugger", "--dump-po-strings", "--dump-strings", "--noprofile", "--norc", "--posix", "--restricted", "--verbose", "--login"},
    "sh": {"-" + character for character in "aefnuvxCImps"} | {"+" + character for character in "aefnuvxCImps"},
}

VALUE_OPTIONS = {
    "python": {"-W", "-X", "--check-hash-based-pycs"},
    "python3": {"-W", "-X", "--check-hash-based-pycs"},
    "bash": {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"},
    "sh": {"-o", "+o"},
    "node": {
        "--allow-fs-read", "--allow-fs-write", "--build-snapshot-config", "--conditions",
        "--cpu-prof-dir", "--cpu-prof-interval", "--cpu-prof-name", "--debug-port",
        "--diagnostic-dir", "--disable-proto", "--disable-warning", "--dns-result-order",
        "--env-file", "--env-file-if-exists", "--experimental-config-file",
        "--experimental-default-type", "--experimental-loader", "--experimental-sea-config",
        "--experimental-package-map", "--experimental-test-tag-filter", "--experimental-test-isolation", "--heap-prof-dir", "--heap-prof-interval",
        "--heap-prof-name", "--heapsnapshot-near-heap-limit", "--heapsnapshot-signal",
        "--icu-data-dir", "--import", "--input-type", "--inspect-port",
        "--inspect-publish-uid", "--loader", "--localstorage-file", "--max-http-header-size",
        "--max-old-space-size", "--max-old-space-size-percentage", "--max-semi-space-size",
        "--network-family-autoselection-attempt-timeout", "--openssl-config",
        "--redirect-warnings", "--report-dir", "--report-directory", "--report-filename",
        "--report-signal", "--require", "--secure-heap", "--secure-heap-min",
        "--snapshot-blob", "--stack-trace-limit", "--test-concurrency",
        "--test-coverage-branches", "--test-coverage-exclude", "--test-coverage-functions",
        "--test-coverage-include", "--test-coverage-lines", "--test-name-pattern",
        "--test-global-setup", "--test-isolation", "--test-random-seed", "--test-rerun-failures",
        "--test-reporter", "--test-reporter-destination", "--test-shard",
        "--test-skip-pattern", "--test-timeout", "--title", "--tls-cipher-list",
        "--tls-keylog", "--trace-event-categories", "--trace-event-file-pattern",
        "--trace-require-module", "--unhandled-rejections", "--use-largepages",
        "--v8-pool-size", "--watch-kill-signal", "--watch-path", "-C", "-r",
    },
}


class _Sink:
    def __init__(self):
        self.items = []

    def add(self, surface, claim, evidence, klass="defect", owner="repository"):
        finding_id = f"F{len(self.items) + 1:03d}"
        self.items.append(
            {
                "id": finding_id,
                "surface": surface,
                "claim": claim,
                "evidence": evidence,
                "class": klass,
                "owner": owner,
                "verified": False,
            }
        )
        return finding_id


def _read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _git_identity(target):
    if not (target / ".git").exists():
        return None

    def run(args):
        try:
            result = subprocess.run(
                ["git", "-C", str(target), *args],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout.strip() if result.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None

    commit = run(["rev-parse", "HEAD"]) or "hmmm"
    remote = run(["remote", "get-url", "origin"]) or "hmmm"
    status = run(["status", "--porcelain"])
    return commit, remote, bool(status)


def _ci_noop_state(text):
    """Classify a narrow Actions jobs/steps shape without executing its shell."""
    in_jobs = in_steps = saw_noop = saw_command = uncertain = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent == 0:
            in_jobs = line == "jobs:"
            in_steps = False
            # Unknown, quoted and merged root keys may supply a custom shell.
            # Prove only the ordinary triggers, name and explicit jobs map.
            if not in_jobs and not re.match(r"^(?:name|on):(?:\s|$)", line):
                uncertain = True
            continue
        if not in_jobs:
            continue
        if indent == 2 and re.fullmatch(r"[a-zA-Z_][\w-]*:", line):
            in_steps = False
            continue
        if indent == 4:
            in_steps = line == "steps:"
            if in_steps or re.fullmatch(r"runs-on: (?:ubuntu|macos)-[\w.-]+", line):
                continue
        if in_steps and (indent == 6 and line.startswith("- ") or indent == 8):
            field = line.removeprefix("- ")
            if re.fullmatch(r"name: [\w][\w ./-]*", field) or re.fullmatch(r"uses: actions/checkout@[\w.-]+", field):
                continue
            if field.startswith("run: "):
                command = field[5:].strip()
                if NOOP_STEP.fullmatch(command):
                    saw_noop = True
                    continue
                # A direct invocation is sufficient to disprove an echo-only
                # body. Its output and whether it exercised a test stay unknown.
                if DIRECT_STEP.fullmatch(command):
                    saw_command = True
                    continue
        uncertain = True
    if uncertain:
        return None
    if saw_command:
        return False
    return True if saw_noop else None


def _check_ci_workflows(target, sink):
    workflows_dir = target / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return
    for workflow in sorted(workflows_dir.iterdir()):
        if workflow.suffix not in WORKFLOW_SUFFIXES or not workflow.is_file():
            continue
        text = _read_text(workflow) or ""
        name = re.search(r"^name:[ \t]*([^#\n]+)", text, re.MULTILINE)
        if not (TEST_LABEL.search(workflow.stem) or name and TEST_LABEL.search(name[1])):
            continue
        state = _ci_noop_state(text)
        location = f".github/workflows/{workflow.name}"
        if state is True:
            sink.add("ci", f"workflow {workflow.name} declares tests with only literal no-op run steps", location)
        elif state is None:
            sink.add("ci", f"test workflow {workflow.name} has steps outside static no-op inspection", location, "hmmm")


def _shell_segments(command, separators=";&|\n"):
    """Split direct shell commands while retaining quoted/escaped separators."""
    start, quote, escaped, comment = 0, None, False, False
    for index, character in enumerate(command):
        if comment:
            if character == "\n":
                comment = False
                start = index + 1
            continue
        if escaped:
            escaped = False
        elif character == "\\" and quote != "'":
            escaped = True
        elif quote:
            if character == quote:
                quote = None
        elif character in {"'", '"'}:
            quote = character
        elif character == "#" and (index == 0 or command[index - 1] in " \t\r\n;&|()"):
            yield command[start:index]
            comment = True
        elif character in separators:
            yield command[start:index]
            start = index + 1
    if not comment:
        yield command[start:]


def _shell_context_gap(segment, *, context_only=False):
    """Identify unsupported syntax, separating word expansion from shell structure."""
    quote, escaped, word_start = None, False, 0
    for index, character in enumerate(segment):
        if escaped:
            if character == "\n":
                return "shell line continuation is outside literal-path audit scope"
            escaped = False
            continue
        if quote is None and character.isspace():
            word_start = index + 1
            continue
        if character == "\\" and quote != "'":
            escaped = True
        elif quote == "'":
            if character == "'":
                quote = None
        elif quote is None and (character in "`{}()<>" or segment[index:index + 2] == "$("):
            return "shell control syntax is outside literal-path audit scope"
        elif not context_only and (character in "$`" or (quote is None and
                (character in "*?[]" or (character == "~" and (index == word_start or
                 (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=", segment[word_start:index])
                  or (segment[index - 1] == ":" and re.match(r"[A-Za-z_][A-Za-z0-9_]*=", segment[word_start:index])))))))):
            return "shell word expansion is outside literal-path audit scope"
        elif quote:
            if character == quote:
                quote = None
        elif character in {"'", '"'}:
            quote = character
    return None


def _fixed_word_arity(raw):
    """Bounded proof that a supported option value remains one shell argument."""
    quote, escaped = None, False
    for index, character in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if character == "\\" and quote != "'":
            escaped = True
        elif quote == "'":
            if character == "'":
                quote = None
        elif quote == '"':
            if character == '"':
                quote = None
            elif character == "$":
                # Ordinary quoted scalar expansions have fixed arity. Positional
                # arrays and complex parameter/substitution forms stay unresolved.
                tail = raw[index:]
                if not re.match(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|[0-9*#?$!]|\{[A-Za-z_][A-Za-z0-9_]*\})", tail):
                    return False
            elif character == "`":
                return False
        elif character in {"'", '"'}:
            quote = character
        elif character in "$`*?[]{}()<>" or character.isspace():
            return False
    return quote is None and not escaped


def _attached_option_value(token, interpreter):
    if token.startswith("--"):
        return "=" in token and token.split("=", 1)[0] in VALUE_OPTIONS[interpreter]
    if not token.startswith(("-", "+")):
        return False
    for position, character in enumerate(token[1:], start=1):
        option = token[0] + character
        if option in VALUE_OPTIONS[interpreter]:
            return position < len(token) - 1
        if option not in BOOLEAN_OPTIONS[interpreter]:
            return False
    return False


def _entrypoint_target(token, entry_url, unresolved=None):
    try:
        target = token
        if entry_url:
            parsed = urlsplit(token)
            if parsed.scheme == "file" and parsed.netloc not in {"", "localhost"}:
                raise ValueError("unsupported file URL authority")
            if parsed.scheme not in {"", "file"}:
                return None
            if re.search(r"%(?![0-9a-fA-F]{2})|%(?:2[fF]|5[cC])", parsed.path):
                raise ValueError("invalid or unsupported encoded URL path separator")
            target = unquote(parsed.path, errors="strict")
        if not target or "\0" in target:
            raise ValueError("empty or NUL-containing path")
        return target
    except (ValueError, UnicodeError) as error:
        if unresolved is not None:
            unresolved.append(f"unresolved entrypoint {token!r}: {error}")
    return None


def _local_script_targets(command, unresolved=None):
    """Yield direct file operands after documented interpreter options.

    This is a static audit of direct invocations, not a shell evaluator.
    Python -W/-X, Bash -o/-O and startup files, and common Node value options
    consume their arguments; attached values and -- delimiters are supported.
    """
    cwd_unknown = False
    for segment in _shell_segments(command):
        if not segment.strip():
            continue
        gap = _shell_context_gap(segment)
        if gap and unresolved is not None:
            unresolved.append(gap)
        prior_cwd_unknown = cwd_unknown
        cwd_unknown = cwd_unknown or bool(_shell_context_gap(segment, context_only=True))
        try:
            tokens = shlex.split(segment)
        except ValueError as error:
            cwd_unknown = True
            if unresolved is not None:
                unresolved.append(f"unparseable package script: {error}")
            continue
        raw_words = [word for word in _shell_segments(segment, " \t\r") if word]
        while tokens and raw_words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", raw_words[0]):
            tokens.pop(0)
            raw_words.pop(0)
        if not tokens:
            continue
        if _shell_context_gap(raw_words[0]):
            cwd_unknown = True  # A dynamic command could resolve to a shell builtin.
            continue
        interpreter = Path(tokens[0]).name
        if interpreter in {"cd", "pushd", "popd"}:
            cwd_unknown = True
            if unresolved is not None:
                unresolved.append("working-directory change is outside direct-script audit scope")
            continue
        if interpreter not in LOCAL_SCRIPT_INTERPRETERS:
            cwd_unknown = True
            if unresolved is not None:
                unresolved.append(f"command is outside direct interpreter audit scope: {tokens[0]!r}")
            continue
        if prior_cwd_unknown:
            if unresolved is not None:
                unresolved.append(f"script target after working-directory change is unresolved: {segment.strip()!r}")
            continue
        non_file_modes = NON_FILE_MODES[interpreter]
        entry_url = False
        inspecting = False
        index = 1
        while index < len(tokens):
            token = tokens[index]
            if _shell_context_gap(raw_words[index]):
                if not _attached_option_value(token, interpreter) or not _fixed_word_arity(raw_words[index]):
                    break
            if interpreter == "node" and token == "inspect" and not inspecting:
                inspecting = True
                index += 1
                continue
            if inspecting and re.fullmatch(r"[^:]+:\d+", token):
                break  # Remote debugger attachment.
            if interpreter == "node" and token in {"--entry-url", "--experimental-entry-url"}:
                entry_url = True
                index += 1
                continue
            if token == "--":
                if (index + 1 < len(tokens) and tokens[index + 1] != "-"
                        and not _shell_context_gap(raw_words[index + 1])):
                    target = _entrypoint_target(tokens[index + 1], entry_url, unresolved)
                    if target is not None:
                        yield target
                break
            if token == "-" or token.split("=", 1)[0] in non_file_modes:
                break
            if token in VALUE_OPTIONS[interpreter]:
                if index + 1 < len(raw_words) and not _fixed_word_arity(raw_words[index + 1]):
                    break
                index += 2
                continue
            if token.startswith("-") or (interpreter in {"bash", "sh"} and token.startswith("+")):
                if token.startswith("--"):
                    option = token.split("=", 1)[0]
                    if option not in BOOLEAN_OPTIONS[interpreter] and option not in VALUE_OPTIONS[interpreter] and not (inspecting and re.fullmatch(r"--port=\d+", token)):
                        if unresolved is not None:
                            unresolved.append(f"interpreter option arity is unresolved: {token!r}")
                        break
                # Short options may be clustered or carry an attached argument.
                non_file = False
                if not token.startswith("--"):
                    modes = {mode[1:] for mode in non_file_modes if len(mode) == 2}
                    if interpreter in {"bash", "sh"}:
                        modes.add("s")  # Read commands from stdin.
                    for position, option in enumerate(token[1:], start=1):
                        if (token[0] == "-" and option in modes) or (interpreter == "bash" and option == "s"):
                            non_file = True
                            break
                        if token[0] + option in VALUE_OPTIONS[interpreter]:
                            if position == len(token) - 1:
                                if index + 1 < len(raw_words) and not _fixed_word_arity(raw_words[index + 1]):
                                    non_file = True
                                index += 1
                            break
                        if token[0] + option not in BOOLEAN_OPTIONS[interpreter]:
                            if unresolved is not None:
                                unresolved.append(f"interpreter option arity is unresolved: {token!r}")
                            non_file = True
                            break
                if non_file:
                    break
                index += 1
                continue
            target = _entrypoint_target(token, entry_url, unresolved)
            if target is not None:
                yield target
            break


def _read_package_json(stream):
    def invalid_constant(value):
        raise ValueError(f"{value} is outside JSON")

    # This reader needs the type of a numeric script value, never its magnitude.
    # Skip conversion limits on unrelated metadata and keep numbers non-strings.
    def number(_token):
        return 0

    return json.loads(stream.read().decode("utf-8-sig"), parse_int=number,
                      parse_float=number, parse_constant=invalid_constant)


def _check_package_scripts(target, sink, unresolved):
    target = target.resolve()
    result, data = read_manifest(target, "package.json", _read_package_json, "UTF-8 JSON")
    if result["manifest"] == "absent":
        return result
    reason = result.get("reason")
    if result["manifest"] == "parsed":
        if not isinstance(data, dict):
            reason = "package.json top level is not an object"
        elif not isinstance(data.get("scripts", {}), dict):
            reason = "package.json scripts is not an object"
    if reason is not None:
        if result["manifest"] in ("parsed", "invalid"):
            sink.add("deps", reason, "package.json")
        result["reason"] = reason
        unresolved.append(f"package.json [scripts]: {reason}")
        return result

    entries = {}
    for name, command in sorted(data.get("scripts", {}).items()):
        finding_ids = []
        entry = entries[name] = {"status": "declared", "finding_ids": finding_ids}
        if not isinstance(command, str):
            entry["status"] = "invalid_command"
            finding_ids.append(sink.add("deps", f"package script {name!r} must be a string", "package.json [scripts]"))
            continue
        script_unresolved = []
        for raw_path in _local_script_targets(command, script_unresolved):
            try:
                candidate = Path(raw_path)
                local = candidate.resolve() if candidate.is_absolute() else (target / candidate).resolve()
            except (ValueError, OSError, RuntimeError) as error:
                script_unresolved.append(f"unresolved local path {raw_path!r}: {error}")
                continue
            try:
                local.relative_to(target)
            except ValueError:
                finding_ids.append(sink.add("deps", f"package script {name} escapes repository via {raw_path}",
                                            "package.json [scripts]"))
                continue
            try:
                exists = local.exists()
            except OSError as error:
                script_unresolved.append(f"cannot inspect local file {raw_path!r}: {error}")
                continue
            if not exists:
                finding_ids.append(sink.add(
                    "deps", f"package script {name} points to missing local file {raw_path}", "package.json [scripts]"
                ))
        if script_unresolved:
            entry["status"] = "unresolved"
            unresolved.extend(f"package script {name}: {item}" for item in script_unresolved)
    result.update(status="inspected", entries=entries)
    return result


def _read_source_pin():
    """Read the canonical identity shipped with both source and wheel installs."""
    data = json.loads(files("pubskill_lib").joinpath("_source.json").read_text(encoding="utf-8"))
    return data["commit"]


def audit_path(target_path, source_pin=None, *, metadata=False, checkout=None,
               max_file_bytes=MAX_FILE_BYTES, max_total_bytes=MAX_TOTAL_BYTES):
    target = Path(target_path)
    source_pin = source_pin or _read_source_pin()
    document = new_document(source_pin, target_path)

    if not metadata:
        graphs = collect_graphs(target, max_file_bytes, max_total_bytes, checkout=checkout)
        document["uchc"] = graphs.pop("uchc")
        document["replayed_calls"] = graphs.pop("replayed_calls")
        if document["uchc"]["failures"]:
            document["hmmm"].append(f'UCHC {document["uchc"]["status"]}. See uchc.failures.')
        document["function_graphs"] = graphs
        document["target"]["dirty"] = None  # Source analysis does not query Git.
        document["surfaces"] = ["source"]
        gaps = len(graphs["coverage"]["unresolved"])
        if gaps:
            document["hmmm"].append(f"{gaps} unresolved source observations; see function_graphs.coverage.unresolved")
        validate_document(document)
        return document

    identity = _git_identity(target)
    if identity is None:
        document["hmmm"].append("target has no .git directory; identity unresolved")
    else:
        document["target"]["commit"], document["target"]["remote"], document["target"]["dirty"] = identity

    surfaces = ["identity"]
    sink = _Sink()

    if any((target / name).exists() for name in README_NAMES):
        surfaces.append("docs")
        check_readme_links(target, README_NAMES, sink)

    if (target / ".github" / "workflows").is_dir():
        surfaces.append("ci")
        _check_ci_workflows(target, sink)

    python_scripts = document["python_scripts"] = inspect_python_scripts(target, sink, document["hmmm"])
    package_scripts = document["package_scripts"] = _check_package_scripts(target, sink, document["hmmm"])
    if python_scripts["manifest"] != "absent" or package_scripts["manifest"] != "absent":
        surfaces.append("deps")

    document["surfaces"] = surfaces
    document["findings"] = sink.items
    validate_document(document)
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m pubskill_lib.audit")
    parser.add_argument("path", help="local repository path or public HTTPS Git URL")
    parser.add_argument("--out", help="local report file, or parent directory for a URL audit graph pair")
    parser.add_argument("--metadata", action="store_true", help="inspect manifests, README links, CI and Git identity")
    parser.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES, help="per-source read limit")
    parser.add_argument("--max-total-bytes", type=int, default=MAX_TOTAL_BYTES, help="aggregate source read limit")
    args = parser.parse_args(argv)

    if "://" in args.path:
        if args.metadata:
            parser.error("URL audits include the MSDMD cross-check automatically")
        try:
            from skill_lib.repo_audit import write_audit
        except ImportError:
            parser.error("install the companion skill-lib repository audit package")
        try:
            receipt = write_audit(args.path, Path(args.out or "."), max_file_bytes=args.max_file_bytes,
                                  max_total_bytes=args.max_total_bytes)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            print(f"pubskill-inspect: {exc}", file=sys.stderr)
            return 3
        print(f'audit {receipt["status"]} · UCHC {receipt["uchc_status"]} · '
              f'MSDMD {receipt["msdmd_status"]} · {receipt["failure_count"]} failure(s)', file=sys.stderr)
        for filename in ("human.html", "model.json"):
            print(Path(args.out or ".", receipt["id"], filename).resolve())
        return 0
    if not args.out:
        parser.error("--out is required for a local inspection")
    target = Path(args.path)
    if not target.exists():
        print(f"pubskill_lib.audit: target does not exist: {target}", file=sys.stderr)
        return 3

    try:
        document = audit_path(target, metadata=args.metadata, max_file_bytes=args.max_file_bytes,
                              max_total_bytes=args.max_total_bytes)
    except Exception as exc:
        print(f"pubskill_lib.audit: tool failure: {exc}", file=sys.stderr)
        return 3

    out = Path(args.out)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"pubskill_lib.audit: cannot write --out: {exc}", file=sys.stderr)
        return 3

    if args.metadata:
        summary = f"{len(document['findings'])} findings"
    else:
        graphs = document["function_graphs"]
        summary = (f"{len(graphs['functions'])} functions, {len(graphs['consumes'])} consumes edges, "
                   f"{len(graphs['emits'])} emits edges, {len(graphs['coverage']['unresolved'])} unresolved")
    print(f"pubskill_lib.audit: wrote {out} ({summary})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
