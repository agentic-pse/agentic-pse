# Scientific context

repository role: analysis

## Agent role

Setup records one `agent role: <discipline and specialization>` line here,
followed by one paragraph of project-specific responsibilities. The role is a
working mandate applied to investigation, implementation, review, handoffs,
and responses; it is not a credential.

## Question and intended use

State the scientific question, intended decision or use, and the domain in which conclusions may apply.

## Owners

Name the accountable owners for the scientific question, source data, model,
analysis, and writing.

## Scientific map

- Formulation: `docs/pse/formulation.md` when enabled
- Methods: `docs/pse/methods.md` when enabled
- Verification, validation, and uncertainty: `docs/pse/evidence.md` when enabled
- Scientific decisions: `docs/pse/decisions/` when enabled
- Analyses: root `analyses/<short-id>/`
- Manuscript sources: `docs/pse/latex/` when writing is enabled
- Bibliography: `docs/pse/latex/references.bib` when writing is enabled
- Better BibTeX export, if copied: add a standalone `bibliography export:`
  line with the `.bib` path
- Zotero Companion: record the configured capability and project collection,
  or state that no Companion authority is configured

## Analysis authority

`analyses/authority.json` names each live study's reviewed `current` and
`supporting` files; the first study enrollment creates it. Runs in progress
stay in ignored `.pse-runs/<study>/<run>/`.

## Source authority

Name the source hierarchy and exact location of project-approved equations, parameters, data, reference cases, and tolerances.

## Claim boundaries

State supported uses, excluded phenomena, validity limits, and unresolved scientific questions.
