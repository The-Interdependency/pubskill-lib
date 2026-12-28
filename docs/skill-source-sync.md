# Updating the canonical public slice

`skill-lib` owns skill text, MSDMD readers and their contracts. `pubskill-lib`
owns its public CLI, fixtures, packaging and hosted integration. Propagation
transfers source bytes, not implementation authority or behavioral verification.

The exact public slice is `msdmd`, `repo-audit-repair`, `manifest`, `llms-build`,
`doc-build`, `cap-build`, `deps-build`, `test-build`, `github-tests`,
`ssh-automation`, `sql-queries`, `statistical-analysis`, `explore-data`, and
`validate-data`, plus shared doctrine. Imported Apache-2.0 skills also require
`ATTRIBUTION.md` and `LICENSES/Apache-2.0.txt` at the repo root. The packaged `_msdmd_universal.py` must match the vendored
canonical parser byte for byte. The `llms-build` stdlib runner is vendored at
repo-root `llms/__init__.py` and `llms/build.py`. Do not copy skill-lib's own
`llms/metadata.py`; that file is the producer's publication source. Do not copy
organization-only skills or reinterpret schema-1 findings as native schema-2
collections.

`char-compress` is a declared derived copy, not part of the exact slice. Do not
propagate it with `propagate_skills.py`. On a pin move, compare the recorded
source files with `docs/derived-copies.json`. If any source hash changed, review
the upstream change, reapply the recorded redaction by hand, and update both
hashes and the record's `source_commit` in the same commit.

## Reproduce propagation

Resolve and validate an exact merged skill-lib commit first. With clean adjacent
checkouts, use that immutable commit instead of an unpinned branch. This example
replays the current publication pin; select a newly verified SHA for a later update:

```bash
PIN=$(python -c 'import json; print(json.load(open("src/pubskill_lib/_source.json"))["commit"])')
git -C ../skill-lib checkout --detach "$PIN"
python ../skill-lib/tools/propagate_skills.py . --skills msdmd repo-audit-repair manifest llms-build doc-build cap-build deps-build test-build github-tests ssh-automation sql-queries statistical-analysis explore-data validate-data
python ../skill-lib/tools/propagate_skills.py . --skills msdmd repo-audit-repair manifest llms-build doc-build cap-build deps-build test-build github-tests ssh-automation sql-queries statistical-analysis explore-data validate-data --apply
# Restore the derived-copy section in .agents/skills/README.md; do not propagate char-compress.
cp ../skill-lib/msdmd/parsers/universal.py src/pubskill_lib/_msdmd_universal.py
cp ../skill-lib/llms/__init__.py llms/__init__.py
cp ../skill-lib/llms/build.py llms/build.py
cp ../skill-lib/ATTRIBUTION.md ATTRIBUTION.md
cp ../skill-lib/LICENSES/Apache-2.0.txt LICENSES/Apache-2.0.txt
```

In the same commit, update `SOURCE.md` (SHA and source commit date),
`src/pubskill_lib/_source.json`, `examples/neglected-repo/expected-findings.json`
(source_pin only; preserve the fixture's expected defects), and the source
participant in `docs/work-graphs/skill-source-sync.json`. Update the explicit
canonical checkout revision in `.github/workflows/skill-source.yml` as well:
this is a separately reviewed trust anchor, not a PR-supplied checkout parameter.
The propagation tool updates `.agents/skills/README.md`. Recompute the graph digest
over exactly `repositories` and `boundaries`, using sorted JSON keys and compact
separators. Keep participant order stable. The PubSkill participant identifies the
pre-update consumer source, not a self-referential final commit.

## Verification

```bash
python -m pip install -r requirements-operators.txt -e .
python -m pubskill_lib.fill --verify
python -m pubskill_lib.audit examples/neglected-repo --out /tmp/findings.json
python .agents/skills/manifest/generate.py --root . --check
python tools/build_llms.py --check
python .agents/skills/char-compress/char_compress_check.py
```

The `canonical-source` CI job checks out its explicit trusted producer pin,
rejects publication metadata that differs, and compares the complete exact skill trees,
shared doctrine, the packaged parser, the portable `llms` runner files, and the imported-skill attribution files. It
then checks each declared derived copy against its recorded source and consumer
hashes. It
does not rewrite source before checking it. Existing CI separately exercises
Python 3.12/3.13, clean-wheel behavior, reproducible release archives and
source-distribution replay. The installed-command smoke checks the inspector,
Examiner, source locator, and template renderer against explicit expected
results. The retired unittest suites are not executed; retained fixture files
are not counted as a test suite. The separate operator workflow checks the
projector's exact source and the installed producer's answer/replay behavior.

For this repository, `tools/build_llms.py --check` passes only the owning
`docs/llms-source.md` block to the unchanged upstream parser and generator,
using the stable project title. Archived source instructions stay outside that
publication regardless of the checkout directory's name.

The schema-2 collector and optional parser-runtime declarations now travel with
the source distribution. Installing the public wheel does not expose a new hosted
collection API; the wheel's existing inspector and Examiner interfaces remain the
public contract. Native reader dependencies remain declared in
`.agents/skills/msdmd/requirements.txt` and `package-lock.json`; missing optional
runtimes must remain visible as unsupported coverage.

## Rollback and hmmm

Revert the propagation change as one unit to restore skill bytes and every pin.
Do not republish the immutable `v0.2.0` tag. A source update is not a release or a
cloud deployment. Hosted collection/query/check integration and the Amazon MCP
adapter remain separate work.
