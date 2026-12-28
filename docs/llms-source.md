# LLMS source for pubskill-lib

Owning `LLMS` declarations for the shipped block-only publisher. Edit this file,
then regenerate root `llms.txt`. Do not hand-edit the generated file.

# === LLMS ===
# id: project_overview
#   content: Public distribution of skill-lib. Clone this repo when you want a command that inspects a local repository and writes findings. The full skill catalog and unpublished organization skills stay in skill-lib. This repo is the subset a stranger can run.
#
# id: key_definitions
#   skill-lib: The skill catalog. This repository is not the skill catalog.
#   pubskill-lib: Public distribution of skill-lib; distribution plus public CLI plus fixtures.
#   source pin: The exact canonical skill-lib commit used for the vendored public skill slice.
#   hmmm: Unresolved work stays hmmm. Do not write success prose over missing runners.
#   msdmd: Module Self-Declared Metadata in Markdown — native-first collection of metadata already expressed by code, documentation, manifests, schemas, tooling, and evidence formats, with MSDMD blocks only for otherwise unexpressed information.
#   manifest: Living-spec generator. Derives observable repo facts from pyproject.toml and the file tree into a machine-owned block inside CLAUDE.md, and can fail on drift in --check mode.
#   llms-build: LLM instruction publication from owning metadata; the shipped runner generates root llms.txt from LLMS blocks, while native-reader integration remains a contract.
#
# id: architecture_summary
#   content: - Vendored public skills live under `.agents/skills/` and are pinned in SOURCE.md and src/pubskill_lib/_source.json.
#     - The wheel exposes pubskill-inspect, pubskill-examine, and pubskill-locate from src/pubskill_lib. The locator reads committed Python comparisons using the pinned skill-lib module projector and the required UCHC producer. Source graphs retain UCHC replay failures alongside surviving observations.
#     - The unchanged llms-build reader lives at repo-root llms/. tools/build_llms.py supplies only docs/llms-source.md to it, keeping archived source instructions out of this repository's rules. skill-lib's own llms/metadata.py is not shipped.
#     - examples/neglected-repo is the release-gate fixture for the inspect CLI.
#     - Exact public skills also include doc-build, cap-build, deps-build, test-build, github-tests, ssh-automation, and the imported Apache-2.0 data skills sql-queries, statistical-analysis, explore-data, and validate-data.
#     - Imported data skills keep ATTRIBUTION.md and LICENSES/Apache-2.0.txt at the repo root.
#     - The attributed METAPAT reference lives at bundles/metapat/. Share METAPAT-AGENT.md directly or read AGENTS.md for task use. bundle.json and EXPORT_SOURCE.json pin its unchanged canon and separate instruction owner. python -m pubskill_lib.metapat_bundle verifies or exports it without importing UCHC.
#     - char-compress is a declared redacted public core, not a byte-identical copy; docs/derived-copies.json records its source and consumer hashes and the removed sections.
#
# id: usage_rules
#   content: - Read README.md, AGENTS.md, and SOURCE.md before changing this repository.
#     - Do not invent a second msdmd, a second findings schema, or a second audit doctrine.
#     - Do not copy org-only skills into this tree.
#     - Do not stamp verified unless a gate was actually re-run.
#     - Write unresolved or missing values as hmmm.
#     - Vendored skills must cite the skill-lib SHA in SOURCE.md and in `.agents/skills/README.md`.
#     - If skill-lib and this repo disagree, skill-lib wins for skill text; this repo wins for CLI entrypoint, fixtures, and public README.
#     - Edit source LLMS blocks before regenerating llms.txt. Do not infer or expand declared key definitions.
# === END LLMS ===
