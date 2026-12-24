# ratios: loc_comments=25:8 imports_exports=6:1 calls_definitions=12:1
"""Plan tests from source-owned promises in a schema-2 MSDMD collection.

Run python -m msdmd.obligation_plan collection.json (or the generated
repository collection in TypeScript). Repeat --require-field
FILE::BLOCK::ID::FIELD for supplemental fields required by a consuming policy.
Pass native obligations to msdmd.collect --require-fact when building the
collection. The plan preserves their owner, evidence, and extraction standing.
Candidate given/then pairs are prompts for independent examples and assertions.
"""
import argparse
import json
from pathlib import Path
import sys

from msdmd.visualize import load_collection
from .obligations import obligation_plan


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collection", type=Path)
    parser.add_argument("--require-field", action="append", default=[], metavar="FILE::BLOCK::ID::FIELD")
    args = parser.parse_args(argv)
    try:
        collection = load_collection(args.collection)
        report = obligation_plan(collection, args.require_field)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True, indent=2))
    if not (report["candidates"] or report["unresolved_contracts"]
            or report["required_fields"] or report["native_requirements"] or report["required_source_gaps"]):
        return 3
    return int(bool(report["unresolved_contracts"] or report["required_source_gaps"])
               or any(r["status"] != "declared" for r in report["required_fields"])
               or any(r["status"] != "provided" for r in report["native_requirements"]))


if __name__ == "__main__":
    sys.exit(main())
# ratios: loc_comments=25:8 imports_exports=6:1 calls_definitions=12:1
