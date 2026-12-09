# Analysis sets

A new PSE-created side study defaults to a root-level analysis set:

```text
analyses/<short-id>/
  inputs/
  scripts/
  results/
  figures/
```

An established repository may retain a coherent analysis set at any safe
repository-relative path and may use any meaningful populated child names.
Adopt that location only when its scientific question, retained content,
callers, and ownership are clear. Do not rename, duplicate, or migrate it
solely to match the default above.

In the default layout, `inputs/` owns the exact retained calculation snapshot
and provenance. An adopted layout assigns the same responsibilities to its
established child names. Analysis scripts, results, figures, and substantive
reports have no accepted owner under `docs/pse/`. Create the
named root only when a real scientific question and retained starting content
exist. Create a subdirectory only when it contains retained content; do not add
placeholder files. The main model, flowsheet, package,
or objective remains in its natural repository location. The one checked
inventory is [`analyses/authority.json`](#analysis-authority); preserve other
structured metadata only when a real repository command consumes it, and add
no status sidecars or lifecycle database.

**Track sources, not bulk renderings:** Git tracks the scripts, notebook
sources, inputs, and the retained values and figures behind results. Keep
rendered HTML notebooks ignored or stored outside Git, with the command that
regenerates them or their location. Tracked bundles bloat history and bury the
changes a reviewer must read.

**One table per sweep:** a parameter sweep writes one results table with one
row per case: case id, swept parameters, solver status, residual, and outputs.
Use CSV or JSON Lines up to about 100,000 rows and Parquet beyond; add a
per-analysis DuckDB or SQLite file only when the analysis already queries its
results with SQL. Write per-case files only for failures under diagnosis and
keep them in the ignored `.pse-runs/` scratch below. The project, not the plugin, owns any Parquet, DuckDB, or
SQLite dependency. Tens of thousands of per-case files hide the failed cases a
reviewer must find and make every comparison a file-walking script; one table
answers both with a filter. Retained inputs follow the
[dataset convention](../sources/datasets.md).

**Optional studies stay decoupled:** the core manuscript test suite does not
depend on files from optional studies or preparation steps, so a missing or
changed side file cannot fail the paper's checks.

Analyze owns inputs, scripts, retained results, and figures. It must retain the
exact values shown in tables and plots. A failed or missing result returns to
Diagnose when its cause is not established. Without a useful method-specific
numerical result, the work cannot be called complete and no empty figure is
created. Review checks the scientific result, failure diagnosis, values,
displays, interpretation, and claim boundary. A status flag,
unexplained failure, or empty display cannot advance.

Retain the necessary method and conditions, result, interpretation, limitations,
and exact evidence paths. A negative result that meets
[failure-triage](failure-triage.md#fix-before-a-negative-disposition) needs a
table or figure only when it clarifies the claim.

A central numerical relationship or comparison backed by retained row-level
values has one claim-led figure that directly answers the scientific question.
This applies to model-versus-observation comparisons, competing methods or
formulations, parameter or sensitivity sweeps, trajectories, refinement or
convergence, and uncertainty distributions. The retained CSV owns the exact
values; a compact table may support the figure but neither a CSV link nor a
table replaces it. A table-only result is appropriate for a few scalar or
categorical values, an exact lookup, or a negative result meeting
[failure-triage](failure-triage.md#fix-before-a-negative-disposition) when the
analysis explains why plotting would not clarify the claim. Preserve discrete
predictions as points unless retained continuous evaluations support a line.

Git and retained result files preserve history. Before Review, state that the
results await independent review and investigator promotion. After Review,
state the reviewed result commit, use, and limitations. Follow the
[investigator promotion procedure](operating-model.md#continuation-and-investigator-promotion)
before manuscript use.

In chat, lead with the authoritative figure when the result has one: show it
inline if the host can display images, and give its caption and absolute path
either way. Then state the interpreted result, evidence quality, limitations,
and remaining scientific question, and link the retained evidence.

## Analysis authority

**One checked inventory names what a checkout reports:** a fresh reader cannot
tell a reviewed result from a probe or a superseded run by folder names such
as `final/` or `option_1/`, so every live study is listed in
`analyses/authority.json`, created when the first study is enrolled and linked
from `CONTEXT.md`. Results live in one of three live tiers or a terminal
archive:

- **`current`:** the single reviewed result set per question and intended
  use, tracked in the study root, with its reported values and the failures,
  exclusions, and negative findings that affect the conclusion.
- **`supporting`:** compact tracked evidence with a named reader, such as a
  replay fixture or an open diagnostic.
- **Work in progress:** probes, candidates, and diagnostics in the ignored,
  worktree-local `.pse-runs/<study>/<run>/`; each sweep writes one case table
  with case IDs, check outcomes, residuals, valid partial values, and refusal
  causes.
- **Archived:** outside the live tree; integrated runs behind a verified
  `archive/<study>/<run-or-revision>` Git ref, never-integrated runs in an
  approved external store.

List `.pse-runs/` in `.gitignore`, or in `.git/info/exclude` under a `local`
footprint. Only selected evidence moves from `.pse-runs/` into the tracked
study root.
New `current` evidence replaces the old set at the same logical key after
Review; a `supporting` entry is archived once its reader or investigation
closes. [Retire work reversibly](github-and-git.md#retire-work-reversibly)
owns the archive step.

The inventory (`schema: 1`) lists, per stable study ID, the study `root`; a
`current` section with exact file paths under logical keys, the
`intended_use`, the `review` locator, any defining `inputs`, and a
`fingerprint`; and `supporting` entries, each with an exact path and a named
`reader`. Paths are exact repository-relative files: no globs, directories,
symlinks, or escapes, and one owner per path. Greenfield studies keep the
default layout and stable filenames; brownfield studies may adopt existing
roots and paths, and may freeze old output folders as `legacy_output_roots`
until they are retired.

**A review binds bytes, not paths:** the `fingerprint` hashes the Git blobs of
the `current` files and inputs under their keys. Any byte change or key
swap makes it stale, so the result returns to Review before use; a
byte-identical move keeps the review once the path is updated. Record the
fingerprint from
`python3 <plugin>/scripts/workflow/check_analysis_authority.py fingerprint --study <id>`
(add `--staged` before committing) only after Review.

**Consumers resolve keys, not paths:** Plot, Write, notebooks, and display
generators obtain a deliverable's file with
`check_analysis_authority.py resolve --study <id> --key <key>`, which refuses
a stale review or a working-tree file that differs from Git. Exploratory plots
may read an explicit `.pse-runs/` path; a deliverable may not.

**The check reads Git, in both directions:**
`check_analysis_authority.py validate` inspects the committed tree (`--staged`
the index; `--base-ref <base>` also freezes legacy roots since the merge base),
so `.gitignore` and `git add -f` cannot hide a file. It fails a listed file
that is missing, a tracked file under an enrolled `results/` or `figures/`
without an exact entry, code in those folders, a stale fingerprint, duplicate
ownership, an oversize file without `allow_large`, and any tracked
`.pse-runs/`, `.snakemake/`, or `analyses/_site/`. Run
`validate --base-ref <base>` in repository CI as the merge gate, which holds
with hooks disabled; the [Stop hook](../hosts/stop-hooks.md#what-the-hook-checks)
and [Setup](setup-maintenance.md#analysis-authority-preview) report the same
findings early. An unenrolled repository passes except for tracked scratch.
