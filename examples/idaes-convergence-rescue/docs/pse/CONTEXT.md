# Can a repeatable optimal exit conceal a bad recycle solution?

repository role: analysis

## Physical boundary

The steady-state feed supplies 50 mol/s of each component at 300 K and
200 kPa. The mixer takes the smooth minimum inlet pressure. A heater with
zero pressure change sets 368 K. The adiabatic flash discharges at
101325 Pa with a free pressure change. Its vapor leaves as product.
The splitter sends half the liquid to product and half back to the mixer.
Seven expanded arcs connect the units. The last arc carries the recycle.
No shaft work or reaction enters the balances.

## Controlled comparisons

- S0 retains the 50 mol/s tear fix after expansion. It also fixes feed
  pressure at 101325 Pa and flash pressure change at zero while releasing
  discharge pressure. Removing the tear fix alone restores zero degrees
  of freedom. The initial values in the S0 table are unsolved guesses.

- S1 restores the intended pressure specifications and releases the tear.
  At the S4 iterate, swapping the pressure specifications leaves the free
  mixer inlet guesses unchanged. On this branch the mixer tracks the
  lower recycle pressure, so the pressure loop has almost no independent
  anchor. The smallest scaled singular value falls from 0.0000104 to
  about 1.7 × 10⁻¹⁶. This is a local derivative test at a perturbed specification.
  The swapped point has a feed pressure mismatch.

- S2 replaces partial mixed scaling with one modern scaler. Reference
  magnitudes are 100 mol/s, 100 kPa and 100 K. Enthalpy and duty use
  10 kJ/mol and 1 MW.

  At fixed S4 values the partial factors raise the spectral condition
  number from 1.74 million to 619 trillion. The numerical comparison
  tests the entire factor set. `audit_scaling --static` flagged
  `SCALING_MIXED_MECHANISM` because `scale_seeded` in `seeded_defects.py`
  combines legacy `set_scaling_factor` with modern `CustomScalerBase`.
  Without initialization, restoration begins at iteration 3 and the
  final scaled benzene balance error at the heater inlet is 0.166.

- S3 initializes units sequentially, first specifying heater duty and
  then exchanging it for temperature. One Wegstein iteration leaves
  a tear mismatch. The coupled solve accepts a scaled vapor arc flow
  error of 0.0130. The loose relative and constraint tolerances are
  0.1 and 10000. The change from S2 tests initialization alone.

- S4 allows up to 30 Wegstein iterations at absolute tolerance 0.00001
  and sets both Ipopt tolerances to one part in 100 million. S3 versus S4 tests these
  stopping rules together. All coupled solves use user scaling and a
  100-iteration cap. The tear history records flow, benzene and toluene
  fractions, molar enthalpy (temperature for FTPx) and pressure.

## Decision rule

Require optimal termination with physical streams, a fresh-process repeat,
a solve with both tolerances divided by 100, and boundary closure. Compare
heater duty, vapor flow and liquid temperature with relative tolerance
0.0001 using the larger absolute value and a floor of one trillionth. For each species
and for energy, divide the absolute inlet plus supply minus outlet
imbalance by the larger absolute boundary flow, with a floor of one trillionth
times the largest of unity and the absolute flows and supply. Require
each ratio below 0.000001. Only the heater supplies energy. Use phase flow
terms at product and feed blocks, including the small phases.

Early nonoptimal attempts have no repeat evidence. S4 requires zero
restoration iterations and scaled Jacobian condition numbers in the
healthy range. Following the [IDAES scaling playbook](../../../../plugin/references/idaes/scaling-playbook.md),
`audit_scaling` screens values `< 1e8` as healthy (the S4 acceptance
criterion), `1e8–1e12` as marginal and `> 1e12` as ill-conditioned.
The audit reports the spectral norm condition number and IDAES uses
the Frobenius norm. Ipopt reports unscaled primal infeasibility in the
trace. The maximum scaled residual uses evaluable rows at the last point.

## Interpretation limits

FPhx passes enthalpy between units. Reconstructing saturated liquid at
the product lowers the reported temperature by 0.95 K. Halving the
product smoothing parameter from 0.01 to 0.005 K approximately halves
the shift, with unchanged duty and vapor flow at reporting precision.
The product temperature is unsuitable as an independent equilibrium
measurement. FTPx passes temperature and reconstructs phases. Its
0.0867 mol/s of vapor at the nominal liquid splitter inlet accompanies
a 0.0763% energy miss even with reproducible optimal solves. Neither
calculation validates the ideal mixture against experiment. Iteration
counts and near-singular condition estimates depend on the numerical
libraries and starting point.
