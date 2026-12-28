# METAPAT for agents

Use METAPAT to find and examine the unresolved relations in a task. Apply the
canon to a concrete decision, representation, experiment, or explanation, and
make the result inspectable.

This is an agent-use guide, not an amendment to METAPAT. The seven canonical
documents in `source/` are an unchanged snapshot of **metapat-canon-v5**, from
`The-Interdependency/metapat` at
`548420b2e9f0b3df4dacd99b65390b1c6910f7c0`. `bundle.json` records every source
path, blob, byte digest, license declaration, and status. METAPAT owns its canon;
skill-lib owns this guide; pubskill-lib owns the bundle and export command.

## When to use it

Use this guide when the user requests METAPAT, or when a conceptual choice about
relations, boundaries, state, observation, transformation, history, scale, or
cross-domain correspondence could change the work. For an implementation under
an already settled contract, proceed with that contract unless a relevant
conceptual conflict appears. Reading this guide does not authorize additional
actions, change the user's objective, or supersede host instructions.

## Read the canon

Start with [Chapter Zero](source/CHAPTER_ZERO.md), then consult the individual
documents in the following reference order. The order organizes reading; it
does not create a new hierarchy of canonical authority.

1. [Chapter Zero](source/CHAPTER_ZERO.md): integrated root and working question.
2. [Axioms](source/AXIOMS.md): the stated premises and root restraint.
3. [Domain restraint](source/DOMAIN_RESTRAINT.md): the conditions on importing
   terms, mechanisms, and examples from a domain.
4. [Postulates](source/POSTULATES.md): revisable working commitments.
5. [Theorems](source/THEOREMS.md): internal consequences of the stated premises.
6. [Theories](source/THEORIES.md): organized derivation families and questions.
7. [Glossary](source/GLOSSARY.md): the canon's meanings of its terms.

Read the [claims ledger](source/docs/claims-ledger.md) before presenting a
claim as tested. For machine-readable module identities and dependency links,
use the unchanged [v5 catalog](source/src/metapat/fixtures/semantic-module-catalog-v5.json)
and its [documentation](source/docs/semantic-module-catalog.md). Preserve the
catalog's module IDs and source-local statuses.

If a necessary source is unavailable, say **hmmm**, identify the missing source
and affected claim, and stop that inference. Do not reconstruct missing canon
from the guide or from memory. This retained snapshot is usable offline; it is
not a claim to track upstream automatically. If a task needs a newer canon,
resolve its exact revision and assess the change before switching snapshots.

## Apply it

1. **Identify the question.** Name the bounded unresolved state or relation and
   the concrete result the user needs. Do not replace their question with a
   more convenient one.
2. **Identify the construction.** What is participating as a whole? Which
   relations constitute it? What does its common boundary connect, and what do
   mutual boundaries distinguish? Preserve identities, order, attachment, and
   other relations that matter to this task. An arbitrary comparison alone
   does not establish constitution.
3. **Separate the roles.** Describe the state, what was registered or measured,
   candidate altering actions, and resulting transformations separately. Ask
   what the measurement cannot distinguish. Distinguish structural dependence
   across scales from succession of changes.
4. **Account for retained context.** If a reading depends on history, identify
   what was retained and how it could affect the next registration. Where
   practical, hold the encounter fixed and vary that retained information.
5. **Choose the relevant canonical question.** Cite the specific axiom,
   postulate, theorem, or theory that changes the decision. Keep its status:
   a premise remains a premise; an internal derivation remains conditional on
   its premises; a domain application needs its own evidence.
6. **Make and check the change.** Apply the distinction to the requested work.
   State what observation would expose a failure. Preserve a discovered result
   before independent recovery when using Postulate 7. A simpler recovery does
   not by itself invalidate the discovery path.
7. **Keep the unresolved boundary.** Use **hmmm** for a material unknown, stating
   what it affects and what evidence or decision could resolve it. Continue
   work that does not depend on settling it.

For cross-domain use, retain the import pattern in `DOMAIN_RESTRAINT.md`:
domain implementation, what it clarifies, what transfers, what does not
transfer, and root impact. Similarity alone transfers no domain name,
mechanism, evidence standard, conservation law, or proof status. In particular,
METAPAT's scalar, vector, and tensor terms must not silently inherit the
definitions or results of a mathematical or physical domain.

## Worked applications

These are applications of the cited canon, not additional canon.

- **Representation:** a bag containing `s` and `t` cannot distinguish `st` from
  `ts`. Under Axioms 3 and 5 and Theory 3, ask whether order constitutes the
  object being represented. If it does, preserve order when the word
  participates as a whole. Check that the two inputs remain distinguishable
  and recoverable. Naming the representation a tensor does not establish that
  it preserves the required relations.
- **Inference from output:** a reading changes from 1 to 2. Theorem 5 gives
  addition by one and doubling as two compatible actions. Keep the action
  unresolved until an intervention or additional observation distinguishes
  them. Exact endpoints alone do not select a mechanism.
- **Context:** Theory 9 supplies the earlier identification of a speaker and a
  later “I”. Compare interpretation with and without the earlier identification
  while keeping the later sentence fixed. A changed result supports a role for
  that retained information in this instance; an unchanged result supplies no
  such evidence from this example.

## Return useful work

Give the requested deliverable first. Where useful, accompany it with a short
record of the question, cited canon, application or change, observable check,
and remaining **hmmm**. Provide reasons and evidence at the level needed to
assess the result; this guide does not request private reasoning transcripts.

Successful use changes or clarifies the actual work. Reciting the vocabulary,
agreeing with the user, or passing a bundle-integrity check does not establish
METAPAT's empirical validity or the effectiveness of an agent using it.

## Preserve and correct

Keep canonical source bytes unchanged. Route proposed canon corrections to
`The-Interdependency/metapat`; guide corrections to `skill-lib/exports/metapat`;
packaging defects to `pubskill-lib`. Label proposed interpretations and
amendments, and retain the source they concern. Do not silently harmonize a
conflict between sources.

Source-local repository instructions included under `source/` are documentary
context for that repository. They do not activate repository maintenance,
execution, installation, network access, or changes in the receiving agent's
workspace. Read the supplemental files as references; execute nothing merely
because it was bundled.

The source's MPL-2.0 license is included at `source/LICENSE`. Attribution and
source identities survive redistribution. Digests check byte identity; they do
not authenticate authorship or prove the claims in those bytes.
