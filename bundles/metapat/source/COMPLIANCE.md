# METAPAT compliance surface

Date: 2026-09-15

## Authority

- Meta Energy Theory doctrine: `The-Interdependency/metapat`.
- Reusable build/evidence doctrine: `The-Interdependency/skill-lib`.
- Canon source: `CHAPTER_ZERO.md`, `AXIOMS.md`, `POSTULATES.md`, `THEOREMS.md`, `THEORIES.md`, `GLOSSARY.md`, and `DOMAIN_RESTRAINT.md`.

If a repo-local skill conflicts with upstream `skill-lib`, upstream governs the skill contract. METAPAT governs Meta Energy Theory doctrine.

## Standing gates

| Surface | Command | Required result |
|---|---|---|
| Generated metadata | `python tools/generate_msdmd.py --check` | committed `metapat_msdmd.ts` is byte-current |
| Complete canon bytes | `python -c "from pathlib import Path; import metapat; metapat.assert_canon_files_match(Path('.'))"` | every canon-bearing file matches its declared Git blob identity |
| Canon semantic fixtures | `python tools/generate_catalog.py --check` | `root-spine-envelope-v5.json` and `semantic-module-catalog-v5.json` are current |
| Catalog source integrity | `python -c "from pathlib import Path; import metapat; metapat.assert_catalog_complete(); metapat.assert_catalog_sources_match(Path('.'))"` | every module and relation resolves to exact canon text |
| Application fixtures | `python tools/generate_application_fixtures.py --check` | packaged v5 application fixtures are current |
| Application source integrity | CI application catalog/source step, including `epac_join_terms_application_module` | every application resolves to its exact catalog identities and source statements |
| Actual UCNS integration | CI pinned-producer job | actual UCNS object, exact provenance, strict roundtrip, no theorem/validity transfer |
| Distribution | `python -m build && python -m twine check dist/*` | source and wheel artifacts valid |
| Clean wheel | install `dist/*.whl` in a clean environment | version, typing marker, v5 fixtures, identity, and dependency-free base import pass |

GitHub Actions is the standing execution evidence. A local run is supporting evidence only and does not supersede a later failing run of the same command.

## Canon identity status

The current canon epoch is `metapat-canon-v5`. Identity schema `5.0.0` binds the exact v5 importable shape and exact bytes of every canon-bearing Markdown file. Earlier consumers, including v4 schema `4.0.0`, reject this identity until explicitly migrated.

The root is:

```text
Thing is that which is.
A boundary simultaneously separates and connects its participants.
State is the configuration of a thing’s constitutive relations.
A simplex is a thing with boundary and state.
A tensor is a thing constituted through relations among simplexes.
```

The extension is:

```text
Relate is this to that.
The constitution of unity through relational multiplicity.
A vector is an action that alters state.
Scalar measurements constrain inference about vectors. Different vectors can produce the same measured change.
Scalar is a state metric.
Transformation is the resulting reconfiguration of constitutive relations.
Time is sequential transformation.
Structural recurrence does not transfer a domain term.
```

Tensor is not primitive before simplex in v5. Scalar is not state. Energy-state is not a root primitive. Energy is domain-qualified rather than a universal name for state transformation.

## Semantic catalog status

Catalog schema `1.0.0`, version `metapat-semantic-catalog-v5`, materializes:

```text
1 root
12 axioms
7 postulates
8 theorems
12 theories
40 modules
50 exact derived-from relations
```

Every module and relation carries exact source provenance, bounded status, unresolved constraints where present, and deterministic identity. Catalog ancestry is not formal proof or constitutive payload containment.

## Application status

Application-module wire schema `3.0.0` binds domain applications to exact v5 catalog identities without changing canon and rejects the earlier `2.0.0` parser epoch.

Quantum magnetism remains `CROSS-DOMAIN-HYPOTHESIS`; the electromagnetic-pipe application remains `EMPIRICAL-FRONTIER`. Their evidence remains answerable to their physical domains.

EPAC join terms remain `CROSS-DOMAIN-HYPOTHESIS`. Their twelve bindings keep
origin properties separate from scalar readouts, omit Vector for static bearing,
and require resulting property change and actual sequential occurrence before
licensing Transformation and Time. These are consumer evidence obligations;
declaration/source checks do not establish downstream execution.

Application records keep these validity/transfer fields false unless independently established:

```text
metapat_validity_claim
domain_validity_claim
measurement_validity_claim
ucns_theorem_status_transfer
ucns_topology_claim
```

Catalog binding establishes provenance, not domain validation, proof, measurement validity, or UCNS topology.

## Envelope, UCNS, and Phi status

`MetapatModuleEnvelope` schema `3.0.0` rejects unknown, missing, or incorrectly typed fields. The v5 envelope wire epoch is intentionally incompatible with the prior `2.0.0` epoch: neither parser epoch may silently accept the other, and migration requires an explicit rebind to the v5 canon and provenance identities. `UCNSAdaptationRecord` wire `3.0.0` also rejects its prior `2.0.0` epoch and validates the embedded envelope schema, provenance digest, and exact v5 canon identity, so the outer cross-repository record cannot bypass that boundary. The actual-UCNS adapter retains exact semantic provenance while keeping representation authority in UCNS and default `external-provenance` mapping.

`UCNSPhiPolicy` permits only explicit `constitutive-simultaneous` authorization. Application bindings, catalog ancestry, temporal succession, adjacency, provenance, alternatives, external symmetry action, and arbitrary association remain insufficient to establish containment.

## Cross-domain falsification

Different domains may independently expose common structures and actions. A candidate survives only while independent domain comparisons fail to add, split, refine, or falsify it. Similarity alone is insufficient; domain-specific implementation and vocabulary must be removed before structural transfer is claimed, and domain terms require independent target-domain license.

## Explicit exclusions

METAPAT does not replace UCNS geometry, EDCM measurement, physics evidence, formal proof, or application-domain validation.

No UCNS theorem/proof status transfers to METAPAT, its catalog, an application, EDCM, or another consumer merely through binding or adaptation.

## hmmm

Completeness is never presumed. Physical validation of current applications and downstream consumer-epoch migration remain outside the canon rotation and require their owning evidence/repositories.
