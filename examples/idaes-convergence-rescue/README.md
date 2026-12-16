# When an optimal recycle solve misses the energy balance

Ipopt reported an optimal solution twice for a benzene–toluene recycle
flowsheet, yet the energy balance missed by **1.65%**. Tightening the
solver tolerances by a factor of 100 changed the predicted vapor flow by
**3.19%**. After the recycle initialization and coupled solve both met
stricter stopping criteria, the flash produced **39.612 mol/s of vapor**
at a heater duty of **1.679 MW**. Both component balances and the energy
balance closed within 1 part per million.

![Jacobian conditioning, Ipopt primal infeasibility with restoration, boundary balance closure and the four-check convergence matrix across five attempts](analyses/idaes-convergence-rescue/figures/convergence-rescue.png)

## Reproduce

From this example directory, check the retained results with Python 3.11
or newer. The calculation uses only the standard library.

```bash
python3 -S analyses/idaes-convergence-rescue/scripts/recompute.py
python3 -m unittest discover -s tests -v
```

The first command sums component and enthalpy flows at the feed and two
products. It checks the four convergence decisions against the
[stage results](analyses/idaes-convergence-rescue/results/stage_summary.csv)
and exits with an error on disagreement. The tests introduce relative
biases of 0.001% in vapor benzene flow and heater duty, replace the loose
solution with its tighter comparison values, and falsify the initial
degree count. The live tests skip when IDAES or Ipopt is absent.

For a fresh study, use this repository with IDAES 2.13, Pyomo, NumPy,
SciPy, matplotlib, the PyNumero ASL extension and Ipopt. The
[recorded environment](analyses/idaes-convergence-rescue/results/run_record.json)
used Ipopt 3.13.2 with MA27. Run the following commands in that environment.

```bash
export OMP_NUM_THREADS=1
study=analyses/idaes-convergence-rescue
out=$(mktemp -d)
python "$study/scripts/run.py" "$out" --ftpx-control
python "$study/scripts/recompute.py" "$out"
python "$study/scripts/present.py" "$out"
python -m unittest discover -s tests -v
```

Omit the control flag to run only the five main attempts. Omit `"$out"`
from all three scripts to refresh both the retained results and the
retained figure in place. The live tests also replay the diagnostic,
static scaling and flowsheet reporting commands.

## Follow the diagnosis

1. **Build the loop with `pse:build` and `pse:idaes`.** Feed 100 mol/s of
   an equimolar mixture at 300 K and 200 kPa. Heat the mixed stream to
   368 K, flash adiabatically at 101.325 kPa and recycle half the liquid.
   The [inputs](analyses/idaes-convergence-rescue/inputs/provenance.md)
   use the ideal mixture example distributed with IDAES.

2. **Check specifications with `pse:idaes-diagnose`.** S0 has one excess
   specification. Releasing a fixed recycle guess restores a square
   system. Fixing the flash pressure and freeing its pressure change
   removes a nearly singular pressure loop. S1 still spends 96 of 100
   iterations in restoration.

3. **Scale and initialize with `pse:idaes-scale-init`.** At the fixed
   [S4 operating point](analyses/idaes-convergence-rescue/results/ablations.csv),
   scaling all units and connecting equations reduces
   the Jacobian condition number from 6.19 × 10¹⁴ to 1.74 × 10⁶.
   Panel A uses each attempt’s final iterate, yielding a 7.6 × 10¹⁰-fold
   drop from S1 to S4.
   S2 still enters restoration at iteration 3 from the default guesses.
   Sequential initialization with Wegstein acceleration gives S3 an
   optimal exit in four iterations.

4. **Challenge the exit with `pse:diagnose`.** A fresh process reproduces
   S3, including the energy error. S4 converges the tear before solving
   and tightens both Ipopt tolerances. It passes all four checks
   with zero restoration iterations. The [controlled comparisons](analyses/idaes-convergence-rescue/results/ablations.csv)
   separate changes in the equations and scaling from changes in the
   initial guesses and stopping criteria.

## What the checks leave open

The enthalpy-based state definition (FPhx) conserves energy across the
connections. Reading saturated liquid back at the product gives 367.05 K,
about **0.95 K below** the flash temperature. Halving the smoothing width
halves this discrepancy. The temperature-based control (FTPx) reconstructs
0.0867 mol/s of vapor at the liquid splitter inlet and misses energy
closure by 0.0763% despite passing the other three checks.

The scaling audit still flags 20 trace phase flows or fractions and a
nearly zero flash pressure change. The diagnostics toolbox reports six
numerical cautions. These findings remain in the
[tool results](analyses/idaes-convergence-rescue/results/tool_findings.csv).
The [study record](docs/pse/CONTEXT.md) explains the thresholds, remaining
temperature bias and limits of the ideal mixture model.
