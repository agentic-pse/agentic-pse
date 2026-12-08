# IDAES ecosystem conventions

This reference serves `pse:idaes` for models built on, and pull requests to,
the IDAES family of public repositories:
[IDAES core](https://github.com/IDAES/idaes-pse) with
[examples](https://github.com/IDAES/examples) and
[idaes-gtep](https://github.com/IDAES/idaes-gtep);
[PrOMMiS](https://github.com/prommis/prommis);
[WaterTAP](https://github.com/watertap-org/watertap) with
[reaktoro-pse](https://github.com/watertap-org/reaktoro-pse) and
[watertap-reflo](https://github.com/watertap-org/watertap-reflo); and
[PARETO](https://github.com/project-pareto/project-pareto). Read the general
principles, then only the section for the repository in front of you.
Numerical failures still follow [failure-triage](failure-triage.md), and
flowsheet structure, degrees of freedom, and solver diagnosis follow
[flowsheets](flowsheets.md).

## Repository gates first

**The repository outranks this note.** Read the target repository's
`conftest.py`, `pyproject.toml`, `pytest.ini`, `.github/workflows/`, developer
documentation, and `.github/PULL_REQUEST_TEMPLATE.md` before writing code or
tests, and cite the file you read. Gates change between releases and differ
between a fork and its upstream: upstream WaterTAP turns every warning into a
test error while an older checkout may only ignore deprecation warnings, and
PrOMMiS registers the IDAES test markers without the enforcement IDAES core
applies. A cached convention that disagrees with the repository is stale.

**Preflight before a pull request.** Run
`python3 scripts/workflow/upstream_preflight.py --repo <checkout>` from the
installed plugin (add `--staged` before a commit, `--json` for a record). It
reads the repository's own marker, header, template, and lint configuration and
compares the branch with its merge base. Errors block: local agent or PSE files
the base does not track, changed tests without exactly one enforced tier
marker, and new files without the configured license header. It lists the
check commands the repository's CI and pre-commit run; run those too, because
the preflight reads gates and does not execute them.

**Local agent files stay local.** `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`,
`docs/pse/`, `docs/scientific/`, `.claude/`, `.codex/`, `.agents/`,
`.cursor/rules/pse.mdc`, and `.github/copilot-instructions.md` belong to the
contributor's setup, not the upstream project. Keep them out of the branch, or
list them in `.git/info/exclude`, unless the upstream base already tracks them.

**Disclose AI assistance the way the template asks.** IDAES core and PrOMMiS
pull request templates carry a Large Language Model use disclosure. Draft the
section from what happened in the session, and tick a verification box only
for a check that ran: a ticked box is the contributor's statement to the
maintainers.

## Interoperation with PrOMMiS skills

**Defer live inspection to installed PrOMMiS skills.** When the host has the
[prommis/pse-skills](https://github.com/prommis/pse-skills) skills
`prommis-explain-diagnostics` or `prommis-help-imports` installed, use them for
live environment and import inspection and for fresh-process diagnostic
capture. Add what they do not cover: root-cause triage, verification against
the repository's tests, and the preflight. When they are absent, run the IDAES
`DiagnosticsToolbox` directly. PSE carries no Flowsheet Inspector wrapper or
import walker of its own, so neither skill set depends on the other.

## IDAES core

**Scale through one mechanism.** New models supply a scaler derived from
[`CustomScalerBase`](https://idaes-pse.readthedocs.io/en/stable/reference_guides/scaling/custom_scaler.html)
with `variable_scaling_routine` and `constraint_scaling_routine`. The legacy
[`idaes.core.util.scaling`](https://idaes-pse.readthedocs.io/en/stable/reference_guides/core/util/scaling.html)
functions (`set_scaling_factor`, `calculate_scaling_factors`) write the same
`scaling_factor` suffix, so mixing both on one block lets the last writer win
silently. Follow the model's existing mechanism or migrate the whole block.

**An initializer restores state.** `InitializerBase.initialize` restores fixed
status, fixed values, and active status in a `finally` block, so after a failed
initialization the degrees of freedom are back to the caller's while free
variables keep the failed iterate. To inspect the failing square problem, fix
the initialization states and run the routine yourself instead of reading the
model after `initialize()` returns. See
[developing initializers](https://idaes-pse.readthedocs.io/en/stable/reference_guides/initialization/developing_initializers.html).

**Diagnose structure before numerics.** Run
[`DiagnosticsToolbox`](https://idaes-pse.readthedocs.io/en/stable/reference_guides/core/util/diagnostics/diagnostics_toolbox.html)
`report_structural_issues()` until it is clean, then
`report_numerical_issues()`. A problem inside a named `Expression` appears on
every constraint that uses it, so trace a repeated warning to the shared
expression before editing constraints one by one. A zero Jacobian row or column
at one point can come from a variable value of zero rather than from the
structure; re-check at a perturbed point before restructuring.

**One tier marker per test.** IDAES core's `conftest.py` fails any test without
exactly one of `unit`, `component`, `integration`, or `performance`; `unit`
tests need no solver and run in under 2 s. Call `assert_units_consistent` on
every new model. See [testing](https://idaes-pse.readthedocs.io/en/stable/reference_guides/developer/testing.html).

**Format, lint, spell, and license.** CI runs `black --check`, `pylint` with
`.pylint/pylintrc`, `typos` with `.github/workflows/typos.toml`, and new Python
files carry `file_header.txt` through `addheader -c addheader.yml`.

**Notebooks are tested sources.** In [IDAES examples](https://github.com/IDAES/examples)
the source notebook is preprocessed by `idaesx pre` into documentation, test,
and user variants; edit the source notebook and its cell tags, never a
generated variant, and run the notebook tests the repository's CI runs.

## PrOMMiS

**Exceptions are not silenced.** PrOMMiS enables the `custom_pylint`
`silent-exception-handling` message in `pyproject.toml`; a bare or broad
`except` that discards the error fails linting and hides a failed solve.

**Unit models report.** The pull request checklist asks for a `report()`
method on new or updated unit models and for diagnostic tests of models.

**Notebooks and spelling.** CI runs `pytest --nbmake -m "solution"` over the
documentation notebooks, `typos`, and black; new files carry
`copyright_header.txt` through `addheader -c .addheader.yml`.

**Costing and property tests cover the operating envelope.** Plant costing
follows the QGESS costing block (`QGESSCostingData`); test against a published
or retained cost case. Test property packages at the mixed-acid compositions and
solid particle-size distributions the flowsheet operates at, and check that
distribution fractions sum to one. See the
[PrOMMiS documentation](https://prommis.readthedocs.io/en/latest/).

## WaterTAP and Reaktoro

**Test unit models through the harness.** Subclass
[`UnitTestHarness`](https://watertap.readthedocs.io/en/stable/how_to_guides/how_to_use_unit_test_harness.html)
and implement `configure()` to build the model and fill `unit_solutions` and
`conservation_equality`. The harness checks `assert_units_consistent`, zero
degrees of freedom, initialization, conservation, and the solutions.

**Warnings are errors.** Upstream `pytest.ini` sets `filterwarnings = error`;
fix the warning or add a narrow, sourced ignore, never a blanket one.

**Costing order matters.** On a `WaterTAPCostingBlockData` flowsheet costing
block, `base_currency` and `base_period` are set before unit costing blocks
are built, because unit capital and operating costs convert to them. A unit's
`cost_factor` of `"TIC"` applies the package's total installed cost factor,
and `add_LCOW` follows `cost_process()`, which builds the totals it divides. See [WaterTAP costing](https://watertap.readthedocs.io/en/stable/technical_reference/costing/watertap_costing.html).

**User-interface exports stay runnable.** A flowsheet's `export_to_ui()`
returns a `FlowsheetInterface` that the UI and its tests build and solve; keep
it in step with the flowsheet's inputs and outputs. See the
[UI guide](https://watertap.readthedocs.io/en/stable/how_to_guides/how_to_use_ui_api.html).

**Gray-box chemistry needs verified derivatives.** A
[reaktoro-pse](https://github.com/watertap-org/reaktoro-pse) `ReaktoroBlock`
couples Reaktoro equilibrium through a gray-box model. Check its Jacobian
scaling (`user_scaling` in the Jacobian options) and choose the Hessian
approximation from the installed version's `HessTypes`, then verify
derivatives as in
[external-function coupling](flowsheets.md#equation-oriented-solver-diagnostics-and-external-function-coupling).

## PARETO

**Network models are mixed-integer programs.** PARETO's produced-water
strategic and operational models are MILP or MINLP network problems; report
the solver gap and termination with any optimum, per
[optimization claims](flowsheets.md#optimization-claims).

**Workbook input is validated input.** Case data arrive as Excel workbooks read
by `get_data`; check sheet names, set members, units (`get_display_units`), and
missing entries before solving, and test with the repository's case studies.
Model tests call `assert_units_consistent`.

**CI covers Windows.** The pytest matrix includes Windows runners; use
`pathlib`, avoid shell-only steps, and do not assume case-sensitive paths.

**Never commit proprietary data.** The `stagedfright` pre-commit hook blocks
staged data files that are not cleared by `.stagedfright/checks.py` or an
allowfile. Keep operator data outside the repository and never bypass the hook.
See the [PARETO documentation](https://pareto.readthedocs.io/en/latest/).
