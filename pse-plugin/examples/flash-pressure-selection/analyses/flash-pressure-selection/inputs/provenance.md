# Retained input provenance

## Vapor-pressure correlation

Willingham, Taylor, Pignocco, and Rossini (1945), Journal of Research of the
National Bureau of Standards 35, 219–244. Equation (2) and Table 3 give the
Antoine equation and its coefficients. The two rows below are the first two
under **Aromatics**, printed p. 240 (PDF p. 22).
[Primary paper](https://doi.org/10.6028/jres.035.009)

PDF SHA-256: `d9687895ce24d7bd4439896a950259c771d432582e54dd2486a37a9152e848ef`.
The paper was downloaded and the table page visually checked. The example
retains only the numerical facts and identifiers below.

| Compound | Formula | A | B | C | Normal boiling point (°C) | dt/dP at 760 mmHg (°C/mmHg) | Measurement pressure (mmHg) | Measurement temperature (°C) | Precision ρ as printed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: |
| Benzene | C₆H₆ | 6.89324 | 1203.835 | 219.924 | 80.103 | 0.04273 | 57 to 780 | 14.5 to 80.9 | 0.24 |
| Toluene | C₇H₈ | 6.95337 | 1343.943 | 219.377 | 110.623 | 0.04630 | 48 to 780 | 35.4 to 111.5 | 0.40 |

The source defines `log10(Psat/mmHg) = A - B / (C + t/°C)`. Use
`t/°C = T/K - 273.15` and `Psat/bar = (Psat/mmHg) × 0.001333224`.
The factor divides 133.3224 Pa per conventional mmHg by 100,000 Pa per bar.
Treat the historical centigrade scale as numerically Celsius. At 350 K
(76.85 °C), the correlations give approximately 686.8 mmHg for benzene and
260.9 mmHg for toluene, within the source measurement ranges.
[NIST SP 811, §4.2.1.1](https://www.nist.gov/pml/special-publication-811/nist-guide-si-chapter-4-two-classes-si-units-and-si-prefixes),
[NIST SP 811, Appendix B.8](https://www.nist.gov/pml/special-publication-811/nist-guide-si-appendix-b-conversion-factors/nist-guide-si-appendix-b8)

## Molar masses

NIST Chemistry WebBook (SRD 69) gives molecular weights of 78.1118 for benzene
(CAS 71-43-2) and 92.1384 for toluene (CAS 108-88-3) in their species headers.
Use these values in g/mol. The linked Antoine entries also list the Willingham
fits in bar/K conventions. The runner uses the original Table 3 rows in
mmHg/°C.
[NIST WebBook benzene Antoine entry](https://webbook.nist.gov/cgi/cbook.cgi?ID=C71432&Type=ANTOINE),
[NIST WebBook toluene Antoine entry](https://webbook.nist.gov/cgi/cbook.cgi?ID=C108883&Type=ANTOINE)

## Flash method and teaching inputs

Rachford and Rice (1952), *Procedure for Use of Electronic Digital Computers
in Calculating Flash Vaporization Hydrocarbon Equilibrium*, Journal of Petroleum
Technology 4(10), is the reference for the scalar flash equation.
[Method paper](https://doi.org/10.2118/952327-G)

The feed (50 mol/h each of benzene and toluene), 350 K temperature, two
pressures (0.52 and 0.56 bar), and 52 wt% minimum benzene content of the
vapor are teaching inputs declared in the approved
[Stage 3 brief](https://github.com/tannerpolley/agentic-pse/issues/70#issuecomment-7328792756).
