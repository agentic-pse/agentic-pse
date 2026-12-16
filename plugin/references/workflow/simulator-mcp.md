# Simulator MCP sessions

Use this guidance when an agent builds, edits, or solves a process model
through an external simulator's MCP tools. Examples include DWSIM,
OpenModelica, Aspen Plus, HYSYS, and COMSOL. PSE requires no simulator,
server, or transport package. A successful call or reported convergence
describes what the tool did. The physical state still needs verification.
For the model itself, see [flowsheets](flowsheets.md) and
[thermodynamics and properties](thermodynamics-and-properties.md).

## Session setup

**Local transport, licensed features only.** Run the server over stdio or
bind it to a loopback address. Never patch around, stub, or skip license
or edition checks. Treat edition-gated tools as unavailable unless licensed.
An exposed server lets others alter the model, and bypassing a license
makes the result unauthorized and prevents reproduction under that license.

**Discover before mutating.** Start with read-only calls to list tools,
exact property-package keys, units of measure, and the specification
variables each process unit exposes. Use the returned identifiers verbatim.
Names, units, and exposed properties vary across servers and builds, so a
guessed key can fail or direct an edit to the wrong variable.

## Specification fidelity

**Read back every write.** Before sending an edit, check that absolute
temperature and pressure are positive, fractions lie in [0, 1] and sum to
one, and flows are nonnegative. Read back the applied state in the declared
units and compare it with the request. Treat any mismatch as a failed
specification even if the call succeeded. A server can accept an invalid
edit while retaining the prior state, leaving subsequent checks and solves
to examine the wrong case.

## Closure independent of simulator checks

**Close balances outside the simulator.** From exported stream records,
independently compute mass, component, and energy residuals across the
overall envelope. Check balances for every mixer or splitter adjacent to
a tear and compute differences between tear endpoints. Read duties from
the saved model file when tools omit them. Normalize the energy residual
by the sum of the magnitudes of enthalpy flows and duties so cancellation
cannot hide error. Apply [independent recomputation](numerical-testing.md#independent-recomputation)
and [tolerances](numerical-testing.md#tolerances). A loosely converged
recycle can pass every server check with matching tear endpoints while
the envelope, mixer, and energy balances still fail to close.

**Test recycle tolerance sensitivity.** Tighten recycle tolerances and
solve again. Accept the loop only when reported streams and closure
residuals stop changing at the [materiality scale](numerical-testing.md#fitness-for-purpose).
Tear agreement measures the iteration step and cannot establish physical
closure. Diagnose [EO versus sequential-modular failure modes](flowsheets.md#equation-oriented-solver-diagnostics-and-external-function-coupling)
and [bound the claim](failure-triage.md#bound-the-claim).

## Property-model evidence

**Simulator silence is not suitability.** A lack of warnings gives no
evidence that a property model fits the regime. Follow [model selection](thermodynamics-and-properties.md#model-selection-conventions-and-provenance)
and [property-model applicability](flowsheets.md#structure), then check
[phase stability](thermodynamics-and-properties.md#phase-stability-and-flash-reliability).
When a decision depends on a phase split, compare predictions with reference
data in that range. Spread between packages bounds sensitivity to the
choices tested but validates neither package. Near an azeotrope, incompatible
packages for a nonideal polar mixture can close balances without warnings
yet predict materially different temperatures, duties, and vapor compositions.

## Records and claims

**Retain the session as evidence.** Record simulator and server builds,
transport, tool list, requested and applied states, property package, and
parameter source. Save raw diagnostics and the model file. Keep failed
cases alongside successful ones under [result retention](operating-model.md#result-retention)
because server-side state disappears when the session ends.

**Scope claims to exercised operations.** Limit claims to the operations,
unit types, mode (such as steady state), transport, and build exercised.
Repeat specification readback, independent balance closure, and tolerance
sensitivity checks on the intended build before relying on it. A listing
alone provides no evidence that an untested tool works.
