# Source pin

Canon: https://github.com/The-Interdependency/skill-lib

| Field | Value |
|---|---|
| Pinned SHA | `0c72e3ab26d45a13c2f283e310ab1790105d93f8` |
| Pinned date | 2026-12-22 |
| Pin meaning | exact canonical source used for the vendored public skill slice |
| Runnable subset | `msdmd` (runnable), `repo-audit-repair` (contract), `manifest`, `llms-build`, `doc-build`, `cap-build`, `deps-build`, `test-build`, `github-tests`, `ssh-automation`, `sql-queries`, `statistical-analysis`, `explore-data`, `validate-data` |

`manifest` and `llms-build` ship stdlib runners. `skills.json` at this pin marks only `msdmd` as `runnable` and `repo-audit-repair` as `contract`; it does not assign a status field to the other named skills. The additional skills in the subset are exact copies at this pin. Imported Apache-2.0 skills (`sql-queries`, `statistical-analysis`, `explore-data`, `validate-data`) keep `ATTRIBUTION.md` and `LICENSES/Apache-2.0.txt` at the repo root.

The `llms-build` runner is vendored at repo-root `llms/__init__.py` and `llms/build.py` so `python -m llms.build` works. skill-lib's own `llms/metadata.py` is not copied; that file is the producer's publication source, not part of the portable runner.

## Operator lookup dependencies

The operator locator bundles three files from the vendored MSDMD projector.
An optional `--skill-lib` checkout must supply the same bytes. The SHA-256 values
for both paths are pinned in
`src/pubskill_lib/operator_location.py` to skill-lib commit
`4efdbe850a2feed28edb2c1aae6ee5d7720c8083`. The [required UCHC wheel](requirements-operators.txt) supplies source construction, replay and operator resolution. CI checks its public download URL, digest, version and import locations.
The runnable Stack example identifies its target and test at
`28d17460c03dd10ad23d61759f37ad4384d55e2b` in its evidence document.

## Visitor-intro template

The [approved visitor guide export](https://github.com/The-Interdependency/skill-lib/tree/72ca5d1504e8cf4b4b7c52ec2199c9c15b5ecef9/exports/visitor-intro)
is pinned separately at `72ca5d1504e8cf4b4b7c52ec2199c9c15b5ecef9`. Its three authored
files are copied byte for byte under `templates/visitor-intro/`. The
`canonical-source` workflow compares the complete directory to the producer
and checks its digest against the installed publication record in
`src/pubskill_lib/_source.json`. A fill with those exact template bytes
includes the source identity in `FILLED_FROM.json`. A change to the original
organization-specific skill alone does not change the public export.

## General-skill templates

`vm-mcp`, `skill-build`, `skill-usage` and `domain-claims` are redacted templates of
the same files at the pinned SHA (`skill-usage` also carries the producer's
`tools/skill_usage.py`). Organization names are generator fields, and the name of
the tool in `vm-mcp`'s privileged components is a field too.
`docs/derived-copies.json` records source and published hashes and what was
removed or replaced.

## Declared derived copies

`char-compress` is a public core of skill-lib's `char-compress`, not an exact copy.
By owner ruling, the public copy omits org placement, the org-project relation
sections, and the optional local text-stack notation, and its fixture examples
use neutral names. The checker `char_compress_check.py` is byte-identical.
`docs/derived-copies.json` records the source path, source SHA-256 and consumer
SHA-256 of every file, plus the removed and replaced sections. The
`canonical-source` CI job fails if a recorded source hash differs from the
trusted producer checkout, if published bytes differ from the record, or if the
skill directory holds an unrecorded file. A pin move that changes any recorded
source file needs a fresh redaction review and both hashes updated.

Update this file in the same commit that propagates vendored skills.

Do not vendor from unpinned `main`.
