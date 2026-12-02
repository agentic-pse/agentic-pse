# Optimizing a toluene hydrodealkylation recycle flowsheet

Optimize a toluene hydrodealkylation (HDA) reactor–flash–distillation–recycle–purge
flowsheet at 35 bar over per-pass toluene conversion \(X \in [0.45, 0.85]\),
vapor purge fraction \(\phi_p \in [0.05, 0.45]\), and high-pressure flash
temperature \(T_F \in [309, 354]\ \text{K}\). From a cooling-water initial
guess (\(337\ \text{K}\)), Pyomo with Ipopt converges to a strictly feasible,
second-order KKT-optimal local maximum at \(T_F = 336.79\ \text{K}\) with
annualized profit 20.651 M$/yr. An outward-rounded Mean-Value Interval AD
spatial branch-and-bound bound over the full three-dimensional operating box
certifies an upper bound of 20.851 M$/yr, overturning the local optimum and
locating a global optimum in the chilled-flash regime at \(T_F = 309.00\ \text{K}\)
with profit 20.849 M$/yr (+0.197 M$/yr, certified gap 0.002 M$/yr or 0.010%).

Re-evaluating the 35 bar flash with PC-SAFT (`epcsaft`) instead of ideal
Raoult's law increases vapor benzene purge loss by 40% at 336.79 K and 51% at
309.00 K, introduces 5.3 mol% dissolved \(\text{H}_2 + \text{CH}_4\) in the
flash liquid, and lowers closed-loop profit by 0.491 M$/yr at the cooling-water
point and 0.160 M$/yr at the chilled point.

![HDA annualized profit profile, certified global upper bound, and high-pressure ideal versus PC-SAFT benzene purge loss](analyses/hda-recycle-optimization/figures/hda-optimization-and-vle.png)

## Reproduce

### Offline independent recomputation (Python standard library only)

From **this example directory**, run with Python 3.11 or newer:

```bash
python3 analyses/hda-recycle-optimization/scripts/recompute.py
```

This script reads only the retained inputs and retained stream and comparison
tables. Without importing Pyomo, Ipopt, NumPy, or `epcsaft`, it closes overall
mass, carbon, hydrogen, unit-by-unit species, recycle, VLE, energy, and profit
balances, verifies second-order KKT curvature at both optima, and independently
re-runs the outward-rounded interval branch-and-bound upper bound proof.

### Full live replay (Pyomo + Ipopt + `epcsaft`)

In an environment providing `pyomo`, `ipopt`, `epcsaft`, and `matplotlib`:

```bash
python3 analyses/hda-recycle-optimization/scripts/run.py /tmp/hda-replay
python3 analyses/hda-recycle-optimization/scripts/recompute.py /tmp/hda-replay
python3 analyses/hda-recycle-optimization/scripts/present.py /tmp/hda-replay
```

Omit `/tmp/hda-replay` to regenerate the retained tables and figures in place.

## Walk through the study

1. **`pse:design`** defines the three-variable optimization box, the HDA unit
   equations, and the two verification mechanisms in the
   [scientific context](docs/scientific/CONTEXT.md) and
   [formulation](docs/scientific/formulation.md).
2. **`pse:build`** implements the simultaneous Pyomo NLP, the algebraic
   steady-state solver, the outward-rounded Mean-Value Interval AD bounder, and
   the `epcsaft` PC-SAFT recycle comparator (`scripts/hda_model.py`,
   `scripts/run.py`, `scripts/recompute.py`).
   [Input provenance](analyses/hda-recycle-optimization/inputs/provenance.md)
3. **`pse:analyze`** retains both stream tables, the certified bound record,
   the temperature profile sweep, and the ideal-versus-PC-SAFT table under
   `analyses/hda-recycle-optimization/results/`, plus the claim-led figure from
   `scripts/present.py`.
   [Methods](docs/scientific/methods.md), [Evidence](docs/scientific/evidence.md)
4. **`pse:review`** checks mass, atom, energy, economic, KKT, and global-bound
   closure via `scripts/recompute.py` and bounds the property-model claim.
5. **`pse:write`** presents the bound-certified conclusion and explicit
   investigator-promotion boundary in the
   [short manuscript](docs/scientific/latex/manuscript.tex).

## Verification tests

From `pse-plugin/`, run:

```bash
python3 -m unittest discover -s tests -p test_hda_recycle_optimization.py -v
```

The offline tests run under the standard-library validation environment. The
live Pyomo + Ipopt + `epcsaft` replay test runs automatically when those
packages and `ipopt` are present.

## Build the manuscript

From this example directory, with `latexmk`, `lualatex`, and BibTeX available:

```bash
bash docs/scientific/latex/scripts/build_manuscript.sh /tmp/hda-manuscript
```
