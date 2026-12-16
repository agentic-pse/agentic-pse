---
name: idaes
description: "Route IDAES, PrOMMiS, WaterTAP, and PARETO work: detect the ecosystem, installed versions, and import paths, pick the IDAES skill, and preflight upstream pull requests (markers, license headers, PR template). Use when asked \"is this branch ready for an upstream PR\" or which IDAES tool applies."
metadata:
  pse-kind: "tool"
  pse-family: "ecosystem"
  pse-tags: "idaes, prommis, watertap, pareto, upstream"
  pse-routing:
    direct: [ecosystem-overview, upstream-conventions]
    conditional: [numerical-testing]
---

# Choose an IDAES tool and check upstream requirements

Read first: [ecosystem overview](../../references/idaes/ecosystem-overview.md)
and [upstream conventions](../../references/idaes/upstream-conventions.md).

Identify the [owning repository](../../references/idaes/ecosystem-overview.md#repository-map)
from the model source and dependency files. From the plugin root, use the
model's interpreter to check installed versions and imports in trusted code.

```sh
python3 scripts/idaes/env_inventory.py --check-imports source.py --json
```

Use the [skill routing map](../../references/idaes/ecosystem-overview.md#skill-routing-map)
to select the tool for the engineering question.

- Use `pse:idaes-diagnose` for failures and `pse:idaes-scale-init` for scaling
  and initialization.
- Use `pse:idaes-properties` for states and reactions, `pse:idaes-units-flowsheets`
  for connected units and `pse:idaes-costing` for cost calculations.

Use [prommis/pse-skills](../../references/idaes/ecosystem-overview.md#interoperation-with-doe-prommis-skills) when installed for interactive edits, explanations and import help.
Otherwise use the project's builder, the inventory above and the diagnostic
collector in `pse:idaes-diagnose`. Keep the collector's evidence either way.

Before an upstream submission, follow the [shared checks](../../references/idaes/upstream-conventions.md#shared-checks)
and the repository's current test configuration, CI and pull request template.
Run `python3 scripts/workflow/upstream_preflight.py --repo <checkout>` on the
branch and add `--staged` for a staged change. Resolve reported errors, run
the listed checks and draft any disclosure from the assistance actually used.
Use [numerical testing](../../references/workflow/numerical-testing.md) for
reference cases and tolerances.
