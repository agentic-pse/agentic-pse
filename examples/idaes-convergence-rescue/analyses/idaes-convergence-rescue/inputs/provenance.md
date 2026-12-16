# Inputs and provenance

The operating point and five deliberate faults are teaching choices. There
are no plant observations or fitted parameters. The runner reads the
[case](case.json) in SI units and imports the public
[IDAES 2.13.0 benzene–toluene configuration](https://github.com/IDAES/idaes-pse/blob/2.13.0/idaes/models/properties/modular_properties/examples/BT_ideal.py).
It uses ideal liquid and vapor phases, smooth vapor–liquid equilibrium,
Perry correlations for liquid properties and RPP4 for vapor enthalpy and
saturation pressure. The configuration credits *The Properties of Gases
and Liquids* (4th edition), *Perry’s Chemical Engineers’ Handbook* (7th
edition) and Engineering ToolBox (accessed 1 December 2019).

The main run changes only the state definition to FPhx before constructing
the parameter block. The FTPx control keeps the original definition.
The [run record](../results/run_record.json) identifies the package versions,
solver, options, timing and tear iterates. Ipopt used MA27 from HSL,
a collection of Fortran codes for large-scale scientific computation.
See [HSL](https://www.hsl.rl.ac.uk/).
