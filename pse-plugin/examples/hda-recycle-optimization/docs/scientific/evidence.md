# Retained evidence

All numerical tables live under `analyses/hda-recycle-optimization/results/`.

## Mechanism A: Local NLP optimum overturned by certified global bound

| Quantity | Cooling-water local optimum | Chilled-flash global optimum | Certified global upper bound |
| --- | ---: | ---: | ---: |
| Initial guess \((X, \phi_p, T_F\ [\text{K}])\) | (0.68, 0.08, 337.0) | sBB box center (also cold start 312.0 K) | Full 3D box |
| Ipopt termination | `optimal` | `optimal` | — |
| Constraint balance closure | 0.00 kmol/h at reporting scale | 0.00 kmol/h at reporting scale | — |
| Per-pass toluene conversion \(X\) | 0.6597 | 0.6768 | \([0.45, 0.85]\) |
| Vapor purge fraction \(\phi_p\) | 0.0575 | 0.0663 | \([0.05, 0.45]\) |
| Flash temperature \(T_F\) (K) | 336.79 | 309.00 (lower bound active) | \([309.0, 354.0]\) |
| Benzene product (kmol/h) | 95.93 | 97.04 | — |
| Benzene purge loss (kmol/h) | 1.66 | 0.59 | — |
| Refrigeration duty \(Q_{\text{ref}}\) (GJ/h) | 0.03 | 3.02 | — |
| Annualized profit (M$/yr) | **20.651** | **20.849** | **20.851** |
| Reduced Hessian eigenvalues (free vars) | \(-1218.3,\ -70.93,\ -0.0365\) | \(-895.8,\ -81.53\) (\(\partial J/\partial T_F = -0.00403\)) | — |
| Strict 2nd-order local maximum | Verified | Verified | — |

- **Opposing bound overturns local optimum:** The certified global upper bound
  (20.8507 M$/yr, 1,280 sBB splits) exceeds the cooling-water local optimum
  (20.6514 M$/yr) by **+0.1994 M$/yr**, ruling out global optimality of the
  cooling-water design.
- **Global optimality certification:** The chilled-flash incumbent (20.8488 M$/yr)
  improves annualized profit by **+0.1974 M$/yr** (+197,400 $/yr) with a
  certified remaining optimality gap of **0.0020 M$/yr** (**0.0095%**).
- **Independent recomputation (`scripts/recompute.py`):** From raw stream tables
  alone, overall mass, carbon, hydrogen, and unit species balances close to
  0.00 at the reporting scale, and recomputed profits agree with Pyomo to
  0.000 M$/yr (full solver diagnostics are retained in `optimization_summary.json`).

## Mechanism B: Ideal VLE versus PC-SAFT at 35 bar

| Metric at 35 bar | Cooling-water point (336.79 K) | Chilled-flash point (309.00 K) |
| --- | ---: | ---: |
| Ideal-VLE profit (M$/yr) | 20.651 | 20.849 |
| PC-SAFT closed-loop profit (M$/yr) | 20.161 | 20.689 |
| Profit shift (PC-SAFT minus Ideal, M$/yr) | **−0.491** | **−0.160** |
| Ideal flash vapor benzene (kmol/h) | 28.90 | 8.93 |
| PC-SAFT single-pass vapor benzene (kmol/h) | 41.14 (+42.4%) | 14.00 (+56.8%) |
| Ideal benzene purge loss (kmol/h) | 1.66 | 0.59 |
| PC-SAFT closed-loop benzene purge loss (kmol/h) | 2.33 (+40.0%) | 0.89 (+51.0%) |
| Dissolved \(\text{H}_2 + \text{CH}_4\) in flash liquid (ideal) | 0.00 mol% (0.00 kmol/h) | 0.00 mol% (0.00 kmol/h) |
| Dissolved \(\text{H}_2 + \text{CH}_4\) in flash liquid (PC-SAFT) | **5.26 mol%** (7.75 kmol/h: 0.37% \(\text{H}_2\), 4.88% \(\text{CH}_4\)) | **5.28 mol%** (7.95 kmol/h: 0.35% \(\text{H}_2\), 4.93% \(\text{CH}_4\)) |
| PC-SAFT recycle closure | 0.00 kmol/h at reporting scale | 0.00 kmol/h at reporting scale |

Under PC-SAFT, the chilled-flash advantage widens from **+0.197 M$/yr** (ideal
VLE) to **+0.528 M$/yr** (PC-SAFT) because non-ideal aromatics vapor carryover
penalizes the warmer flash more heavily. Both models agree on the regime choice,
but ideal Raoult's law misses ~5.3 mol% dissolved light gases in the flash
liquid that require a downstream low-pressure stabilizer before benzene–toluene
distillation.
