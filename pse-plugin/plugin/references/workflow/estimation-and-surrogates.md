# Parameter estimation and surrogates

## Estimation formulation

**Match the objective to the error structure.** Ordinary least squares (OLS)
assumes error-free independent variables and constant response variance. When
measurements span heterogeneous magnitudes or instruments, use weighted least
squares (WLS) or maximum-likelihood estimation (MLE) weighted by the inverse
measurement variance. When independent state variables such as $T$, $P$, or
liquid composition $x$ carry non-negligible uncertainty alongside measured
responses, use an errors-in-variables (EIV) formulation
([Anderson, Abrams, and Grens 1978](https://doi.org/10.1002/aic.690240103)) so
state-variable errors do not bias the fitted parameters.

**Trace every weight to an uncertainty origin.** Derive objective weights from
reported experimental uncertainties, replicate scatter, or an explicit variance
model. Before converting published error bars into WLS or EIV weights, verify
the GUM coverage factor (JCGM 100:2008 in [sources](scientific-writing.md#sources)):
distinguish standard uncertainty $u$ from expanded uncertainty $U = k u$ (for
example, $k = 2$ for a 95% confidence interval) and convert all inputs to a
consistent standard-uncertainty basis. Never assign manual weights without a
recorded physical or statistical basis. Keep numerical scaling of residuals
separate from statistical weights so the estimated parameter covariance
reflects measurement uncertainty rather than solver scaling factors.

**Classify observation admissibility and quarantine defects.** Partition
candidate observations into **admissible** (primary, basis-verified
measurements), **candidate** (pending provenance or convention checks), and
**quarantined** (model-derived tables, duplicated rows, or unresolved-basis
entries). Never mix quarantined rows into the fitting objective; keep them
retained with their exclusion reason.

**Separate physical parameter classes.** Keep transferable molecular EoS
parameters, application-specific reaction coordinates, and
initialization-surrogate coefficients in separate parameter tables and fitting
stages so local surrogate adjustments never silently drift physical EoS values.

## Identifiability and conditioning

**Test practical identifiability.** A converged parameter estimate is a
scientific result only if the observations determine it. Assess practical
identifiability with profile likelihood
(Raue et al. 2009 in [sources](scientific-writing.md#sources)) or bounded
constrained sweeps rather than relying on a local optimum alone. When a
parameter is structurally or practically unidentifiable, fix it to a sourced
physical value, reparameterize, or report the unresolved direction explicitly.

**Inspect the Fisher information and correlation structure.** Compute the
Fisher information matrix (FIM), parameter covariance matrix, and pairwise
correlation matrix at the solution. High condition numbers or pairwise
correlations near $\pm 1$ indicate collinear parameters whose individual
uncertainties are misleading. Report joint confidence regions or the
correlation matrix rather than independent $\pm$ intervals alone
([model adoption and comparison](scientific-method.md#model-adoption-and-comparison)).

**Check sensitivity to excluded points and subsets.** Verify whether excluding
suspected outliers, individual laboratories, or boundary isotherms shifts
parameters beyond their joint uncertainty. Never drop observations silently:
retain excluded rows with their provenance and physical or diagnostic reason
for exclusion.

## Held-out evaluation and convergence

**Split by complete experimental series.** Calibration is not validation
([verification, validation, and uncertainty](scientific-method.md#verification-validation-and-uncertainty)).
Hold out entire experimental series, isotherms, isobars, or independent sources
rather than random rows from a single curve, because neighboring points on one
curve share systematic errors and inflate apparent predictive accuracy. Trace
derived or duplicated tables so copies stay on the same side of the split. Use
**campaign-blocked cross-validation** (holding out complete experimental
campaigns or laboratories) to select model structure or regularization, and keep
that selection distinct from a **frozen-form all-data refit** used to release
the final parameter set once model form is locked.

**Label correlation, prediction, and extrapolation.** Classify every reported
deviation by its relation to the fitted set: **correlation** on fitted data,
**prediction** on held-out series inside the fitted state and composition
domain, and **extrapolation** outside that domain (Kontogeorgis et al. 2021 in
[sources](scientific-writing.md#sources)). Compare competing models on identical
held-out points with the same statistic.

**Judge convergence at parameter standard-error scale.** A fit is converged for
reporting when additional iterations change no reported parameter by more than
a small fraction of its standard error and no reported prediction at its
printed precision ([scientific method](scientific-method.md#model-adoption-and-comparison);
[fitness for purpose](numerical-testing.md#fitness-for-purpose)). Missed
optimizer tolerances require action when parameters or predictions are still
moving on that scale.

## Surrogates and hybrid models

**Declare the training domain explicitly.** Record the variable bounds, convex
hull, or valid operating envelope of the training set alongside the surrogate,
together with the sampling design (such as Latin hypercube or Sobol sequences)
and held-out approximation error on an independent test sample drawn inside the
same domain.

**Preserve physical and thermodynamic invariants.** Enforce positivity
(pressures, concentrations, rate constants), mass or mole-fraction sums
($\sum x_i = 1$), monotonicity, limiting behavior, and applicable thermodynamic
relations (such as nonnegative entropy production or enthalpy–heat-capacity
consistency) either directly in the surrogate form or through verified residual
checks across the operating domain.

**Prevent silent extrapolation in optimizers.** When embedding a surrogate or
hybrid unit inside a process optimizer, add explicit domain constraints or
check query points against the training hull so the optimizer cannot exploit
spurious surrogate extrema outside the sampled region.

**Verify the full-order model at the surrogate optimum.** Always evaluate the
underlying mechanistic model at the surrogate-optimal design and check active
constraints, balances, and objective values. Report the surrogate-to-full-order
discrepancy; if it is material at the decision scale, refine the surrogate via
adaptive sampling or trust-region updates before claiming an optimum (see
[optimization claims](flowsheets.md#optimization-claims) and
[Biegler 2010](scientific-writing.md#sources)).
