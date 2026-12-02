# Retained input provenance

## Process flowsheet and HDA chemistry

The hydrodealkylation of toluene (HDA) reactor–flash–distillation–recycle–purge
structure follows Douglas (1988), *Conceptual Design of Chemical Processes*
(McGraw-Hill, Chapters 6–8), and the conceptual HDA teaching flowsheet of the
Institute for the Design of Advanced Energy Systems (IDAES) Process Systems
Engineering Framework.

- **Douglas (1988) selectivity correlation:** Per-pass benzene selectivity as a
  function of toluene conversion \(X\),
  \(S(X) = 1 - 0.0036 / (1 - X)^{1.544}\), and the minimum 5:1 reactor-inlet
  hydrogen-to-toluene molar ratio with 95 mol% \(\text{H}_2\) / 5 mol%
  \(\text{CH}_4\) makeup gas (Douglas 1988, §6.2).
- **IDAES PSE Framework attribution and license:** Verified from the installed
  `idaes-pse` 2.12.0 distribution metadata (`LICENSE.md`), which is licensed
  under the modified 3-clause BSD license (Copyright (c) 2018–2026, The Regents
  of the University of California through Lawrence Berkeley National Laboratory,
  National Technology & Engineering Solutions of Sandia, LLC, Carnegie Mellon
  University, West Virginia University Research Corporation, et al.). All Pyomo
  equations in `scripts/hda_model.py` are original implementations written for
  this example; no IDAES source code is copied.

## Ideal-gas thermochemistry (`nasa9_hda_species.json`)

Verbatim copy of the public `nasa-glenn-2002-hda-species` packet (version 1)
from `https://github.com/tannerpolley/epcsaft`
(`data/packets/nasa-glenn-2002-hda-species/1/parameters/nasa9-records.json`).

- **File SHA-256:** `d1341f0776cd4c5512bb09d4e51bbbee53b15c513caa996e743aac113faac39b`
- **Primary publication:** McBride, B. J.; Zehe, M. J.; Gordon, S. *NASA Glenn
  Coefficients for Calculating Thermodynamic Properties of Individual Species*,
  NASA/TP-2002-211556, NASA Glenn Research Center, September 2002.
  [NASA NTRS PDF](https://ntrs.nasa.gov/api/citations/20020085330/downloads/20020085330.pdf)
- **Machine-readable distribution and license:** NASA Glenn CEA thermodynamic
  database (`data/thermo.inp`, `github.com/nasa/cea`, commit
  `985fd33368b2334c4162a586c499e0ab41d12bd3`), Copyright (c) 2025, United States
  Government as represented by the Administrator of the National Aeronautics and
  Space Administration, licensed under the Apache License, Version 2.0.
- **Units and domain:** Source gas constant \(R = 8.314510\ \text{J/(mol}\cdot\text{K)}\)
  at standard pressure 1 bar. This study evaluates all four species
  (\(\text{H}_2\), \(\text{CH}_4\), \(\text{C}_6\text{H}_6\),
  \(\text{C}_7\text{H}_8\)) strictly within the 300–1000 K intersection of the
  TP-2002 Appendix D (200–1000 K) and 2021 CEA (300–1000 K for aromatics) first
  temperature intervals.

## PC-SAFT equation-of-state parameters (`hda_pc_saft_parameters.json`)

Verbatim copy of the public `hda-pc-saft` packet (version 1) from
`https://github.com/tannerpolley/epcsaft`
(`data/packets/hda-pc-saft/1/parameters/parameters.json`).

- **File SHA-256:** `c41ac486efe3f19ce455029796c6abbf937d4d27c3c51018f83f966d4d8d6822`
- **Software dependency note:** PC-SAFT equilibrium evaluations are run with
  `epcsaft` 1.3.0 (GPL-3.0-or-later with Ipopt Section 7 exception,
  `https://github.com/tannerpolley/epcsaft`). Only the factual parameter table
  and retained numerical outputs are stored in this repository.
- **Pure-component and binary interaction parameter sources:**

| Record | Parameter(s) | Source | Fit temperature domain | Status at 309–354 K |
| --- | --- | --- | --- | --- |
| \(\text{H}_2\) pure | \(m = 1.00,\ \sigma = 2.9860\ \text{\AA},\ \varepsilon/k = 19.2775\ \text{K}\) | Ghosh, Chapman, and French (2003), *Fluid Phase Equilib.* 209, 229–243, Table 1 (`10.1016/S0378-3812(03)00147-X`) | 462–583 K | Extrapolated below fit range |
| \(\text{CH}_4\) pure | \(m = 1.00,\ \sigma = 3.7039\ \text{\AA},\ \varepsilon/k = 150.03\ \text{K}\) | Gross and Sadowski (2001), *Ind. Eng. Chem. Res.* 40, 1244–1260, Table 2 (`10.1021/ie0003887`) | 97–300 K | Extrapolated above fit range (supercritical) |
| \(\text{C}_6\text{H}_6\) pure | \(m = 2.4653,\ \sigma = 3.6478\ \text{\AA},\ \varepsilon/k = 287.35\ \text{K}\) | Gross and Sadowski (2001), Table 2 (`10.1021/ie0003887`) | 278–562 K | Inside fit range |
| \(\text{C}_7\text{H}_8\) pure | \(m = 2.8149,\ \sigma = 3.7169\ \text{\AA},\ \varepsilon/k = 285.69\ \text{K}\) | Gross and Sadowski (2001), Table 2 (`10.1021/ie0003887`) | 178–594 K | Inside fit range |
| \(\text{H}_2 / \text{C}_7\text{H}_8\) | \(k_{ij} = -0.047\) | Saajanlehto, Uusi-Kyyny, and Alopaeus (2014), *Fluid Phase Equilib.* 382, 150–157, Table 6 (`10.1016/j.fluid.2014.08.035`) | 502–575 K | Extrapolated below fit range |
| \(\text{C}_6\text{H}_6 / \text{C}_7\text{H}_8\) | \(k_{ij} = -0.003\) | Yu et al. (2026), *AIChE J.* 72(2), e70114, Table 2 (`10.1002/aic.70114`) | 213–576 K | Inside fit range |
| \(\text{CH}_4 / \text{C}_6\text{H}_6\) | \(k_{ij} = 0.037\) | Gross and Sadowski (2001), Table 4 (`10.1021/ie0003887`) | 421–501 K | Extrapolated below fit range |
| \(\text{CH}_4 / \text{C}_7\text{H}_8\) | \(k_{ij} = 0.052\) | Gross and Sadowski (2001), Table 4 (`10.1021/ie0003887`) | 422–543 K | Extrapolated below fit range |
| \(\text{H}_2 / \text{C}_6\text{H}_6\) | \(k_{ij} = -0.0525723788\) | `tannerpolley/epcsaft` packet `hda-pc-saft/1` (fitted to Park, Robinson, and Gasem 1996) | 323–423 K | Inside at 337 K; 14 K below lower bound at 309 K |
| \(\text{H}_2 / \text{CH}_4\) | \(k_{ij} = -0.176087738\) | `tannerpolley/epcsaft` packet `hda-pc-saft/1` (fitted to cryogenic VLE data) | 103–174 K | Extrapolated above cryogenic fit range |

## Vapor-pressure correlation for ideal-VLE optimization (`case.json`)

Willingham, Taylor, Pignocco, and Rossini (1945), *Journal of Research of the
National Bureau of Standards* 35, 219–244, Equation (2) and Table 3, p. 240
(`https://doi.org/10.6028/jres.035.009`).

- Benzene: \(A = 6.89324,\ B = 1203.835,\ C = 219.924\) (valid 14.5–80.9 °C = 287.65–354.05 K).
- Toluene: \(A = 6.95337,\ B = 1343.943,\ C = 219.377\) (valid 35.4–111.5 °C = 308.55–384.65 K).
- The declared flash temperature box \([309.0,\ 354.0]\ \text{K}\) lies strictly
  inside the intersection of both source measurement ranges.

## Teaching economic and sizing parameters (`case.json`)

Representative petrochemical prices, utility rates, and 0.6-exponent
economy-of-scale annualized equipment costs (following Douglas 1988 and Turton
et al. 2018, *Analysis, Synthesis, and Design of Chemical Processes*, 5th ed.)
are declared in `inputs/case.json` as fixed teaching inputs for this worked
example. Lower heating values are standard NIST ideal-gas combustion enthalpies
(kJ/mol).
