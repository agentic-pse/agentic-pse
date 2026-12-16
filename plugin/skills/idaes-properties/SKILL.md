---
name: idaes-properties
description: "Author and verify IDAES property and reaction packages: GenericParameterBlock, Helmholtz IAPWS95, cubic, electrolyte, MCAS, Reaktoro, ePC-SAFT state blocks, ReactionParameterBlock, custom PhysicalParameterBlock. Use when checking state variables, trivial roots, or Gibbs-Duhem consistency."
metadata:
  pse-kind: "tool"
  pse-family: "ecosystem"
  pse-tags: "idaes, properties, reactions"
  pse-routing:
    direct: [property-packages, reaction-and-speciation]
    conditional: [thermodynamics-and-properties, numerical-testing]
---

# Author and verify IDAES property and reaction packages

Read first: [property packages](../../references/idaes/property-packages.md)
and [reaction and speciation](../../references/idaes/reaction-and-speciation.md).

Define the components, phases, state variables, units and operating range
before selecting a package. Use [thermodynamics and properties](../../references/workflow/thermodynamics-and-properties.md)
for phase stability, root selection and Gibbs–Duhem consistency.

- Build a single state block before connecting a unit. Compare its properties
  with a reference state and exercise the limits of the intended range.
- Check reaction stoichiometry separately from rate or equilibrium laws.
  For speciation, verify elemental and charge closure and compare external
  derivatives with independent perturbations.

From the plugin root, inspect the source and then test a state block returned
within a trusted `build_model()` using the model's interpreter.

```sh
python3 scripts/idaes/verify_property_block.py --static package.py --json
python3 scripts/idaes/verify_property_block.py --file model.py --state-block 'fs.state[0]' --json
```

Record the states, reference values and discrepancies. Use
[numerical testing](../../references/workflow/numerical-testing.md) to choose
tolerances and distinguish checks that ran from those still outstanding.
Route integration with units to `pse:idaes-units-flowsheets`.
