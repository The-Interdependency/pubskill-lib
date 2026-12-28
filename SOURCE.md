# Source pin

Canon: https://github.com/The-Interdependency/skill-lib

| Field | Value |
|---|---|
| Pinned SHA | `3001c1a70c1c9d5a063325193ed4ee6db73cd765` |
| Pinned date | 2026-11-15 |
| Pin meaning | exact canonical source used for the vendored public skill slice |
| Runnable subset | `msdmd` (runnable), `repo-audit-repair` (contract), `manifest`, `llms-build`, `doc-build`, `cap-build`, `deps-build`, `test-build`, `github-tests`, `ssh-automation`, `sql-queries`, `statistical-analysis`, `explore-data`, `validate-data` |

`manifest` and `llms-build` ship stdlib runners. `skills.json` at this pin marks only `msdmd` as `runnable` and `repo-audit-repair` as `contract`; it does not assign a status field to the other named skills. The additional skills in the subset are exact copies at this pin. Imported Apache-2.0 skills (`sql-queries`, `statistical-analysis`, `explore-data`, `validate-data`) keep `ATTRIBUTION.md` and `LICENSES/Apache-2.0.txt` at the repo root.

The `llms-build` runner is vendored at repo-root `llms/__init__.py` and `llms/build.py` so `python -m llms.build` works. skill-lib's own `llms/metadata.py` is not copied; that file is the producer's publication source, not part of the portable runner. For this consumer's root instructions, `tools/build_llms.py` feeds only `docs/llms-source.md` to the unchanged parser and generator, preserving the boundary around archived source-local instructions.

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

## METAPAT agent reference

The independent [METAPAT agent bundle](bundles/metapat/README.md) retains canon
v5 at `The-Interdependency/metapat@548420b2e9f0b3df4dacd99b65390b1c6910f7c0`.
`bundles/metapat/bundle.json` identifies all seven canonical documents and 17
supporting sources/assets by immutable path, blob and digest, preserving their
source-local status and license. Its canon identity digest is
`786e2574cefc3da6962d430e9f87143b4c1c998715e2b74f4c42c69ed34b3f68`.

The guide and selection manifest are byte-for-byte copies of
`skill-lib/exports/metapat` at `f8c5148712b7d3824bfd2438b3f6b648e0e88dbf`, recorded
in `bundles/metapat/EXPORT_SOURCE.json`. The existing public-skill and template
pins above remain independent. The dedicated `metapat-bundle` workflow checks
both producer checkouts, the generated packet, and installed wheel contents.
See [maintenance and correction routes](docs/metapat-bundle.md).
