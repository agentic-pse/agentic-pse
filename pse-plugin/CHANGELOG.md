# Changelog

## Unreleased

- Stop the prose Stop hook from blocking fitting `regression`, process routes,
  and robustness to a named perturbation, and ignore Beamer overlay
  specifications in slide scans. Add Setup `--fork-local`, which keeps all PSE
  scaffolding in `.git/info/exclude`, and an upstream pull-request preflight.
  Diagnose missing or unloadable `mutool` in readiness and visual QA, report
  undefined LaTeX macros in submission preflight, add an optional ETD
  accessibility checklist, and report the `project-data` adoption that
  `CONTEXT.md` declares.

- Keep repeated manuscript revision from drifting into an audit log: a
  subtraction and emphasis pass, a materiality bar for manuscript findings, a
  framing and currency check, and an Editorial Health Summary in
  `check_prose.py`.

- Support Antigravity natively: plugin manifest, host guide, and Stop hook.

- Register only the Stop hook. Reinstalling or removing hooks drops the earlier
  `SessionStart`, `SubagentStart`, and `UserPromptSubmit` entries. Agent roles,
  execution modes, and work assignment are left to the user and their host.

- Standardize the public package identity on Agentic PSE (`pse@pse` in Claude
  Code and Codex) and retire legacy naming and compatibility shims.

- Archive the companion analysis notebook and its Quarto site. Review uses
  retained results, and manuscript promotion confirms the exact result commit.

## 2.3.0

- Make ordinary Quarto HTML the living analysis-notebook view.
- Add a guarded no-execute notebook scaffold and an opt-in LuaLaTeX PDF profile.
- Remove the retired interactive companion from the active Visualize package.
- Share slide style defaults and a delivery check across Beamer, Quarto, and PowerPoint.

## 2.2.1

- Require one claim-led figure for each central retained numerical relationship
  or comparison; a table, summary statistic, or CSV link cannot replace it.
- Keep table-only results for a few scalar or categorical values, exact lookups,
  and diagnosed negative results when the notebook explains why plotting would
  not clarify the claim.
- Route plottable Analyze and Summarize results through PSE Plot when installed,
  and return table-only central comparisons from Review as Revise.
- Move the six PSE lifecycle hooks out of the versioned plugin runtime into one
  stable user-owned executable selected only by repository-local PSE hook files.

## 2.2.0

- Reconcile existing repository routing during Setup without overwriting custom
  guidance, and stop copying generic decision-record starters.
- Add the read-only `pse:audit` supporting skill and replace software ceremony
  with direct scientific questions, values, diagnostics, and checks.
- Require useful method-specific numerical results before completion or
  notebook creation; retain failed cases only when they bound real results.
- Create and render the working analysis notebook before Review, keep Review
  advisory, and reserve manuscript promotion to the investigator.

## 2.1.0

- Replace the disabled broad Review Stop hook with a session-baselined gate
  that blocks completion only for unapproved persistent test growth.
- Add an Explore-to-Promote boundary, generated-repository fallback doctrine,
  and proportional named PSE reviewer protocols.

## 2.0.0

- Split optional companion skills into `pse-sources` and `pse-visualize`; core
  `pse` keeps its nine workflow skills.
- **Breaking:** `pse:{zotero,mathpix,data,digitize}` moved to
  `pse-sources:*` and `pse:{plot,tikz,pgfplots,latex,quarto,revealjs,beamer}`
  moved to `pse-visualize:*`. The old `pse:*` names have no compatibility
  aliases.
- Allow Setup to adopt a clear repository-owned analysis path and meaningful
  child names while keeping `analyses/<short-id>/` as the creation default.

## 1.1.1

- Remove repository profile labels; the PSE plugin and its canonical context
  now own scientific-repository setup.
- Keep the PSE Review reminder and activate it from
  `docs/scientific/CONTEXT.md` instead of an `AGENTS.md` profile line.
- Temporarily disable the Stop hook after repository-wide change accounting
  overrode legitimate user-decision stops; retain its script for redesign.
- Make the sole analysis-notebook template use the reviewed compact 10 pt,
  explicit-margin, and table-spacing defaults without changing manuscripts or
  presentations.

## 1.1.0

- Replace central research journals with analysis-local research notebooks.
- Add personal and repository-scoped terminology enforcement.
- Reconcile structural acceptance before Review Pass.
- Require claim-led figures and an intended-use disposition before notebook
  completion.
- Add representative routing checks, installed-plugin verification, and an
  opt-in PSE Review reminder for scientific-computing repositories.
