# Scientific context

repository role: tool

## Agent role

Setup records one `agent role: <discipline and specialization>` line here,
followed by one paragraph of project-specific responsibilities. The role is a
working mandate applied to investigation, implementation, review, handoffs,
and responses; it is not a credential.

## Package scope and public interface

State the package purpose, supported physical or numerical domain, public
entry points, input validation boundary, and typed outcomes or refusals.

## Equations and derivative invariants

Name the governing equations, reference states, units, bases, exact analytic
derivatives or implicit sensitivities owned by the package, and their
authoritative sources.

## Owners and downstream consumers

Name the accountable owners for equations, numerical kernels, interfaces, and
verification, and list downstream packages, flowsheets, or studies that call
this package.

## Verification tiers and work-count gates

- Fast PR falsifiers: unit, invariant, derivative, and boundary-refusal checks
  run on every change.
- Validation tier: heavier installed-wheel, multi-state, convergence, or
  benchmark suites run before release or material solver changes.
- Work-count gates: deterministic iteration, residual, Jacobian, and Hessian
  evaluation ceilings paired with state-equivalence checks.

## Scientific map

- Formulation: `docs/scientific/formulation.md` when enabled
- Methods: `docs/scientific/methods.md` when enabled
- Verification, validation, and uncertainty: `docs/scientific/evidence.md` when enabled
- Scientific decisions: `docs/scientific/decisions/` when enabled
- Zotero Companion: record the configured capability and project collection,
  or state that no Companion authority is configured

## Claim boundaries

State supported regimes, excluded phenomena, validity limits, and compatibility
limits for downstream callers.
