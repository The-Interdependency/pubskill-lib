# METAPAT agent bundle

An offline, attributed reference for agents using **metapat-canon-v5**. The canon
is copied unchanged from `The-Interdependency/metapat` at
`548420b2e9f0b3df4dacd99b65390b1c6910f7c0`; the instructions explain how to apply
it to a task without changing its premises, definitions, or claim statuses.

## Share with an agent

Attach **METAPAT-AGENT.md** for a single-file handoff. It contains this use guide,
all seven canonical documents, the claims ledger, license, and source manifest.
For all linked supporting material, share the ZIP or the complete folder and
point the agent to **AGENTS.md**.

Copy this prompt, replacing the task line:

```text
Use the attached METAPAT agent bundle for the following task.
Read the agent-use guide and relevant canonical sources. Preserve the supplied
canon and its source-local claim statuses. Apply it to the actual work, give a
checkable result, and identify any material unresolved point as hmmm.

Task: [describe the work]
```

The source snapshot is usable without Python, installation, or network access.
The full folder preserves source-relative links. In the single-file packet,
each source boundary gives its immutable upstream URL; relative links inside
the unchanged source text refer to the full folder or upstream repository.
Supplementary diagrams and code are references and are not needed to begin.

## Contents and provenance

- `AGENTS.md`: use instructions, owned by skill-lib.
- `bundle.json`: ordered canon and supporting-source identities.
- `EXPORT_SOURCE.json`: exact skill-lib export revision and file digests.
- `source/`: unchanged METAPAT sources and their MPL-2.0 license.
- `METAPAT-AGENT.md`: generated reading packet, not a separate canon.

The published folder lives at `pubskill-lib/bundles/metapat`. From a
pubskill-lib checkout, verify and export it without installing dependencies:

```sh
PYTHONPATH=src python -m pubskill_lib.metapat_bundle verify
PYTHONPATH=src python -m pubskill_lib.metapat_bundle export --out ./metapat-agent
PYTHONPATH=src python -m pubskill_lib.metapat_bundle export --zip ./METAPAT-Agent-Bundle.zip
PYTHONPATH=src python -m pubskill_lib.metapat_bundle export --packet ./METAPAT-AGENT.md
```

The same module commands work after installation of a wheel containing this
bundle, without the `PYTHONPATH=src` prefix. No new package release is implied
by this source addition. Export refuses to overwrite different content.

This directory in **skill-lib** owns only the guide and source-selection
manifest. **pubskill-lib** materializes the bundle. **METAPAT** retains canonical
authority. Corrections follow those owners; changing a copy does not amend the
canon. The framework's effectiveness for a particular task remains something
to evaluate, rather than a property established by packaging it.
