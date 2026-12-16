---
name: idaes-units-flowsheets
description: "Build IDAES unit models and flowsheets: UnitModelBlockData, ControlVolume0D or ControlVolume1D, Port and Arc connections, expand_arcs, WaterTAP RO, NF, ED, zero-order, PrOMMiS leaching and solvent extraction, PARETO networks, UnitTestHarness. Use when writing a unit model or stream table."
metadata:
  pse-kind: "tool"
  pse-family: "ecosystem"
  pse-tags: "idaes, unit-models, flowsheets, watertap, prommis, pareto"
  pse-routing:
    direct: [unit-models-and-arcs, project-patterns]
    conditional: [flowsheets, numerical-testing, upstream-conventions]
---

# Build IDAES units and connect flowsheets

Read first: [unit models and arcs](../../references/idaes/unit-models-and-arcs.md)
and [project patterns](../../references/idaes/project-patterns.md).

Use `pse:build` for implementation of an accepted design. Follow
[flowsheets](../../references/workflow/flowsheets.md) for specifications,
degrees of freedom and boundary balances.

- Match the control volume to the spatial assumptions. Verify the isolated
  unit's ports, units of measure and conservation equations.
- Connect compatible ports and expand arcs before counting equations.
  Inspect the resulting equalities for missing or duplicate specifications.
- Select the project checks for a WaterTAP train, PrOMMiS circuit or PARETO
  network. Keep network optimization bounds with the reported solution.

From the plugin root, check a saved flowsheet report with its inlet and
outlet streams, energy terms and comparison cases.

```sh
python3 scripts/idaes/flowsheet_report.py --input report.json --out-dir reports --json
```

Review the stream table and balance errors against
[numerical testing](../../references/workflow/numerical-testing.md). For an
upstream change, follow the [repository conventions](../../references/idaes/upstream-conventions.md)
for unit tests and reporting.

Use `pse-visualize:flowsheet` for process diagrams when installed. Otherwise describe unit and stream connectivity in text.
