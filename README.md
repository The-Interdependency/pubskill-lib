# pubskill-lib

Public distribution of [skill-lib](https://github.com/The-Interdependency/skill-lib).

Clone this repo when you want a command that inspects a local repository and writes findings. The full catalog, org doctrine, and unfinished skills stay in skill-lib. This repo is the subset a stranger can run.

## Status

The current source version is `0.2.1`. Published versions and their immutable
artifacts are listed on [GitHub Releases](https://github.com/The-Interdependency/pubskill-lib/releases); the already-published `v0.2.0` remains immutable.

| Claim | State |
|---|---|
| Canon | `The-Interdependency/skill-lib` |
| This repo | distribution + public CLI + fixtures |
| Clone / run / findings | Source and built-artifact gates described below |
| VM populate | `HANDOFF.vm.md` |
| Source pin | `SOURCE.md` |

If a command is not in this README, it is not a public promise.

## Quickstart

```bash
git clone https://github.com/The-Interdependency/pubskill-lib
cd pubskill-lib
python -m venv .venv && source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests
python -m pubskill_lib.audit examples/neglected-repo --out /tmp/findings.json
```

Those commands were the release gate for the first utility tag, `v0.2.0`. That tag is already published and immutable. Keep the same clean-checkout gate as the source baseline, but do not recreate, move, or republish `v0.2.0`; any later publication must use its own version identity after the applicable release gate passes.

## Reproduce release artifacts

From the release's exact Git commit, install the pinned build tools and build
into two empty directories:

```bash
python -m pip install uv==0.11.18
uv venv --managed-python --python 3.11.15 /tmp/pubskill-build-env
. /tmp/pubskill-build-env/bin/activate
uv pip install --python /tmp/pubskill-build-env/bin/python -r requirements-build.txt
python tools/build_release.py --out /tmp/pubskill-build-a
python tools/build_release.py --out /tmp/pubskill-build-b
diff /tmp/pubskill-build-a/SHA256SUMS /tmp/pubskill-build-b/SHA256SUMS
```

The builder uses only committed source, normalizes source and wheel archive
headers, ordering, and permissions, and
requires zlib 1.3.1 at compile time and runtime, and records its identity along
with source, doctrine, toolchain, and artifact digests in `release-manifest.json`.
CI compares builds under both 022 and 077 file-creation masks; wheel payloads
and their RECORD hashes remain unchanged by archive normalization.
It does not publish. Before publication, install the exact wheel in a fresh venv,
run the tests and fixture from the extracted sdist, and inspect a real consumer.
The wheel retains its canonical skill-lib source pin without requiring a checkout.

Download the wheel, source archive, manifest, and `SHA256SUMS` from the chosen
release. Verify the downloaded files with `sha256sum -c SHA256SUMS`, then install
the verified wheel by substituting the chosen release version:

```bash
VERSION=0.2.0
python -m pip install --no-deps "./pubskill_lib-${VERSION}-py3-none-any.whl"
```

Checksums establish byte identity; they are not a signature or a blanket health claim.

## Inspect CLI

`v0.2` inspects one **local repository path** without executing the target repository:

```bash
python -m pubskill_lib.audit PATH --out findings.json
```

It writes:

- identity when the target contains `.git` (remote, commit, dirty state)
- README links to missing local files or paths that escape the repository
- obvious test-workflow no-ops
- Python `pyproject.toml` console scripts whose modules are missing
- direct local `package.json` script targets whose referenced files are missing or escape the repository
- findings classified as `defect`, `environment`, `external`, `policy`, or `hmmm`

The inspector does **not** yet clone URLs, select remote commits, execute target tests, or repair the target. Those are later capabilities and must not be inferred from the schema.

Direct script inspection handles interpreter flags and their arguments, such as
`python -W ignore app.py`, `node --require preload.js app.js`, and
`bash -o errexit build.sh`. Shell expansion and indirect launcher commands remain
outside this static inspection contract.

## Locate a Python comparison

`pubskill-locate` reads one comparison from a Git commit and joins it to its
module-qualified function, native docstring, UCHC reading, and any supplied
obligation or test report. It reads Git blobs locally. A working-tree edit cannot
change the answer for a committed revision.

From this repository, use Python 3.12+ for the optional UCHC reader. This example
uses the capacity rule and doctests from a particular Stack commit. The
`operators` extra installs the immutable UCHC `0.2.0a11` release wheel with the
SHA-256 recorded in [SOURCE.md](SOURCE.md); it does not require a UCHC checkout.

```bash
python -m pip install '.[operators]'
git clone https://github.com/The-Interdependency/skill-lib ../skill-lib
git -C ../skill-lib checkout --detach 4efdbe850a2feed28edb2c1aae6ee5d7720c8083
git clone --filter=blob:none --no-checkout https://github.com/The-Interdependency/stack ../stack
git -C ../stack sparse-checkout set research/edcm/python_contracts/fixtures
git -C ../stack checkout --detach 28d17460c03dd10ad23d61759f37ad4384d55e2b
pubskill-locate research/edcm/python_contracts/fixtures/boundary.py \
  --repo ../stack --revision 28d17460c03dd10ad23d61759f37ad4384d55e2b \
  --skill-lib ../skill-lib --line 18 --column 22 \
  --profile rational --bindings '{"used":4,"limit":4}' \
  --evidence examples/operator-location/stack-capacity.json
```

In `return 0 <= used <= limit`, column 22 selects the second `<=`. The UCHC
reading is `true` for `used = limit = 4`. Omit `limit` from the bindings and
the result asks for its value. The attached doctest expects
`within_capacity(4, 4)` to return `True`. When the second comparison becomes
`<`, it returns `False`. The integration test replays both versions.

| JSON field | What it establishes |
|---|---|
| `location` | Git revision and source hash, the selected token and operands, and the owning symbol and documentation from skill-lib's pinned MSDMD projector. |
| `meaning` | A UCHC value, a specific question for missing context, or the reason a reading is unavailable. The reading describes just the selected relation under the supplied profile and bindings. |
| `subject` | The exact identity to copy into an evidence declaration for this occurrence. |
| `evidence` | `hmmm` asks which obligation and test apply. A matching declaration yields `declared`. A matching mutation report yields `reported`. The inspector checks the referenced bytes, assertion or doctest, and mutant digest. The outcomes come from the report's author. |

Use one-based line and character columns. Either character of a two-character
operator selects it. The locator covers `<`, `<=`, `==`, `!=`, `>`, and `>=`
in named Python function and method bodies. Source operands can be more complex
than UCHC's bridge currently interprets. The bridge accepts names, integers,
and Boolean literals. Exact rational bindings can be given as integers or
strings such as `"7/2"`. Python dispatch on custom objects is outside this
reading. The base installation can locate and join evidence without the
optional dependency. Supply `--repo-id owner/name` for a clone without a
recognized GitHub origin.

To attach your own obligation, copy the emitted `subject` into a JSON object
with `"schema": "pubskill.operator-evidence.v1"` and a nonempty `obligation`.
Add `observation` only when a test was run against the original and the single
mutation. The example file gives the doctest format. For a Python `assert`, use
`test.kind = "assert"`, a test function or `Class::test_method`, the assertion's
source line, and `mutant = "assertion-failed"`. The supported mutations are
`<=` ↔ `<`, `>=` ↔ `>`, and `==` ↔ `!=`. An invalid selection or mismatched
evidence exits 2. A valid lookup emits JSON even when context is missing.

## Repository examiner (BYOK)

A separate documentation examiner builds on the repository evidence substrate:

```bash
python -m pubskill_lib.examine --repo /path/to/repo --json
python -m pubskill_lib.examine --repo /path/to/repo --apply --narrate
```

With `--apply`, the examiner inventories actual code, writes descriptive `NARRATIVE` msdmd blocks into supported source files, maintains source-boundary RATIOS placement, and assembles `docs/examiner/EXAMINER.md`. Narratives are evidence-bound to the source hash that produced them; changed source without a re-narrate is marked stale. The tool never writes outside the repository boundary it was pointed at.

BYOK credentials may come from the process environment or a `.env` file. `.env` files are ignored by this repository. To prevent a target repository from redirecting an operator credential, provider base-URL overrides are accepted only from the process environment, not from `.env`:

```text
OPENAI_API_KEY / OPENAI_MODEL
ANTHROPIC_API_KEY / ANTHROPIC_MODEL
OPENAI_BASE_URL / ANTHROPIC_BASE_URL   # process environment only
```

Multiple configured providers are attempted sequentially as fallback. Unsupported or not-faithfully-computable metrics remain `hmmm`; they are not guessed.

UTF-8 byte-order marks are preserved during source mutation. Files whose protected
coding cookies conflict with the pinned canonical RATIOS placement are left intact
and reported as `hmmm`; this consumer cannot expand canonical placement rules.
If generated prose cannot be encoded in the source encoding, the file is also
left intact with `hmmm`. Existing narratives remain
available in assembled documentation even when a file has no safe mutation adapter.

## Org skill templates

Org-only skills ship only as templates under `templates/`. They are not installed
skills. The fill-in generator writes your own copy from a template plus a small
config file (JSON or TOML, one string per field):

```bash
python -m pubskill_lib.fill NAME --config my-org.toml --out .agents/skills
python -m pubskill_lib.fill all --config my-org.toml --out .agents/skills --check
```

It writes `<out>/<NAME>/`. It exits non-zero and writes nothing if any field is
missing, empty, or not declared by the template. It refuses to replace different
existing content unless you pass `--force`. `--check` reports drift and writes
nothing. Config values are never printed. Each template's fields are declared in
its `template.json`.

No org skills are templated yet. `templates/example-skill/` is a synthetic example
used by tests and docs. Format, placeholder syntax, and the leak gate are in
[templates/README.md](templates/README.md).

## License

MPL-2.0, same as skill-lib. Changes to MPL-covered files must be published.

## Canon

Propagation and verification: [Updating the canonical public slice](docs/skill-source-sync.md).

Do not add skills here first. Add them in skill-lib, mark them appropriately, pin the SHA in `SOURCE.md`, then propagate the public slice.

## Vendored skills

The public slice is pinned in `SOURCE.md` and lives under `.agents/skills/`:

- `msdmd` (runnable)
- `repo-audit-repair` (contract)
- `manifest` — living-spec generator for the facts block in `CLAUDE.md`
- `llms-build` — root `llms.txt` publisher from `LLMS` blocks
- `doc-build`, `cap-build`, `deps-build`, `test-build` — msdmd-family contracts (exact copies)
- `github-tests` — test evidence and GitHub CI gates (exact copy)
- `ssh-automation` — fail-closed SSH scripting doctrine (exact copy)
- `sql-queries`, `statistical-analysis`, `explore-data`, `validate-data` — imported Apache-2.0 data skills (exact copies). Attribution: `ATTRIBUTION.md` and `LICENSES/Apache-2.0.txt`.
- `char-compress` — character-based context compression for agent handoff and skill writing, with a fixture checker. This is a declared redacted public core, not a byte-identical copy; see `docs/derived-copies.json`.

The `llms-build` runner is at repo-root `llms/`, so `python -m llms.build` works as in skill-lib. skill-lib's own `llms/metadata.py` is not shipped here.

```bash
python .agents/skills/manifest/generate.py --root . --check
python -m llms.build --root . --out llms.txt --check
python .agents/skills/char-compress/char_compress_check.py
```

`llms.build --check` titles the generated file with the checkout directory name. In CI that directory is `pubskill-lib`.

Source updates preserve the original inode in a private `.examiner-originals-*`
directory beside the file, recorded under `preserved_sources` in the apply report.
These recovery directories are excluded from examiner inventory and should not be
committed. The required hard-link operations are probed before source is moved.
Publication briefly withdraws the old name, then creates the updated
name only if it remains absent; it never replaces a competing live file. A
collision or observed write to the retained original records `hmmm`. Already-open
writers can still change the retained original after the operation; stop editors
and generators before applying, then inspect recovery files before removing them.
This protocol preserves bytes; it does not claim a transactional edit shared with
uncooperative writers or uninterrupted availability to concurrent readers.

Source publication currently requires Linux inode metadata support. Ownership,
permission bits, ACL/xattr/security-label bytes are copied and compared before
publication; an unavailable operation leaves the source intact with `hmmm`.
The generated volume uses a new source inventory after application, so preserved
concurrent edits can mark their older narratives stale.
Direct-script audit is intentionally bounded: unsupported commands, malformed
quoting, shell expansions/control syntax, and working-directory transitions remain
visible as `hmmm`. Later commands after an unresolved shell context inherit that
uncertainty; the tool does not guess their working directory or entrypoint.
