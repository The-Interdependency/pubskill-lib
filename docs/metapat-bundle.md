# Maintaining the METAPAT agent bundle

`bundles/metapat/` is an attributed, retained METAPAT reference, authorized by
the owner for direct sharing with agents. The guide originates in
`skill-lib/exports/metapat`; the canonical and supporting documents originate
in `The-Interdependency/metapat`. This is separate from the generic organization
template catalog. It does not alter template redaction, template locks, the
vendored public skill slice, or the org-only `meta` skill.

## Read and share

Point an agent to [the bundle entry](../bundles/metapat/AGENTS.md), attach
[the complete reading packet](../bundles/metapat/METAPAT-AGENT.md), or export the
whole folder/ZIP using the commands in the [bundle README](../bundles/metapat/README.md).
No installation or network is required to read the packet. The exporter uses
Python 3.12+ stdlib and can run directly from this checkout with `PYTHONPATH=src`.
It does not import the inspector's UCHC dependency or execute bundled source.

The packet contains the guide, seven canonical documents in the declared
reading order, the claims ledger, the METAPAT license, and both source
manifests. Source bytes appear between explicit boundaries without altered
links, typography, or formulas. Source headings retain their original levels;
this is a Markdown reading attachment, not a new canonical edition. Exact
upstream URLs accompany each source. The full folder includes all selected
supporting assets and preserves source-relative links. Publication order
organizes access; it does not transfer ownership or claim status.

## Identities and authority

| Participant | Authority | Pinned record |
|---|---|---|
| METAPAT | Canon, definitions, module IDs, claims and evidence statuses | `bundle.json` source and ordered sources |
| skill-lib | Agent-use guide and source selection | `EXPORT_SOURCE.json` |
| pubskill-lib | Packaging, packet framing, reading order implementation and export | Consumer Git commit; work graph records the starting revision |

The [work graph](work-graphs/metapat-agent-bundle.json) pins the participants.
The existing `_source.json` continues to identify the independent public skill
slice and visitor template. METAPAT uses its own versioned provenance records;
adding it does not repin those unrelated exports.

`bundle.json` version 1 is the ordered publication manifest. Each source binds
repository/commit (inherited from `source`), exact path, Git blob, SHA-256, byte
length, first level-one heading where applicable, declared license, source-local
status, and correction target. Sources must retain array positions and the
seven-document reading order. The manifest is itself bound to the exact
skill-lib export through `EXPORT_SOURCE.json`. It explicitly declares retained
snapshot mode and non-transfer boundaries. New fields or changed meanings
require a manifest version change and a corresponding verifier update.

The guide and canon remain MPL-2.0 under their respective source repositories.
Copying them does not transfer their ownership or turn internal derivations into
empirical results. The original license is included. Checksums detect byte
changes; they do not authenticate an author or validate a theory.

## Refresh and corrections

1. Resolve and review an exact METAPAT commit. Read its current canonical
   identity and claims ledger; do not infer canonical membership from filenames.
2. Update the guide or source selection in **skill-lib** first. Keep each source
   status and source license. Any canon correction belongs in **METAPAT**, not
   in this repository or in the guide.
3. Pin the reviewed skill-lib export commit. Copy its `AGENTS.md`, `README.md`,
   and `bundle.json` unchanged. Copy the selected METAPAT files from the exact
   source objects to `source/`. Update `EXPORT_SOURCE.json` from those bytes.
4. Generate `METAPAT-AGENT.md` with `packet_bytes`; do not hand-edit it. Update
   the independent checkout pins in `metapat-bundle.yml` and work-graph pins.
   A review-branch snapshot can be shared, but must not be called merged or
   released. A dependency on an unmerged producer must stay visible in the PR.
5. Run the checks below, build wheel and sdist, and repeat verification from
   an installed wheel outside the checkout. Compare exported source bytes
   with the trusted producer checkouts, not only with bundled hashes.
6. To roll back, restore the prior entire bundle, source pins, packet, and
   relevant packaging changes together. Never mix epochs or delete historical
   failures from the source ledger.

## Verification

From this repository, with trusted sibling checkouts at the recorded commits:

```sh
PYTHONPATH=src python -m pubskill_lib.metapat_bundle verify --source-repo ../metapat --guide-repo ../skill-lib
PYTHONPATH=src python tools/check_metapat_bundle.py
python -m pubskill_lib.fill --verify
python .agents/skills/manifest/generate.py --root . --check
python tools/build_llms.py --check
```

The verifier requires all 29 bundle files and an exactly regenerated packet.
Python-generated bytecode caches for included source scripts are excluded from
publication; the scripts themselves are checked exactly. It rejects changed
bytes, missing or unexpected source files, duplicate/reordered
sources, changed guide bytes, unsupported manifest versions, and symlinks.
The local `tools/build_llms.py` selects only `docs/llms-source.md` for root
instruction publication using the unchanged upstream parser and generator.
Archived source LLMS blocks are preserved but do not become local rules.

Optional trusted checkouts must match recorded commits and every selected
source byte. CI anchors those checkouts independently of bundle metadata.

The focused checker exercises integrity refusals, deterministic ZIP output,
repeatable folder/file exports, refusal to overwrite different content, and
source-to-packet byte preservation. Verification is proportional to this
packaging claim. Existing inspector workflows continue to qualify the public
CLI separately.

## hmmm

- This is a retained snapshot, not automatic synchronization with METAPAT.
- Packaging checks do not establish agent effectiveness or empirical validity.
- Visual fidelity and assistive-technology behavior of third-party Markdown
  viewers vary. The unchanged source files and original diagrams are supplied;
  no universal renderer/accessibility claim is made.
