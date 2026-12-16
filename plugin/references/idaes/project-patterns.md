# Ecosystem project patterns: WaterTAP, PrOMMiS, and PARETO

Use these patterns with `pse:idaes-units-flowsheets` alongside
[unit and stream verification](./unit-models-and-arcs.md) and the target
repository's [upstream conventions](./upstream-conventions.md).

**WaterTAP treatment trains (RO, NF, ED, zero-order).** Scale membrane
concentration-polarization and pressure-drop states and keep concentrations
and absolute pressures strictly positive while respecting the sign convention
for pressure changes. Check recovery and salt rejection against their physical
bounds and trace each zero-order parameter to its source YAML or JSON entry
so a database change can be distinguished from a change in separation behavior.

**PrOMMiS critical-mineral flowsheets (leaching, solvent extraction, precipitation).**
Track each element across solids and aqueous streams in leach tanks and
precipitators and across aqueous and organic streams in multistage extraction
cascades. Scale trace rare-earth element (REE) concentrations to guard against
underflow and check solid–liquid mass closure by element because a total mass
balance can conceal losses of a trace product.

**PARETO network models are mixed-integer programs.** Report MILP or MINLP
termination, solver time, and achieved absolute and relative optimality gaps
(`mipgap`), marking unavailable gaps explicitly. A time limit or an incumbent
alone cannot prove optimality under the
[criteria for optimization claims](../workflow/flowsheets.md#optimization-claims).

**PARETO workbook input is validated input.** Read Excel data with `get_data`,
check required sheets, set membership, missing values, units, and bounds before
model construction, and use `get_display_units` to check the reporting units.
Test the import against a repository case study because a unit mismatch can
change network capacities without making the model infeasible.
