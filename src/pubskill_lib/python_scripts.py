"""Static acquisition of PEP 621 console-script declarations and local source."""

from importlib.machinery import EXTENSION_SUFFIXES
import re
import stat
import sys
import tomllib
import unicodedata
from pathlib import Path

from .python_entrypoint import inspect_attribute
from .schema import supported_script_source

MANIFEST = "pyproject.toml"
DECLARATIONS = "pyproject.toml [project.scripts]"
DOTTED = r"\w+(?:\.\w+)*"
REFERENCE = re.compile(
    rf"\s*({DOTTED})\s*:\s*({DOTTED})(?:\s*\[\s*[\w.-]+(?:\s*,\s*[\w.-]+)*\s*\])?\s*"
)


def _metadata(root):
    """Read a regular, repository-local manifest without following external links."""
    path = root / MANIFEST
    try:
        path.lstat()
    except FileNotFoundError:
        return "absent", None, None
    except OSError:
        return "unreadable", None, "cannot inspect the manifest path"
    try:
        path = path.resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            return "unreadable", None, "manifest is not a regular file inside the repository"
        with path.open("rb") as stream:
            return "parsed", tomllib.load(stream), None
    except (OSError, RuntimeError) as error:
        # RecursionError from the TOML parser also exceeds this reader's scope.
        return "unreadable", None, f"manifest could not be read ({type(error).__name__})"
    except (ValueError, OverflowError) as error:
        return "invalid", None, f"manifest is not valid UTF-8 TOML ({type(error).__name__})"


def _source_stems(root, data, module):
    """Select mapped setuptools packages, or conventional src/ and flat paths."""
    backend = data.get("build-system", {})
    if not isinstance(backend, dict) or "backend-path" in backend or backend.get("build-backend", "setuptools.build_meta") not in (
        "setuptools.build_meta", "setuptools.build_meta:__legacy__"
    ):
        return [], "the build backend's source layout is outside this inspection"
    tool = data.get("tool", {})
    config = tool.get("setuptools", {}) if isinstance(tool, dict) else None
    if not isinstance(config, dict):
        return [], "the setuptools source layout is unreadable"
    extensions = config.get("ext-modules", [])
    if not isinstance(extensions, list) or any(
        not isinstance(ext, dict) or ext.get("name") == module for ext in extensions
    ):
        return [], "native extension module declarations require build evidence"
    mapping = config.get("package-dir", {})
    if not isinstance(mapping, dict) or not all(isinstance(value, str) for value in mapping.values()):
        return [], "the package-dir mapping is unreadable"
    parts = module.split(".")
    for size in range(len(parts), -1, -1):
        key = ".".join(parts[:size])
        if key in mapping:
            directory = root / mapping[key]
            if size == len(parts):
                return [directory / "__init__"], None
            return [directory.joinpath(*parts[size:])], None
    if (root / "setup.py").exists() or (root / "setup.cfg").exists():
        return [], "additional setuptools configuration can change the source layout"
    relative = Path(*parts)
    packages = config.get("packages")
    if isinstance(packages, dict):
        find = packages.get("find")
        if not isinstance(find, dict):
            return [], "unrecognized setuptools package discovery"
        if "where" in find:
            where = find["where"]
            if not isinstance(where, list) or not all(isinstance(item, str) for item in where):
                return [], "the package discovery roots are unreadable"
            return [root / item / relative for item in where], None
    return [root / "src" / relative, root / relative], None


def _local_source(root, stems):
    candidates = {}
    namespace = False
    for stem in stems:
        if not stem.resolve().is_relative_to(root):
            return None, "source path leaves the repository"
        for base in (stem, stem / "__init__"):
            if any(Path(str(base) + suffix).is_file() for suffix in (*EXTENSION_SUFFIXES, ".pyd", ".pyc")):
                return None, "compiled module requires separate evidence"
        # A package-dir mapping names a directory, which can itself contain dots.
        for candidate in (Path(str(stem) + ".py"), stem / "__init__.py"):
            path = candidate.resolve()
            if not path.is_relative_to(root):
                return None, "source path leaves the repository"
            try:
                mode = path.stat().st_mode
            except (FileNotFoundError, NotADirectoryError):
                if candidate.is_symlink():
                    return None, "source path is a broken symlink"
                continue
            if not stat.S_ISREG(mode):
                return None, "candidate source is not a regular file"
            origin = candidate.parent.resolve() / candidate.name
            if not origin.is_relative_to(root) or not supported_script_source(origin.relative_to(root).as_posix()):
                return None, "source path cannot be represented as a repository-relative Python path"
            candidates[path] = origin
        namespace |= stem.is_dir()
    if len(candidates) == 1:
        return next(iter(candidates.values())), None
    if candidates or namespace:
        return None, "source layout is ambiguous or uses a namespace package"
    return None, None


def _inspect_entry(root, data, name, target):
    row = {"target": target if isinstance(target, str) else None, "status": "invalid_target"}
    if not name.strip() or not isinstance(target, str):
        row["reason"] = "expected a command name and a string object reference"
        return row
    match = REFERENCE.fullmatch(target)
    if match is None or not all(part.isidentifier() for group in match.groups() for part in group.split(".")):
        row["status"] = "unresolved"
        row["reason"] = "expected a supported module:attribute reference"
        return row
    module, attribute = match.groups()
    if any(unicodedata.normalize("NFKC", item) != item for item in (module, attribute)):
        row.update(status="unresolved", reason="identifier normalization can change how the launcher resolves this target")
        return row
    try:
        stems, reason = _source_stems(root, data, module)
        source = None
        if reason is None:
            source, reason = _local_source(root, stems)
    except (OSError, RuntimeError, ValueError):
        source, reason = None, "the local source paths could not be inspected"
    if reason:
        row.update(status="unresolved", reason=reason)
        return row
    if source is None:
        project = data["project"]
        dependencies = ("dependencies", "optional-dependencies")
        if module.split(".")[0] in sys.stdlib_module_names or any(
            project.get(key) or key in project.get("dynamic", []) for key in dependencies
        ):
            row.update(status="unresolved", reason="Python or an installed dependency may supply this module")
        else:
            row.update(status="module_source_absent", reason="no Python module file was found at the inspected local source paths")
        return row

    row["source"] = source.relative_to(root).as_posix()
    state = inspect_attribute(source, attribute)
    row["status"] = {"observed": "function_declared", "missing": "attribute_absent",
                     "unresolved": "unresolved"}[state]
    if state == "unresolved":
        row["reason"] = "the requested attribute cannot be resolved from this module's static declarations"
    return row


def _script_table(project, sink):
    if not isinstance(project, dict):
        return None, "no readable [project] table establishes static script declarations"
    dynamic = project.get("dynamic", [])
    if not isinstance(dynamic, list) or not all(isinstance(item, str) for item in dynamic):
        return None, "[project].dynamic is not an array of strings"
    if "scripts" in dynamic:
        if "scripts" in project:
            reason = "scripts are declared both statically and dynamically"
            sink.add("deps", reason, DECLARATIONS)
            return None, reason
        return None, "scripts are declared dynamic"
    scripts = project.get("scripts", {})
    if not isinstance(scripts, dict):
        reason = "[project.scripts] is not a table"
        sink.add("deps", reason, DECLARATIONS)
        return None, reason
    return scripts, None


def inspect_python_scripts(root, sink, unresolved):
    """Return the acquisition outcome even if no entries could be enumerated."""
    root = root.resolve()
    manifest, data, reason = _metadata(root)
    result = {"source": MANIFEST, "manifest": manifest, "status": "unresolved", "entries": None}
    if manifest == "absent":
        result["status"] = "not_applicable"
        return result
    if manifest == "invalid":
        sink.add("deps", reason, MANIFEST)
    if manifest == "parsed":
        scripts, reason = _script_table(data.get("project"), sink)
    if reason is not None:
        result["reason"] = reason
        unresolved.append(f"{DECLARATIONS}: {reason}")
        return result

    entries = {}
    for name, target in sorted(scripts.items()):
        row = entries[name] = _inspect_entry(root, data, name, target)
        state = row["status"]
        if state == "unresolved":
            unresolved.append(f"{DECLARATIONS} {name!r}: {row['reason']}")
        elif state == "invalid_target":
            sink.add("deps", f"invalid script {name!r}: {row['reason']}", DECLARATIONS)
        elif state == "module_source_absent":
            sink.add("deps", f"script {name!r} ({target}): {row['reason']}", DECLARATIONS)
        elif state == "attribute_absent":
            sink.add("deps", f"script {name!r} declares {target}, absent from the inspected source",
                     f"{DECLARATIONS} -> {row['source']}")
    result.update(status="inspected", entries=entries)
    return result
