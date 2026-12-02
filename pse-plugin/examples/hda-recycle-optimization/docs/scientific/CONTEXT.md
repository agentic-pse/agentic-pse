# Scientific context

repository role: analysis

agent role: process systems engineering optimization and thermodynamics

## Question and intended use

What values of per-pass toluene conversion \(X \in [0.45, 0.85]\), vapor purge
fraction \(\phi_p \in [0.05, 0.45]\), and high-pressure flash temperature
\(T_F \in [309.0, 354.0]\ \text{K}\) maximize annualized net operating profit
for a 35 bar toluene hydrodealkylation (HDA) reactor–flash–distillation–recycle–purge
flowsheet fed with 100 kmol/h pure toluene?

This worked example demonstrates two process systems engineering safeguards:

1. **Global optimality certification (`flowsheets.md#optimization-claims`):** A
   local nonlinear programming (NLP) solver (Ipopt) started from a cooling-water
   flash guess converges to a strictly feasible, second-order KKT-optimal local
   maximum. A mathematically valid opposing upper bound over the entire declared
   three-dimensional box overturns that local design and certifies a strictly
   superior global optimum in the chilled-flash regime.
2. **Property-model applicability (`flowsheets.md#structure`):** Re-evaluating
   the 35 bar flash with PC-SAFT (`epcsaft`) against ideal Raoult's law
   quantifies high-pressure aromatics vapor enhancement and light-gas liquid
   solubility, establishing where the ideal-VLE approximation breaks down.

## Decision variables and operating domain

All constants, bounds, initial guesses, and prices are owned by
[case.json](../../analyses/hda-recycle-optimization/inputs/case.json).

- Per-pass toluene conversion: \(X \in [0.45, 0.85]\) (within the valid range of
  Douglas's 1988 HDA selectivity correlation).
- Gas purge fraction: \(\phi_p \in [0.05, 0.45]\).
- High-pressure flash temperature: \(T_F \in [309.0, 354.0]\ \text{K}\) at
  \(P_F = 35.0\ \text{bar}\) (strictly inside the intersection of the Willingham
  et al. 1945 Antoine measurement intervals for benzene, 287.65–354.05 K, and
  toluene, 308.55–384.65 K, and inside the 300–1000 K NASA-9 ideal-gas interval).

## Verification tolerances and materiality

Reporting increments are 0.001 M$/yr for annualized profit, 0.01 kmol/h for
molar flows, 0.01 K for temperatures, and 0.01 percentage point for mole
percentages. Independent recomputation verifies stream and unit balances to
\(10^{-4}\ \text{kmol/h}\) (\(10^{-2}\ \text{kg/h}\) overall mass), profit
agreement within half a reporting increment (0.0005 M$/yr), second-order KKT
negative curvature at both optima, and a certified global optimality gap of at
most 0.002 M$/yr (less than 0.01% of profit, over two orders of magnitude
smaller than the 0.197 M$/yr profit gain between the local and global optima).

## Owners and scientific map

- This scientific context owns the question, tolerances, and claim limits.
- [formulation.md](formulation.md) owns the governing equations.
- [methods.md](methods.md) owns the numerical solvers and interval bound proof.
- [evidence.md](evidence.md) owns the retained numerical findings.
- [case.json](../../analyses/hda-recycle-optimization/inputs/case.json),
  [nasa9_hda_species.json](../../analyses/hda-recycle-optimization/inputs/nasa9_hda_species.json),
  and [hda_pc_saft_parameters.json](../../analyses/hda-recycle-optimization/inputs/hda_pc_saft_parameters.json)
  own all numerical inputs.
- `scripts/hda_model.py` and `scripts/run.py` own the Pyomo model, solver
  execution, and retained tables; `scripts/recompute.py` owns independent
  standard-library verification; `scripts/present.py` owns figure rendering.

## Claim boundaries

1. **Global optimality claim:** Certified only for the declared ideal-VLE
   flowsheet formulation, teaching economic rates, and three-dimensional box
   \([0.45, 0.85] \times [0.05, 0.45] \times [309.0, 354.0]\ \text{K}\).
2. **Property-model claim:** The PC-SAFT comparison demonstrates that ideal
   Raoult's law underpredicts 35 bar vapor benzene losses by 40–51% and omits
   5.3 mol% dissolved \(\text{H}_2 + \text{CH}_4\) in the flash liquid. Several
   PC-SAFT records (notably \(\text{H}_2/\text{CH}_4\) fitted at 103–174 K and
   \(\text{H}_2/\text{C}_6\text{H}_6\) at 309 K) are extrapolated outside their
   fit domains, so PC-SAFT outputs bound model sensitivity rather than claiming
   validated plant predictions.
3. **Investigator promotion boundary:** Any extension to real plant design,
   downstream stabilizer sizing, or full PC-SAFT flowsheet optimization requires
   investigator authorization and high-pressure binary VLE validation.
