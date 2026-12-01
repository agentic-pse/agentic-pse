# Scientific context

repository role: analysis

agent role: process systems engineering thermodynamics

## Question and intended use

Which of 0.52 and 0.56 bar gives the highest benzene recovery in the vapor
of an isothermal equilibrium flash at 350 K, subject to at least 52 wt%
benzene in that vapor? The feed is 100 mol/h and equimolar in benzene and
toluene. This teaching example shows how a product specification can change
a decision even when both candidate flashes close their component balances.
The scope comes from the [Stage 3 brief](https://github.com/tannerpolley/agentic-pse/issues/70#issuecomment-7328792756).

## Equations and domain

Assume a single equilibrium stage, ideal liquid and vapor, and Raoult's law.
For component \(i\), \(K_i=P_i^{\rm sat}(T)/P\). The retained Antoine
parameters and conversions give 0.91567 bar (benzene) and 0.34786 bar
(toluene) at 350 K. Both pure-component correlations are used within the
measurement ranges documented in [input provenance](../../analyses/flash-pressure-selection/inputs/provenance.md).

For feed composition \(z_i\), the vapor fraction \(\beta=V/F\) solves

\[
r(\beta)=\sum_i\frac{z_i(K_i-1)}{1+\beta(K_i-1)}=0,
\qquad
x_i=\frac{z_i}{1+\beta(K_i-1)},\qquad y_i=K_i x_i.
\]

The residual decreases on \([0,1]\). Bisection requires \(r(0)>0>r(1)\)
and stops when the bracket is at most \(10^{-6}\) wide in vapor fraction.
For this 100 mol/h feed the bracket corresponds to at most 0.0001 mol/h
in total vapor flow. Retain \(F_i=Fz_i\), \(L_i=F(1-\beta)x_i\), and
\(V_i=F\beta y_i\) for each component at each pressure.

## Decision and verification

Compute benzene recovery as \(V_B/F_B\). Compare the vapor purity
\(V_BM_B/\sum_i V_iM_i\) with the specified benzene mass fraction, where
\(M_i\) is molar mass. The labeled preliminary screen deliberately compares
\(V_B/\sum_i V_i\) with the same numerical threshold. Each screen selects
the qualifying case with the higher recovery and retains both cases. The
reported closure residual is \(F_i-(L_i+V_i)\).

The end-to-end test uses the binary tie line
\(x_B=(P-P_T^{\rm sat})/(P_B^{\rm sat}-P_T^{\rm sat})\),
\(y_B=K_Bx_B\), and the lever rule
\(\beta=(z_B-x_B)/(y_B-x_B)\). It compares both cases against that solution
using half a reporting increment (0.05 mol/h for flows and closure,
0.05 percentage point for purity, margin, and recovery). It also checks
pass/fail and selection on each basis. Closure alone cannot detect a
mole-for-mass substitution.

## Owners and scientific map

- This context owns the question, formulation, check tolerances, and claim limits.
- [Case JSON](../../analyses/flash-pressure-selection/inputs/case.json) owns the input snapshot.
- [Runner](../../analyses/flash-pressure-selection/scripts/run.py) owns the replay and tables.
- [Renderer](../../analyses/flash-pressure-selection/scripts/present.py) owns the figure built from the decision CSV.

## Claim boundaries and review

Complete enumeration supports the choice between the two modeled pressures
under the stated equilibrium assumptions. The result is limited to this
teaching comparison. A continuous-pressure optimum and applicability to a
real separator are outside the evidence.

The implementer replayed the calculation and checked it against the binary
solution. Delivered independent recomputation, ranking and figure review,
and investigator approval of the exact reviewed revision for teaching use
are pending. The accompanying article is a draft handoff.
