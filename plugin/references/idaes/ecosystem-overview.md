# IDAES ecosystem overview

`pse:idaes` and the five specialist skills below apply the
[operating model](../workflow/operating-model.md#operating-model) to IDAES projects.
Use [flowsheets](../workflow/flowsheets.md#process-flowsheets) for structure,
degrees of freedom and solver diagnosis,
[failure triage](../workflow/failure-triage.md#failure-triage) for numerical
failures and [numerical testing](../workflow/numerical-testing.md#numerical-testing)
for verification.

## Repository map

**Follow the owning project.** Locate the code that defines the model and the
repository that will receive the change. Projects share IDAES APIs but set
different testing and contribution rules.

| Project | Public repositories | Documentation |
| --- | --- | --- |
| IDAES core | [IDAES/idaes-pse](https://github.com/IDAES/idaes-pse), [examples](https://github.com/IDAES/examples), [examples-pse](https://github.com/IDAES/examples-pse), [idaes-gtep](https://github.com/IDAES/idaes-gtep) | [IDAES](https://idaes-pse.readthedocs.io/en/stable/) |
| PrOMMiS | [prommis/prommis](https://github.com/prommis/prommis) | [PrOMMiS](https://prommis.readthedocs.io/en/latest/) |
| WaterTAP | [watertap-org/watertap](https://github.com/watertap-org/watertap), [reaktoro-pse](https://github.com/watertap-org/reaktoro-pse), [watertap-reflo](https://github.com/watertap-org/watertap-reflo) | [WaterTAP](https://watertap.readthedocs.io/en/stable/) |
| PARETO | [project-pareto/project-pareto](https://github.com/project-pareto/project-pareto) | [PARETO](https://pareto.readthedocs.io/en/latest/) |

## Ecosystem detection

**Check the active environment.** Compare dependencies in `pyproject.toml` and
`setup.cfg` with the model's imports and the packages reported by
`python3 scripts/idaes/env_inventory.py` under the model's interpreter.
An installed package may serve another project, and the checkout may expect
different import paths.

## Skill routing map

**Start with the engineering question.** Read the references for the affected
part of the model so that a solver symptom alone does not dictate the change.

| Skill | Question and references |
| --- | --- |
| `pse:idaes` | Which [project](./ecosystem-overview.md#repository-map) and [upstream conventions](./upstream-conventions.md) apply? |
| `pse:idaes-diagnose` | What do [diagnostics](./diagnostics-playbook.md) or [Ipopt restoration iterations](./ipopt-restoration-triage.md) reveal? |
| `pse:idaes-scale-init` | How should the model be [scaled](./scaling-playbook.md) and [initialized](./initialization-homotopy.md)? |
| `pse:idaes-properties` | Which [properties](./property-packages.md) and [reactions](./reaction-and-speciation.md) describe the material? |
| `pse:idaes-units-flowsheets` | How do [units and arcs](./unit-models-and-arcs.md) fit [project patterns](./project-patterns.md)? |
| `pse:idaes-costing` | How do [costing blocks](./costing-blocks.md) combine unit costs into plant totals? |

## Deterministic helper index

**Record the check with the model.** Run the relevant script from the plugin
and retain its output with the case so others can reproduce the observation.

| Script | What to inspect |
| --- | --- |
| `scripts/workflow/upstream_preflight.py` | Repository checks and proposed changes |
| `scripts/idaes/env_inventory.py` | Installed packages, imports and symbols |
| `scripts/idaes/collect_idaes_diagnostics.py` | Structural and numerical diagnostics in JSON |
| `scripts/idaes/audit_scaling.py` | Variable and constraint scaling |
| `scripts/idaes/verify_property_block.py` | Property block checks |
| `scripts/idaes/flowsheet_report.py` | Machine-readable stream tables, overall mass and energy balance closure, and four-item convergence checklist |
| `scripts/idaes/verify_costing_order.py` | Costing block construction order |

## Interoperation with DOE PrOMMiS skills

**Interactive work.** Use [prommis/pse-skills](https://github.com/prommis/pse-skills) when installed for interactive `FlowsheetRunner` construction (`prommis-build-flowsheet`), guarded `.fix()` edits (`prommis-change-value`) and beginner explanations (`prommis-explain-diagnostics`).
Otherwise build and edit directly with Pyomo and IDAES APIs, then diagnose
with `DiagnosticsToolbox` and `scripts/idaes/collect_idaes_diagnostics.py`.

**Import lookup.** Use `prommis-help-imports` from `prommis/pse-skills` when installed to locate symbols in the active environment.
Otherwise run `scripts/idaes/env_inventory.py --check-imports` or use its
`--symbol` option for a specific name.

**Engineering verification.** Keep deterministic JSON diagnostic capture,
root-cause analysis, scaling, initialization, properties, unit models and
costing with the IDAES specialists. Verify findings against project
tests and use `pse:idaes` for upstream pull request preflight so maintainers
can reproduce the evidence independently of the interactive session.
