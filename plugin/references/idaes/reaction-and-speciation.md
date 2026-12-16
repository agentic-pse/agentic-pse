# IDAES reactions, speciation, and gray-box chemistry

Use `pse:idaes-properties` to test reaction and equilibrium models against
the species and flow basis of the [property package](./property-packages.md).
Follow [flowsheets](../workflow/flowsheets.md) for coupling and solver diagnostics.

**Separate `ReactionParameterBlock` stoichiometry from rate and equilibrium laws.**
Before coupling reactions to a reactor, sum each reaction's stoichiometric
coefficients weighted by each element count and by species charge across all
phases, since a nonzero sum creates or destroys atoms or charge.
In `ReactionBlockDataBase`, scale equilibrium residuals involving `K_eq` and
kinetic terms for `rate_reaction` using the concentrations and rates expected
at operating reaction extents.

**Verify gray-box chemistry derivatives (`ReaktoroBlock`).** For WaterTAP
models using `reaktoro-pse`, set `user_scaling` explicitly in the Jacobian
options and select a Hessian approximation supported by the installed
`reaktoro_pse.core.util_classes.hessian_functions.HessTypes`, such as
`GaussNewton`, `BFGS`, or `CBFGS`.
Before optimization, run `scripts/idaes/verify_property_block.py` and compare
the gray-box Jacobian with finite differences at operating states using the
[external-function checks](../workflow/flowsheets.md#equation-oriented-solver-diagnostics-and-external-function-coupling),
since equilibrium values alone cannot verify sensitivities.

**Enforce closure on PrOMMiS particle-size distributions and mixed-acid speciation.**
Check that particle-size fractions sum to one on the stated basis and that
acid-component totals, rare-earth element inventories, and ionic charge
balance at operating pH and dilute rare-earth concentrations.
Test zero-concentration boundaries explicitly so an absent species cannot
trigger a logarithm of zero or division by zero.
