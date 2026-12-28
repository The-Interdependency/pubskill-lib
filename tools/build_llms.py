"""Publish this repository's owning LLMS block with the unchanged upstream reader.

The publication input is docs/llms-source.md. Archived reference-bundle blocks
belong to their source repository and must not become this project's rules.
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from llms.build import generate, parse_text


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = ROOT / "docs/llms-source.md"
    entries = parse_text(source.read_text(encoding="utf-8"), source=source.relative_to(ROOT))
    generated = generate(entries, repo_name="pubskill-lib")
    output = ROOT / "llms.txt"
    if args.apply:
        output.write_text(generated, encoding="utf-8")
        print("wrote llms.txt from docs/llms-source.md")
    elif not output.is_file() or output.read_text(encoding="utf-8") != generated:
        print("error: llms.txt differs from its owning source", file=sys.stderr)
        return 1
    else:
        print("ok: llms.txt matches its owning source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
