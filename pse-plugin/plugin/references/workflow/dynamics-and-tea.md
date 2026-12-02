# Process dynamics, control, and techno-economic analysis

## Dynamic and DAE flowsheets

**Identify the differential-algebraic index.** Dynamic process models couple
differential balance equations $\dot{x} = f(x, y, u)$ with algebraic property,
equilibrium, and holdup relations $0 = g(x, y, u)$. Confirm whether the system
is index-1 ($\partial g / \partial y$ nonsingular) or high-index (common when
total holdup, fixed pressure, or prescribed outlet compositions constrain
differential states). Reduce high-index systems by index reduction before
integrating rather than forcing an index-1 solver through a singular algebraic
Jacobian.

**Establish consistent algebraic initialization.** Before time stepping, solve
for initial states and algebraic variables satisfying $g(x_0, y_0, u_0) = 0$
(plus any hidden differentiated constraints for index $> 1$). Declare which
initial differential states and time-varying inputs are specified so dynamic
degrees of freedom are zero for simulation and match the declared decisions
for optimization ([degrees of freedom](flowsheets.md#degrees-of-freedom)).

**Use stiff solvers with scaled tolerances.** Chemical processes combine fast
flash, reaction, or pressure transients with slow thermal and inventory
dynamics. Integrate stiff DAEs with implicit methods such as backward
differentiation formulas (BDF) or implicit Runge–Kutta (Radau IIA), setting
relative and absolute tolerances to each variable's physical scale. Confirm
solution accuracy by tightening integrator tolerances and comparing independent
refinements ([select tests by scientific risk](numerical-testing.md#select-tests-by-scientific-risk)).

**Handle events and discontinuities explicitly.** Step disturbances, valve
switches, relief openings, and phase appearance or disappearance create
nonsmooth dynamics. Locate switching times with root-finding event detection
and re-initialize algebraic variables at each event instead of letting an
adaptive time stepper cross a discontinuity blindly.

## Process control and dynamic optimization

**Check controllability before claiming operability.** Assess steady-state gain
signs, loop interaction (such as relative gain array pairing), inverse response
from right-half-plane zeros, dead times, and actuator saturation limits. A
steady-state optimum that sits on an active actuator bound or exhibits severe
loop interaction may not be operable under realistic disturbances.

**Separate disturbance rejection from setpoint tracking.** State whether the
closed-loop study tests disturbance rejection, grade transitions, or setpoint
tracking. Declare disturbance amplitudes, frequencies, and measurement noise,
and report both controlled-variable deviations and manipulated-variable effort
and bound activity.

**Distinguish path and terminal constraints.** Enforce path constraints (such
as temperature ceilings, relief pressures, or product specifications) across
the full horizon, distinct from terminal constraints (such as end-of-batch
conversion or cyclic steady-state periodicity). Report the worst-case path
violation between discretization points, not only at collocation nodes.

**Verify discretization in dynamic optimization.** For direct transcription
(orthogonal collocation on finite elements; Biegler 2010 in
[sources](scientific-writing.md#sources)) or multiple shooting, refine the
finite-element mesh, collocation degree, and control parameterization until the
objective, optimal trajectory, and active path constraints stop changing at the
reporting scale. Apply [bounds on optimality claims](flowsheets.md#optimization-claims)
to every reported dynamic optimum.

## Techno-economic analysis and LCA hygiene

**Declare battery limits and cost year.** State inside battery limits (ISBL)
and outside battery limits (OSBL) scope, currency, cost year, and escalation
index (such as CEPCI with its exact reference value and year) before reporting
any capital or unit-cost figure. Never compare costs from different cost years
or battery limits without explicit escalation and scope reconciliation.

**Trace equipment sizing and capital factors.** Derive every equipment size
from converged mass and energy balances and cite the costing correlation,
material and pressure factors, and installation, bare-module, or Lang factors.
Classify cost maturity using **AACE RP 18R-97 (2020)** Estimate Classes 1–5
(aligned with AACE principles; never claim certified cost-engineering
endorsement) and report both project definition maturity and the asymmetric
accuracy band (accuracy range is not contingency):

| Class | Project definition | Typical low accuracy | Typical high accuracy |
|---|---|---|---|
| Class 5 | 0%–2% | −20% to −50% | +30% to +100% |
| Class 4 | 1%–15% | −15% to −30% | +20% to +50% |
| Class 3 | 10%–40% | −10% to −20% | +10% to +30% |
| Class 2 | 30%–75% | −5% to −15% | +5% to +20% |
| Class 1 | 65%–100% | −3% to −10% | +3% to +15% |

Build capital totals explicitly along the **DOE/NETL QGESS** five-tier capital
ladder (**BEC** bare erected cost → **EPCC** engineering, procurement, and
construction cost → **TPC** total plant cost, adding explicit process and
project contingencies → **TOC** total overnight cost, adding owner's costs →
**TASC** total as-spent cost, adding escalation and interest during
construction; NETL 2021 `NETL-PUB-22580` and NETL 2025 `DOE-NETL-2024/4856`,
Rubin et al. 2013, and Zimmermann et al. 2020 in
[sources](scientific-writing.md#sources)).

**State operating prices and financial assumptions.** Cite the source and year
for each feedstock, reagent, catalyst, waste-disposal, and utility price. For
discounted cash-flow metrics (NPV, IRR, or levelized cost LCOx), state the
discount rate or WACC, plant life, capacity factor, construction schedule,
working capital, tax rate, and depreciation schedule. Reconcile total costs
from itemized accounts by [independent recomputation](numerical-testing.md#independent-recomputation).

**Quantify sensitivity to dominant cost drivers.** Run one-at-a-time and
joint sensitivity sweeps over capital cost, capacity factor, feedstock and
utility prices, and key process yields so economic conclusions reflect actual
parameter uncertainty rather than a single point estimate.

**State life-cycle assessment boundaries and allocation.** Whenever a study
reports emissions or life-cycle impacts, declare the functional unit, system
boundary (cradle-to-gate, gate-to-gate, or cradle-to-grave), multifunctionality
method (system expansion versus mass, energy, or economic allocation), impact
method, and background inventory source and version (such as ecoinvent or GREET
with exact release year).
