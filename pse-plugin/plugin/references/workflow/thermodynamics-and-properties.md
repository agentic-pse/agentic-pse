# Thermodynamics and properties

## Phase stability and flash reliability

**Verify phase stability before accepting a flash.** A converged single-phase
or two-phase flash is only a stationary point of the Gibbs energy; it does not
prove global phase stability. Evaluate the tangent-plane distance (TPD;
[Michelsen 1982a](https://doi.org/10.1016/0378-3812(82)85001-2)) across the
composition space using multiple trial initializations — Wilson $K$-values,
pure-component corners, and both vapor-like and liquid-like trial phases — so
an incipient phase split is not missed.

**Reject trivial roots.** A flash solver can satisfy equal-fugacity equations
by collapsing two phases onto the same thermodynamic state — identical
compositions and identical compressibility or density roots ($y_i = x_i$ and
$Z^{\mathrm{V}} = Z^{\mathrm{L}}$ in $\phi$–$\phi$ flashes, or
$x_i^{\mathrm{I}} = x_i^{\mathrm{II}}$ on the same activity-coefficient branch
in liquid–liquid splits). Confirm that converged phases differ in composition
or, at an azeotrope or pure-fluid saturation state, in density and
compressibility; if a split collapses onto the feed state, run a TPD stability
test to distinguish a true single phase from a trivial-root failure.

**Check VLE, LLE, and VLLE splits by Gibbs energy.** For systems capable of
liquid–liquid or vapor–liquid–liquid equilibria, run stability analysis on the
converged two-phase solution as well as the single-phase feed. Every accepted
multiphase split must strictly lower the total Gibbs free energy at fixed
$(T, P, z)$ (or Helmholtz energy at fixed $(T, V, n)$) relative to fewer-phase
candidates ([Michelsen 1982b](https://doi.org/10.1016/0378-3812(82)85002-4)).

## Thermodynamic consistency

**Check Gibbs–Duhem consistency.** Before adopting experimental mixture data or
a fitted activity-coefficient model, test thermodynamic consistency (area,
point-to-point, or Van Ness residual checks; Mathias 2017 in
[sources](scientific-writing.md#sources)) for isothermal and isobaric VLE sets.
Report data sets that fail consistency checks rather than silently refitting
them into biased parameters.

**Verify Maxwell relations and exact derivatives.** For equations of state
(EoS) and excess-Gibbs models, verify that fugacity coefficients, enthalpy and
entropy departures, and heat capacities satisfy exact thermodynamic identities
against the generating Helmholtz or Gibbs residual energy. Compare analytical
or automatic derivatives against finite differences over the operating domain
under the [tolerance rule](numerical-testing.md#tolerances) to catch sign,
factor, or composition-derivative defects.

**Reconcile reference states across packages.** Enthalpy and entropy values are
only comparable on a shared reference temperature, pressure, aggregation state,
and formation basis. Reconcile reference states and molar or mass bases at
every property-package boundary and reacting unit before closing energy
balances (see [process flowsheets](flowsheets.md#structure)).

**Apply NIST TDE, DIPPR 801, and ThermoML data-quality checks.**
- **Pure-component endpoints ($F_{\mathrm{pure}}$):** check pure-component
  vapor-pressure endpoints alongside mixture Gibbs–Duhem checks so endpoint
  bias is not absorbed into binary interaction parameters.
- **Cross-property consistency:** reconcile $P^{\mathrm{sat}}(T)$ against
  $T_b$, $T_c$, $P_c$, and the Clausius–Clapeyron slope ($\Delta H_{\mathrm{vap}}$)
  before trusting compiled property correlations.
- **Quality tiers and validity bounds:** tag each property row as experimental
  versus predicted or evaluated, and attach mandatory $T_{\min}/T_{\max}$
  validity bounds so correlations are never silently extrapolated.

## Property-package and unit interface requirements

Aligned with CAPE-OPEN Thermo v1.1 architectural principles (principle
alignment only; no COM/COBIA binary middleware or formal standard certification
is required or claimed):

- Decouple the material-state object from the property-package evaluator so
  units query properties without embedding model-specific state assumptions.
- Bind explicit SI units, basis (`mole`, `mass`, or intensive), declared phase
  list, reference states, and flash specification at the package boundary.
- Expose exact analytical partial derivatives alongside property values for
  equation-oriented solvers.
- Run a pre-solve `Validate()` gate that separates typed domain-admission
  refusals from downstream solver failures.

## Equation-of-state pitfalls

**Select the minimum-Gibbs compressibility root.** Cubic and molecular EoS can
yield multiple real compressibility ($Z$) roots at a given $(T, P, x)$. When
three real roots exist, discard the mechanically unstable middle root
($(\partial P / \partial V)_T > 0$) and select the root with the lower molar
Gibbs energy, not merely the smaller or larger $Z$ by phase label. Guard root
finders against supercritical collapse (where only one real root exists),
spinodal crossings, and negative molar volumes during Newton iterations.

**Guard non-cubic EoS domains and finite stability searches.** For SAFT and
electrolyte EoS, check non-cubic spinodal loci ($P_\rho = 0$) and
density-independent permittivity or Born-term domain limits explicitly.
Distinguish a finite-trial TPD or density search from a global phase-stability
certificate.

**Trace pure-component and binary parameters.** Record the exact source, EoS
variant, alpha function, and mixing or combining rule for every pure-component
parameter and binary interaction parameter ($k_{ij}$, $l_{ij}$). Never combine
a binary $k_{ij}$ with different pure-component parameters or a different
mixing rule than the one used to estimate it, and record the temperature,
pressure, and composition applicability window alongside the parameter set.

## Model selection, conventions, and provenance

**Match the property model to the regime.** Use activity-coefficient models
(NRTL, UNIQUAC, Wilson) paired with an appropriate vapor-phase model
($\gamma$–$\phi$) for low-to-moderate pressure polar and strongly nonideal
liquid mixtures, including liquid–liquid miscibility gaps (note that Wilson
cannot represent liquid–liquid phase splitting). Use cubic (PR, SRK) or
molecular equations of state (PC-SAFT, ePC-SAFT; $\phi$–$\phi$) for
high-pressure, near-critical, supercritical, or wide-range vapor–liquid and
electrolyte systems. State why the chosen formulation covers the operating
regime and test its predictions against reference data in that range
(Kontogeorgis et al. 2021 in [sources](scientific-writing.md#sources)).

**Declare electrolyte and reactive conventions explicitly.** Record whether
each species uses the symmetric standard state ($\gamma_i \to 1$ as $x_i \to 1$)
or the unsymmetric infinite-dilution standard state ($\gamma_i^* \to 1$ as
$x_i \to 0$), whether the concentration basis is mole fraction, molality, or
molarity, and whether components are tracked on a true (speciated) or apparent
basis. Separate single-liquid speciation tracers from coupled reactive VLE/LLE
solves, and verify stoichiometry, ionic reference gauge, electroneutrality, and
$K(T)$ versus $\Delta G^\circ(T)$ consistency across mole-fraction and molality
unit shifts. Preserve alternate conventions as named alternatives; never
overwrite one standard state or basis with another
([equation doctrine](scientific-method.md#equation-doctrine)).

**Link records to `pse-zotero` provenance.** When thermophysical data or
parameter sets come through `pse-zotero`, preserve the LinkML
`ThermophysicalRecord` fields — `system_id`, `components`, `property_family`,
`model_formulation`, `convention`, `validity_domain`, `review_disposition`, and
`blocker_codes` — into the project's scientific records. Quarantine records
with unresolved conventions or active `blocker_codes` instead of merging them
into an analysis ([evidence and data authority](../sources/zotero-companion.md#evidence-and-data-authority)).
Diagnose unphysical phase behavior or solver divergence at property evaluations
under [failure triage](failure-triage.md#fix-before-a-negative-disposition).
