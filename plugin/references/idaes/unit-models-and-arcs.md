# IDAES unit models, arcs, and flowsheet verification

Use this guide with `pse:idaes-units-flowsheets`. Follow
[flowsheets](../workflow/flowsheets.md) for specifications and solver diagnosis
and [numerical testing](../workflow/numerical-testing.md) for reference cases
and tolerances.

**Build units on `UnitModelBlockData` and standard control volumes.**
Decorate the subclass with `@declare_process_block_class` and select
`ControlVolume0DBlock` for a lumped volume or `ControlVolume1DBlock` for a
distributed one. Use the standard material, energy, and momentum balance
options so ports, initialization hooks, and `report()` share the same state
definitions.

**Connect streams with `Port`, `Arc`, and `network.expand_arcs`.**
Declare inlet and outlet `Port` objects, connect each outlet to its inlet
with a Pyomo `Arc`, and run
`TransformationFactory("network.expand_arcs").apply_to(m)` before counting
degrees of freedom or solving. Leave destination variables free because
fixing them can duplicate or contradict the expanded equalities, and follow
[recycle initialization](./initialization-homotopy.md) for tear streams.

**Check units and balances on every unit and flowsheet.** Run
`pyomo.util.check_units.assert_units_consistent` in tests and include stream
states and performance measures in each unit's `report()`. Use
`scripts/idaes/flowsheet_report.py` to emit machine-readable stream tables and
mass and energy balance residuals at both levels because dimensional checks
alone cannot detect a missing stream.

**Test WaterTAP and IDAES units through `UnitTestHarness`.** In projects
using WaterTAP, subclass `watertap.unit_models.tests.unit_test_harness.UnitTestHarness`
and implement `configure()` to return the model with `fs.unit` or identify the
unit through `unit_model_block`. Populate `unit_solutions` with expected values
and each `conservation_equality` entry with `{"in": ..., "out": ...}` so the
same case checks dimensions, zero degrees of freedom, initialization,
scaling, conservation, solution values, and reporting.
