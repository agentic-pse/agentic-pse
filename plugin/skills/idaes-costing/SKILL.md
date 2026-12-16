---
name: idaes-costing
description: "Cost IDAES flowsheets: FlowsheetCostingBlock, UnitModelCostingBlock, PrOMMiS QGESSCostingData, WaterTAPCostingBlockData base_currency and base_period, TIC, cost_process before add_LCOW, CEPCI escalation, capacity scaling exponents. Use when adding unit costing, LCOW, or capital and operating cost."
metadata:
  pse-kind: "tool"
  pse-family: "ecosystem"
  pse-tags: "idaes, costing, tea, watertap, prommis"
  pse-routing:
    direct: [costing-blocks]
    conditional: [dynamics-and-tea, unit-models-and-arcs, numerical-testing]
---

# Check IDAES costing blocks and process totals

Read first: [costing blocks](../../references/idaes/costing-blocks.md).
Use [techno-economic analysis](../../references/workflow/dynamics-and-tea.md)
to define the plant boundary, cost year and escalation basis.

Map each costed item to the [unit models and streams](../../references/idaes/unit-models-and-arcs.md)
inside that boundary. Identify the product stream used for levelized cost.

- Set the flowsheet currency, period and installation factors before
  attaching unit costing blocks. Reconcile registered units with the map.
- In WaterTAP, call `cost_process()` before `add_LCOW()` and check that the
  denominator follows the actual product flow as recovery changes.
- For PrOMMiS, compare QGESS costs at the reference throughput before
  applying capacity exponents or escalating the cost year.

From the plugin root, trace the source from the function that builds the
costing blocks. Inspect the resulting model with a trusted `build_model()`
under the model's interpreter.

```sh
python3 scripts/idaes/verify_costing_order.py --static model.py --entry build_model --json
python3 scripts/idaes/verify_costing_order.py --file model.py --json
```

Use [numerical testing](../../references/workflow/numerical-testing.md) for
comparison tolerances. Report capital and operating costs on their stated
bases and retain any differences from the reference case.
