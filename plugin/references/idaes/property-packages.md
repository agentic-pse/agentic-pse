# IDAES property packages and state blocks

Use `pse:idaes-properties` to select a package and test its state blocks in
isolation. Follow [thermodynamics and properties](../workflow/thermodynamics-and-properties.md)
for equation-of-state selection, tangent-plane distance (TPD), trivial roots,
and Gibbs–Duhem consistency, and [numerical testing](../workflow/numerical-testing.md)
for reference cases and tolerances.

**Configure `GenericParameterBlock` explicitly.** Before building units, specify
`components`, `phases`, each phase's `equation_of_state`, `base_units`, the
phase-equilibrium formulation for each equilibrating pair, and a
`state_definition` that matches the stream specifications.
At a given pressure, `FTPx` uses total molar flow, temperature, and mole
fractions, `FcTP` uses component molar flows and temperature, and `FPhx`
uses total molar flow, molar enthalpy, and mole fractions, so convert mass
flows to the same molar basis before assigning values.

**Match the package family to the fluid physics.** Use the Helmholtz formulation
of IAPWS-95 (`iapws95`) for pure water and steam, a cubic equation of state
(Peng–Robinson or SRK) for hydrocarbon vapor–liquid equilibrium, and WaterTAP's
`MCASParameterBlock` or a modular electrolyte package for ionic solutions and
brines. For polar or associating fluids, use ePC-SAFT through external functions
when reference data show that simpler models miss the required accuracy.

**Implement the custom `PhysicalParameterBlock` and `StateBlockData` methods.**
Declare properties and consistent units in `define_metadata` on the parameter
block and implement `define_state_vars`, `get_material_flow_terms`, and
`get_enthalpy_flow_terms` on the state data. These methods supply the variables
that `Port` connections expose during `Arc` expansion and the flow terms that
zero- and one-dimensional control volumes use in their balances.

**Verify state blocks before connecting units.** Run
`scripts/idaes/verify_property_block.py` and `assert_units_consistent` at
operating temperatures, pressures, and compositions, including dilute PrOMMiS
streams with trace solutes, where nominal test mixtures can hide errors.
Check that each phase's mole fractions sum to one, apply the
[trivial-root and phase-stability tests](../workflow/thermodynamics-and-properties.md#phase-stability-and-flash-reliability)
to phase splits, check [Gibbs–Duhem consistency](../workflow/thermodynamics-and-properties.md#thermodynamic-consistency)
for mixtures, and compare [external-function Jacobians](../workflow/flowsheets.md#equation-oriented-solver-diagnostics-and-external-function-coupling)
with finite differences.
