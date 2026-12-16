# IDAES costing blocks and build order

Use this guide with `pse:idaes-costing`. Follow
[dynamics and techno-economic analysis](../workflow/dynamics-and-tea.md)
for battery limits, cost year, escalation, and sensitivity analysis.

**Follow strict costing build order.** Instantiate the package's
`FlowsheetCostingBlock`, configure `base_currency`, `base_period`, and global
factors such as `TIC`, attach a `UnitModelCostingBlock` to each costed unit,
then call `cost_process()` before adding WaterTAP metrics with `add_LCOW()`,
`add_annual_water_production()`, or `add_specific_energy_consumption()`.
Verify the sequence with `scripts/idaes/verify_costing_order.py` because the
process totals include only units registered when aggregation runs.

**WaterTAP `WaterTAPCostingBlockData` conventions.** Set `base_currency` and
`base_period` before attaching unit costing blocks so unit costs convert to
the intended basis, and specify `cost_factor="TIC"` when applying the total
installed cost factor. Pass the actual product-flow variable to `add_LCOW()`
and `add_annual_water_production()` because a literal or fixed surrogate
leaves the production denominator unchanged when recovery changes.

**PrOMMiS `QGESSCosting` (`QGESSCostingData`) conventions.** Use
`prommis.uky.costing.ree_plant_capcost.QGESSCosting` for DOE QGESS capital
and operating cost totals.
Reproduce a published or retained cost case at its specified throughput
to check currency-year conversions with the units registered by
`register_idaes_currency_units()` and verify that plant-scale factors match
the process basis.

**Keep CEPCI indices and capacity scaling exponents sourced and bounded.**
Flag Chemical Engineering Plant Cost Index (CEPCI) values outside 50–1500
and capacity exponents outside 0.2–1.0 for comparison with the primary
source under the [costing guidance](../workflow/dynamics-and-tea.md).
These ranges are screening heuristics because the applicable index and
exponent depend on the date and equipment correlation.
