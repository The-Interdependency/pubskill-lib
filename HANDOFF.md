# HANDOFF — populate pubskill-lib with clone utility

This file is the work order. Execute in order. Do not skip to features.

If the host is a VM, read `HANDOFF.vm.md` first. VM default: steps A–F only. No push, no tag, no skill-lib writes.

Owner repo: `The-Interdependency/pubskill-lib`  
Canon: `The-Interdependency/skill-lib`  
Current pin: see `SOURCE.md`  
Public claims: `README.md`  
Agent contract: `AGENTS.md`  
VM contract: `HANDOFF.vm.md`

## Goal

A stranger clones this repository, runs the commands in README.md, and gets a findings file for `examples/neglected-repo`.

That was the `v0.2.0` release gate. `v0.2.0` is already published and immutable; the current source line is `0.2.1`. A VM receipt is not a tag, and an implementation on `main` is not a later published release.

## Current closure

- The clean-checkout gate runs in GitHub CI on Python 3.12 and 3.13.
- `v0.2.0` is published and immutable. Do not recreate, move, or republish that tag; the next publication must use the current source version or a later explicitly selected version after its release gate passes.
- Provider base-URL overrides are operator configuration: they may come from the process environment, never from a repository `.env` file.

## Non-goals for this handoff

- Do not port the full skill-lib catalog.
- Do not add `--fix-one` to v0.2; remote execution and repair require later versioned work.
- Do not host a SaaS.
- Do not rewrite msdmd.
- Do not add Way / UCNS / energy text to README.

## Prerequisite in skill-lib

Only if `WRITE_CANON=1`:

1. Add `status` (`runnable` | `contract` | `org-only`) and optional `runner` to `skills.json`.
2. Mark only skills that execute in-repo as `runnable`.
3. Confirm `python -m unittest discover -s tests` passes on a clean skill-lib clone.

VM default: skip this block. Implement the inspect CLI here. Follow repo-audit-repair classes. Do not invent a sixth class.

Allowed classes: `defect`, `environment`, `external`, `policy`, `hmmm`.

## Target tree

This was the original first-tag target. Its test modules have since been
retired; the current `tests/` directory contains fixtures only. Use the current
verification commands in Step F rather than recreating those suites.

```
pubskill-lib/
  README.md
  AGENTS.md
  SOURCE.md
  HANDOFF.md
  HANDOFF.vm.md
  LICENSE
  pyproject.toml
  src/pubskill_lib/
    __init__.py
    audit.py
    schema.py
  tests/
    test_audit_fixture.py
    test_schema.py
  examples/neglected-repo/
    README.md
    pyproject.toml
    .github/workflows/ci.yml
    tests/test_dummy.py
    expected-findings.json
  .agents/skills/README.md
  .agents/skills/<slice>/
  .github/workflows/ci.yml
```

## Step A — package skeleton

Create `pyproject.toml` so `pip install -r requirements-operators.txt -e .` works on Python 3.12+ with the pinned UCHC producer.

Package name: `pubskill-lib`  
Import name: `pubskill_lib`  
Inspector entry point: `pubskill-audit` in the published v0.2.0 wheel, replaced by `pubskill-inspect` in 0.2.1. Both use `python -m pubskill_lib.audit`.

Acceptance:

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements-operators.txt -e .
python -c "import pubskill_lib"
```

## Step B — findings schema

Metadata-mode `findings.json` shape:

```json
{
  "schema_version": 1,
  "tool": "pubskill-lib",
  "source_pin": "<skill-lib SHA or hmmm>",
  "target": {
    "path": "",
    "commit": "hmmm",
    "remote": "hmmm",
    "dirty": false
  },
  "surfaces": [],
  "package_scripts": {"source": "package.json", "manifest": "absent", "status": "not_applicable", "entries": null},
  "python_scripts": {"source": "pyproject.toml", "manifest": "absent", "status": "not_applicable", "entries": null},
  "findings": [
    {
      "id": "F001",
      "surface": "docs|ci|deps|identity|tests",
      "claim": "",
      "evidence": "",
      "class": "defect",
      "owner": "repository|environment|external|policy|hmmm",
      "verified": false
    }
  ],
  "hmmm": []
}
```

Metadata-mode reports include `python_scripts` and `package_scripts`. Earlier schema-v1 reports may omit either field.
See the Inspect CLI section in README.md for the manifest and per-command outcomes.

`verified` defaults false. Absence of a finding is not health.

## Step C — inspect CLI (no execute by default)

```bash
python -m pubskill_lib.audit PATH --out graph.json
python -m pubskill_lib.audit PATH --metadata --out findings.json
```

The default report carries `function_graphs.consumes`, `function_graphs.emits`, functions and source coverage.

The metadata mode checks the following surfaces.

- read README, `pyproject.toml`, `package.json`, and `.github/workflows/*`
- record identity if `.git` exists, else `hmmm`
- flag README links to missing local files or paths that escape the repository
- flag workflows that claim tests but only `echo`/no-op
- record acquisition of Python console-script declarations and inspect supported local module and function targets
- flag direct local `package.json` script targets invoked by node/python/bash/sh when the referenced file is missing or escapes the repository
- do not install target deps
- do not run target tests

Exit 0 if the tool ran. Do not exit nonzero just because the target repo is sick. Exit nonzero for tool/schema failures.

## Step D — fixture

`examples/neglected-repo` must contain at least three evidenced defects the CLI will see without execution:

1. README references a file that does not exist
2. CI workflow named like tests that does not invoke a test runner
3. a declared script or extra path that is missing

Write `expected-findings.json` from the CLI output, then lock it.

Acceptance:

```bash
python -m pubskill_lib.audit examples/neglected-repo --metadata --out /tmp/out.json
```

Compare on `id`, `class`, and `surface`.

## Step E — vendor the slice

Optional if time or disk is scarce. Prefer A–D first.

From skill-lib at the SOURCE.md SHA, copy the exact public slice listed in `SOURCE.md` and `.agents/skills/README.md` into `.agents/skills/`, and write that README with the same SHA while preserving the declared derived-copy section for `char-compress`. Copy the portable `llms` runner (`llms/__init__.py`, `llms/build.py`) to the repo root so `python -m llms.build` works. When imported Apache-2.0 skills are in the slice, also copy `ATTRIBUTION.md` and `LICENSES/Apache-2.0.txt`. Do not copy skill-lib's own `llms/metadata.py`, org-only skills, or the rest of skill-lib. Do not overwrite `char-compress` with `propagate_skills.py`.

## Step F — current verification in this repo

```bash
python -m pip install -r requirements-operators.txt -e .
python -m pubskill_lib.fill --verify
python -m pubskill_lib.metapat_bundle verify
python -m pubskill_lib.audit examples/neglected-repo --metadata --out /tmp/out.json
python .agents/skills/manifest/generate.py --root . --check
python tools/build_llms.py --check
```

CI runs the package checks on Python 3.12 and 3.13, compares two reproducible
builds, replays the fixture from the sdist, and exercises the installed CLI from
outside the checkout. METAPAT has its own source and export gate. Empty unittest
discovery is not an active gate. The VM does not push unless `PUSH=1`.

## Step G — close the public door

Not a VM default. Requires `PUSH=1`.

1. Merge only a head that passes the full gate and required review.
2. For the next release, create a new tag that exactly matches the accepted source version and release commit. Never reuse or move `v0.2.0`.
3. Claim that release as shipped only after its new tag exists and points at the accepted release commit.
4. Add this repo to skill-lib consumer list only with `WRITE_CANON=1`.

## Done / not done

Done at a verified release head: clean clone → install → package and installed-CLI checks → audit fixture → findings.json.

Not done: stars, SaaS, full catalog, remote execution/repair, architectural-drift theater, selling VERIFIED on the zip.

## hmmm

- Remote URL inspection, remote commit selection, target execution, and repair semantics remain outside v0.2 until separately specified.
- The fixture is continuously checked against live CLI output on `id`, `class`, and `surface`; provenance of its original byte-for-byte generation is not retained.
