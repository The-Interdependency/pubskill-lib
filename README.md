# pubskill-lib

Public distribution of [skill-lib](https://github.com/The-Interdependency/skill-lib).

Install the public inspector to find problems in a local repository. For the
full agent skill catalog, MCP server and canonical MSDMD readers, start in
[skill-lib](https://github.com/The-Interdependency/skill-lib).

## Quickstart

From a current checkout in Python 3.12+, install and inspect a local repository:

```bash
python -m pip install -r requirements-operators.txt .
pubskill-inspect /path/to/repository --out graph.json
```

The report contains one graph of what each function consumes and a separate
graph of what it emits. The published v0.2.0 wheel provides the earlier
metadata inspector. The source graphs are available on the current source line.

| Interface | Published [v0.2.0](https://github.com/The-Interdependency/pubskill-lib/releases/tag/v0.2.0) | 0.2.1 source |
|---|---|---|
| Inspect a checkout | `pubskill-audit` (metadata) | `pubskill-inspect` (source graphs), `--metadata` (metadata checks) |
| Code and documentation examiner | `pubskill-examine` | `pubskill-examine` |
| Locate a comparison in committed Python | Unavailable | `pubskill-locate` |
| Generate a configured agent skill | Unavailable | `python -m pubskill_lib.fill` |

## Where to contribute

| Change | Owner |
|---|---|
| Skill instructions, standard MSDMD behavior, reader, portable template source | [skill-lib](https://github.com/The-Interdependency/skill-lib) |
| Public command, wheel, consumer fixture, or template generator | pubskill-lib |
| Hosted HTTP inspection or deployment | pubskill-lib, see [service scope](HOSTED.md) and [VM handoff](HANDOFF.vm.md) |
| Organization-specific doctrine or the decision to export it | skill-lib |

A change to the public implementation of an existing rule belongs here.
Changes to a canonical rule start upstream. [Source propagation](docs/skill-source-sync.md)
explains how the public copy is pinned and checked.

## Reproduce release artifacts

From the release's exact Git commit, install the pinned build tools and build
into two empty directories:

```bash
python -m pip install uv==0.11.18
uv venv --managed-python --python 3.12.13 /tmp/pubskill-build-env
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
run the fixture audit from the extracted sdist and the installed-command smoke
from outside the checkout, and inspect a real consumer. CI exercises the
installed `inspect`, `examine`, `locate`, and `fill` commands with a seeded broken
link, source comparison, and template output. The retired unittest suites are
not invoked; `tests/` retains fixtures only. The dedicated METAPAT workflow
checks its exact sources, package contents, and offline exports separately.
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

The default audit reads function bodies from the selected checkout. It runs
without Git, package manifests or project configuration. A function ID combines
its repository-relative file and lexical name. Each graph edge cites its file
and line.

| Report field | Direction | Evidence |
|---|---|---|
| `function_graphs.consumes` | input → function | A parameter or external binding read by the body, a resolved call, or a callee result used by the caller. |
| `function_graphs.emits` | function → output | A return, yield, argument supplied to a resolved callee, or supported write to state or a stream. |
| `function_graphs.coverage` | | Files analyzed, skipped directories, and source locations where the reader needs more evidence. |

For `def bump(amount, unused): return amount + 1`, the consumption graph
contains `amount`. The emission graph contains the return expression
`amount + 1`. A caller that uses this result consumes the same return endpoint.
For a call whose target cannot be resolved, the call-site edges record the
arguments presented and a result used by the caller. The source location
identifies the call. Its destination and external effects stay unresolved.

To look up the two sides of one function, use its ID from the report:

```bash
jq --arg fn 'logic.py::bump' '.function_graphs | {
  consumes: [.consumes[] | select(.to == $fn)],
  emits: [.emits[] | select(.from == $fn)]
}' graph.json
```

These are static source observations. A branch may never run, a call may fail,
and a dynamic receiver can require runtime evidence.

UCHC 0.2.0a13 reconstructs the source read by the Python and JavaScript/TypeScript readers. The Python reader uses the standard-library AST. The C, C++, Java and Rust readers recover binding events for the integer functions their UCHC profiles accept. The report records failed stages and affected files or calls in `uchc.failures`. Verified calls are listed in `replayed_calls`. JavaScript and TypeScript use a trusted Node
executable and the TypeScript 5.8.3 compiler. To enable the latter outside the
hosted image, install the parser in an operator-controlled location:

```bash
npm install --prefix "$HOME/.local/share/pubskill-parser" --ignore-scripts typescript@5.8.3
export PUBSKILL_TYPESCRIPT="$HOME/.local/share/pubskill-parser/node_modules/typescript/lib/typescript.js"
export PUBSKILL_NODE="$(command -v node)"
```

The worker verifies the compiler digest, parses supplied source in memory and
uses its own compiler settings. Missing readers, unresolved calls and unsupported
source languages appear in coverage. Discovery uses filename extensions, skips
VCS, dependency and cache directories, and leaves symlinks unread.
`--max-file-bytes` (2 MiB) and `--max-total-bytes` (256 MiB) control the
source read budget. A file over either limit gets a coverage entry.

### Metadata checks

To check repository declarations, select the metadata report explicitly:

```bash
pubskill-inspect PATH --metadata --out findings.json
```

This mode reports:

- identity when the target contains `.git` (remote, commit, dirty state)
- inline README links to missing local files, paths outside the repository, or missing headings in local Markdown files
- test-named workflows whose direct run steps consist entirely of literal no-ops.
  Delegated actions and unsupported workflow or shell syntax in those workflows
  produce `hmmm` when the static inspector cannot establish that result
- Python console-script declarations, their source evidence, and any unresolved inspection
- direct local `package.json` script targets whose referenced files are missing or escape the repository
- findings classified as `defect`, `environment`, `external`, `policy`, or `hmmm`

### Audit by URL

With the Python 3.12+ UCHC-backed [skill-lib repository audit](https://github.com/The-Interdependency/skill-lib#repository-audit-by-url) installed, run:

```bash
pubskill-inspect https://github.com/OWNER/REPO --out ./audits
```

The command prints paths to an offline HTML graph and its model-readable JSON. The URL selects the default branch tip. Both views identify its commit. Omitting `--out` writes the pair under the current directory. Local path inspection keeps its existing report format.

Current source reports how it acquired the declarations in `pyproject.toml`
(`python_scripts`) and `package.json` (`package_scripts`). Each record's
`manifest` field distinguishes absent, unreadable, invalid and parsed input.
With `status: inspected`, `entries` maps the declared command names to their results.
An empty object means zero static declarations. When the list could not be
established, `entries` is null and `hmmm` explains the gap. A missing manifest
has status `not_applicable`. Older reports may omit either record.

For Python, the inspector reads the static `[project.scripts]` table. Each
entry includes the declared target and, when available, its source path.

| Entry status | Evidence |
|---|---|
| `function_declared` | The referenced Python source declares the named function. |
| `attribute_absent` | A bounded inspection of simple declarations rules out the requested attribute. |
| `module_source_absent` | The inspected local Python source paths contain no matching module file. |
| `invalid_target` | The declaration has an invalid name or target value. |
| `unresolved` | The source layout, reference, or Python binding needs additional evidence. |

The source check covers flat and `src/` layouts and supported setuptools package
mappings. Its evidence identifies a file in the checkout. Wheel inclusion,
installation, invocation and intended behavior each require a separate check. CLI exit 0 means the inspector wrote its report.

For local Markdown heading links, the inspector recognizes plain ATX headings
(`# Heading`), GitHub-style punctuation and duplicate numbering, and URL-encoded
paths and fragments. A plain heading can verify a link even when other headings
in the same file use richer formatting. Fenced examples, frontmatter, and raw
HTML blocks provide no heading evidence. An unmatched link in a file with
unsupported anchor syntax produces `hmmm`. This check covers inline links from
the root README.

For npm, `declared` records a string command. A missing local target can still
produce a finding for that command. Each entry's `finding_ids` list links to its
findings in this report. A command with an unresolved shell or path
inspection has status `unresolved`. A non-string value has status `invalid_command`.
Other commands retain their results.

Direct script inspection handles interpreter flags and their arguments, such as
`python -W ignore app.py`, `node --require preload.js app.js`, and
`bash -o errexit build.sh`. Shell expansion and indirect launcher commands remain
outside this static inspection contract.

## Locate a Python comparison

Run `pubskill-locate path/to/module.py --line LINE --column COLUMN` from a local
Git repository. It reads the selected comparison from the committed source and
identifies its operands, owning function and docstring. For a repository without
a GitHub origin, pass `--repo-id owner/name`. Supply `--revision` to inspect a
specific commit. The base installation includes the pinned MSDMD projector.

[Operator meaning and evidence](docs/operator-location.md) shows how to add UCHC
interpretation, attach a test result and replay the Stack boundary example.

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

## METAPAT for agents

Share [METAPAT-AGENT.md](bundles/metapat/METAPAT-AGENT.md) directly with an agent.
It contains the use guide, all seven unchanged v5 canonical documents, the
claims ledger, license, and exact source identities. For the complete linked
reference, use the [bundle entry](bundles/metapat/AGENTS.md) or export a ZIP:

```sh
PYTHONPATH=src python -m pubskill_lib.metapat_bundle export --zip ./METAPAT-Agent-Bundle.zip
```

Reading requires no installation. The exporter runs from this checkout with
Python stdlib; it checks source bytes before writing and refuses to overwrite
different content. The bundle is a retained snapshot at METAPAT commit
`548420b2e9f0b3df4dacd99b65390b1c6910f7c0`, with instructions exported from
skill-lib. This attributed reference needs no organization-name substitution.
See [sharing instructions](bundles/metapat/README.md) and
[provenance and maintenance](docs/metapat-bundle.md). Availability in this source
revision does not imply a new package release.

## Org skill templates

Org-only skills ship only as templates under `templates/`. They are not installed
skills. The fill-in generator writes your own copy from a template plus a small
config file (JSON or TOML, one string per field):

```bash
python -m pubskill_lib.fill visitor-intro --config my-org.toml --out .agents/skills
python -m pubskill_lib.fill visitor-intro --config my-org.toml --out .agents/skills --check
```

It writes `<out>/<NAME>/`. It exits non-zero and writes nothing if any field is
missing, empty, or not declared by the template. It refuses to replace different
existing content unless you pass `--force`. `--check` reports drift and writes
nothing. Config values are never printed. Each template's fields are declared in
its `template.json`.

The first organization-derived template, `visitor-intro`, takes your organization
name and the locations of your overview and repository map. Missing settings
refuse the fill. A filled guide directs the agent to mark unavailable source
claims `hmmm`. The synthetic `example-skill` exercises the generator.
See [template configuration and provenance](templates/README.md).

## License

Original files use [MPL-2.0](LICENSE). When distributing modified MPL-covered
files, make their covered source available to recipients under MPL-2.0.
The source distribution also includes [Apache-2.0 imports](ATTRIBUTION.md).

## Canon

Propagation and verification: [Updating the canonical public slice](docs/skill-source-sync.md).

Do not add skills here first. Add them in skill-lib, mark them appropriately, pin the SHA in `SOURCE.md`, then propagate the public slice.

## Vendored skills

The clone and source archive carry 15 pinned skills under `.agents/skills/`.
The wheel exposes the commands in the version table above.

| How to use the skill | Skills in the public source |
|---|---|
| Run a shipped tool | `msdmd` collects metadata, `manifest` generates the `CLAUDE.md` facts block, `llms-build` generates `llms.txt`, and `char-compress` ships a fixture checker. |
| Implement or assess a declared contract | `repo-audit-repair`, `doc-build`, `cap-build`, `deps-build`, `test-build`. The inspector implements selected static checks from this group. |
| Follow an agent procedure | `github-tests`, `ssh-automation`, `sql-queries`, `statistical-analysis`, `explore-data`, `validate-data`. |

[Source pins](SOURCE.md) identify the 14 exact copies and the redacted
[`char-compress` derivative](docs/derived-copies.json). The four imported data
skills retain their [Apache-2.0 attribution](ATTRIBUTION.md).

The unchanged `llms-build` reader is at repo-root `llms/`. For this repository, `tools/build_llms.py` supplies only the owning `docs/llms-source.md` block to that reader, so archived METAPAT instructions remain reference material. Run `python tools/build_llms.py --apply` to regenerate. skill-lib's own `llms/metadata.py` is not shipped here.

```bash
python .agents/skills/manifest/generate.py --root . --check
python tools/build_llms.py --check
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
