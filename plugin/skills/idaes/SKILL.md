---
name: idaes
description: "Apply IDAES, PrOMMiS, WaterTAP, and PARETO conventions to Pyomo flowsheet models, unit models, and property packages (CustomScalerBase, DiagnosticsToolbox, UnitTestHarness, costing) and preflight upstream PRs. Use when asked to build IDAES-family models or \"is this branch ready for an upstream PR\"."
metadata:
  pse-kind: "tool"
  pse-family: "ecosystem"
  pse-tags: "idaes, prommis, watertap, pareto, upstream"
  pse-routing:
    direct: [idaes-ecosystem]
    conditional: [failure-triage, flowsheets, numerical-testing]
---

# IDAES ecosystem conventions and upstream preflight

Read first: [idaes-ecosystem](../../references/workflow/idaes-ecosystem.md).

Inherit core scientific, numerical, project, and language decisions. The lead
rule is [the repository outranks this note](../../references/workflow/idaes-ecosystem.md#repository-gates-first):
read the repository's own `conftest.py`, `pyproject.toml`, `pytest.ini`, CI
workflows, developer docs, and `.github/PULL_REQUEST_TEMPLATE.md` first;
cached ecosystem notes go stale.

Then read only the section for the repository in front of you:
[IDAES core](../../references/workflow/idaes-ecosystem.md#idaes-core),
[PrOMMiS](../../references/workflow/idaes-ecosystem.md#prommis),
[WaterTAP and Reaktoro](../../references/workflow/idaes-ecosystem.md#watertap-and-reaktoro), or
[PARETO](../../references/workflow/idaes-ecosystem.md#pareto).

If the host has `prommis-explain-diagnostics` or `prommis-help-imports`
installed, follow [interoperation with PrOMMiS skills](../../references/workflow/idaes-ecosystem.md#interoperation-with-prommis-skills):
they own live environment and import inspection and fresh-process diagnostic
capture; this skill adds root-cause triage, verification, and preflight.

Before a commit or pull request to an upstream repository, run
`scripts/workflow/upstream_preflight.py --repo <checkout>` (add `--staged`
before a commit) and fix every error it reports. Then run the check commands it
lists, fill the pull request template, and draft any AI-use disclosure from what
the session did; see [preflight before a pull request](../../references/workflow/idaes-ecosystem.md#repository-gates-first).

Route an infeasible, nonconverging, or slow solve to `pse:diagnose` with
[failure-triage](../../references/workflow/failure-triage.md); flowsheet
structure and degrees of freedom follow
[flowsheets](../../references/workflow/flowsheets.md); test selection and
tolerances follow [numerical-testing](../../references/workflow/numerical-testing.md).
Implementation of an accepted model change belongs to `pse:build`, and a
process diagram of the model goes to `pse-visualize:flowsheet` when installed (otherwise describe unit and stream connectivity in text or a project schematic).
