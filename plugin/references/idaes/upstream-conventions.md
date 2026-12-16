# Upstream conventions and pull request preflight

Use this reference with `pse:idaes` for contributions to IDAES projects.
Follow [Git and delivery](../workflow/github-and-git.md#git-issue-tracking-and-delivery)
for branch and pull request handling and
[numerical testing](../workflow/numerical-testing.md#numerical-testing)
for evidence that the model behaves as intended.

## Shared checks

**Repository gates first.** Before writing code or tests, read and cite the
target checkout's `conftest.py`, `pyproject.toml`, `pytest.ini`,
`.github/workflows/`, developer documentation and `.github/PULL_REQUEST_TEMPLATE.md`.
These files outrank cached notes because releases and forks differ in warning
filters, marker enforcement and required checks.

**Preflight before a pull request.** From the installed plugin run
`python3 scripts/workflow/upstream_preflight.py --repo <checkout>` (add
`--staged` before committing and `--json` for a record). Fix every error and
run the listed CI and pre-commit commands because preflight reads the marker,
header, template and lint configuration and lists checks without running them.

**Check the full branch.** Compare the branch with its merge base as preflight
does, since the staged diff can omit earlier mistakes. Resolve local agent or
PSE files absent from the base, changed tests missing an enforced tier or
carrying multiple tiers, and new files missing the configured license header.

**Local agent files stay local.** Keep scratch notes, unrequested worktrees
and contributor configuration out of upstream changes so maintainers receive
only project work. Unless the upstream base already tracks them, exclude
`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `docs/pse/`, `docs/scientific/`, `.claude/`,
`.codex/`, `.agents/`, `.cursor/rules/pse.mdc` and `.github/copilot-instructions.md`
locally through `.git/info/exclude` or keep them outside the checkout.

**Disclose actual assistance.** Fill out the pull request template and draft
the AI-use disclosure from the session's actions, including the Large Language
Model section in IDAES core and PrOMMiS. Tick only checks that ran because
each box is a statement to maintainers.

## IDAES core gates

**One tier marker per test.** Follow `conftest.py` and select exactly one
[testing tier](https://idaes-pse.readthedocs.io/en/stable/reference_guides/developer/testing.html)
from `unit`, `component` and `integration`, or `performance` where the checkout
accepts it. Keep `unit` tests solver-free and under two seconds for fast feedback,
and check every new model with [`assert_units_consistent`](./unit-models-and-arcs.md)
to catch dimensional errors.

**Match CI configuration.** Run `black --check`, `pylint` with
`.pylint/pylintrc` and `typos` with `.github/workflows/typos.toml` to reproduce
CI locally. Apply `file_header.txt` to new Python files with
`addheader -c addheader.yml` for the project license.

**Edit notebook sources.** In [IDAES examples](https://github.com/IDAES/examples),
edit the source notebook and cell tags, keeping paired `.py` sources synchronized
where present. Run `idaesx pre` and the repository's notebook tests because
preprocessing regenerates the documentation, test and user variants.

## PrOMMiS gates

**Preserve exceptions.** Handle specific failures explicitly because a bare
or broad `except` that discards an error hides a failed solve and triggers
`custom_pylint`'s `silent-exception-handling` check in `pyproject.toml`.

**Report and test unit models.** Supply `report()` for new or updated unit
models and add diagnostic tests so reviewers can inspect model behavior.
Check local enforcement because PrOMMiS registers IDAES markers without the
same tier enforcement as IDAES core.

**Test solution notebooks.** Run `pytest --nbmake -m "solution"` on the
documentation notebooks, plus `typos` and `black`, to reproduce CI checks.
Apply `copyright_header.txt` to new files with `addheader -c .addheader.yml`.

**Test the operating envelope.** Compare [QGESS plant costs](./costing-blocks.md)
(`QGESSCostingData`) with a published or retained case to detect cost basis
errors. Exercise [property packages](./property-packages.md) at the flowsheet's
mixed-acid compositions and solid particle-size distributions, checking that
distribution fractions sum to one.

## WaterTAP gates

**Warnings are errors.** Upstream `pytest.ini` sets `filterwarnings = error`,
even if an older checkout ignores deprecation warnings. Fix the warning or
document a narrow ignore with a source so other warnings remain visible.

**Exercise the flowsheet interface.** When touching UI exports, keep
[`export_to_ui()`](https://watertap.readthedocs.io/en/stable/how_to_guides/how_to_use_ui_api.html)
aligned with the flowsheet inputs and outputs. Build and solve through the
returned `FlowsheetInterface` because the UI and its tests use that path.

**Check unit and costing changes.** Run the [`UnitTestHarness` checks](./unit-models-and-arcs.md)
for unit solutions and conservation, and verify [costing order](./costing-blocks.md)
so totals exist before downstream metrics use them.

## PARETO gates

**Test workbook inputs.** Exercise `get_data` with repository case studies,
checking sheet names, set members, missing entries and units from
`get_display_units` before solving. Call `assert_units_consistent` in model tests
to catch mismatches between workbook and model units.

**Keep Windows CI portable.** Use `pathlib`, specify text encodings and avoid
shell-only steps and case-sensitive path assumptions because the pytest
matrix includes Windows runners.

**Protect operator data.** Never commit proprietary field or operator data,
and keep it outside the repository. Never bypass the `stagedfright` pre-commit
hook because it blocks staged data files unless `.stagedfright/checks.py` or
an allowfile clears them.
