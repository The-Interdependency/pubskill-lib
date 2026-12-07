"""Acquire repository-local manifests and retain the prerequisite for enumeration."""


def read_manifest(root, name, parse, format_name):
    """Return the public acquisition record plus the parsed input, when available."""
    record = {"source": name, "manifest": "unreadable", "status": "unresolved", "entries": None}
    path = root / name
    try:
        path.lstat()
    except FileNotFoundError:
        record.update(manifest="absent", status="not_applicable")
        return record, None
    except OSError:
        record["reason"] = "cannot inspect the manifest path"
        return record, None
    try:
        path = path.resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            record["reason"] = "manifest is not a regular file inside the repository"
            return record, None
        with path.open("rb") as stream:
            data = parse(stream)
    except (OSError, RuntimeError) as error:
        record["reason"] = f"manifest could not be read ({type(error).__name__})"
    except (ValueError, OverflowError) as error:
        record.update(manifest="invalid", reason=f"manifest is not valid {format_name} ({type(error).__name__})")
    else:
        record["manifest"] = "parsed"
        return record, data
    return record, None
