# Scientific records

- [Scientific context](CONTEXT.md): question, scope, owners, verification
  tolerances, and claim boundaries.
- [Formulation](formulation.md): HDA reaction stoichiometry, unit-operation
  balances, VLE models, energy balances, and economic objective.
- [Methods](methods.md): Pyomo/Ipopt NLP solve, second-order KKT curvature
  check, outward-rounded Mean-Value Interval AD spatial branch-and-bound, and
  Wegstein-accelerated PC-SAFT recycle closure.
- [Evidence](evidence.md): numerical results, balance closures, bound
  certification summary, and ideal-versus-PC-SAFT comparison.
- [Input provenance](../../analyses/hda-recycle-optimization/inputs/provenance.md):
  citations, DOIs, public repository URLs, SHA-256 digests, fit domains, and
  IDAES BSD-3-Clause / NASA CEA Apache 2.0 attribution.
- [Short manuscript](latex/manuscript.tex) and
  [bibliography](latex/references.bib): teaching-article handoff built with
  `latexmk -lualatex`.

**Review and promotion boundary:** Independent stdlib recomputation
(`scripts/recompute.py`) and live Pyomo + Ipopt + `epcsaft` replay tests pass on
the retained tables and bound proof. Investigator approval is required before
promoting this teaching example beyond its stated ideal-VLE optimization box or
using the extrapolated PC-SAFT pairs for plant design.
