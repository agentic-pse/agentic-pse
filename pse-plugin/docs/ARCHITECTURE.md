# Agentic PSE Architecture

Agentic PSE is a provider- and model-agnostic skill plugin for process systems
engineering (PSE) and computational science repositories. It structures how a
coding agent moves from a research question and equations through numerical
implementation, retained analysis records, independent review, publication
figures, and investigator-approved manuscripts.

## Repository and plugin layout

The repository packages one unified plugin payload under `pse-plugin/plugin/`
while keeping examples, validation tests, contributor scripts, and optional
companions outside the installed payload:

```text
.claude-plugin/marketplace.json   Repository-root marketplace catalog (points to ./pse-plugin/plugin)
install.sh                        Portable copy/symlink installer for any SKILL.md + AGENTS.md host
pse-plugin/
  plugin/                         Installable payload (staged by scripts/package_inventory.py)
    .claude-plugin/plugin.json    Claude Code plugin metadata
    .codex-plugin/plugin.json     Codex plugin metadata
    BANNED.md                     Vague-language ban list enforced by check_prose.py
    README.md                     Standalone plugin user guide
    skills/<skill>/SKILL.md       All 19 callable skills (pse:<skill>)
    references/
      workflow/                   Operating model, scientific method, numerical testing, writing, Git/GitHub
      sources/                    Zotero and source-lineage boundaries
      visualize/                  Plotting, LaTeX, Quarto, slide decks, release QA
      hosts/                      Host guides (claude.md, codex.md, generic.md)
    assets/                       Process symbol library (Typst), Matplotlib/LaTeX/Quarto/project templates
    scripts/                      Readiness, project setup, prose check, hook installer, bibliography sync
  examples/                       Worked studies (HDA recycle, binary flash, heptane, heat-equation, Quarto)
  scripts/                        Offline validation (validate.sh), package inventory, local sync helpers
  tests/                          Front-door, doctrine, installation, and safeguard tests
pse-zotero/                       Optional source-linked Zotero and scientific data companion
```

Installed payloads are identified by source commit and SHA-256 tree hash
(`scripts/package_inventory.py`), not semantic release numbers.

## Skill family

All 19 skills live in one `pse:<skill>` namespace and separate workflow stages
from supporting capabilities:

| Group | Skills | Role |
|---|---|---|
| Research and design | `setup`, `research`, `diagnose`, `design` | Align repository records, inspect literature and failures, and specify equations, methods, and checks before coding |
| Execute and deliver | `build`, `analyze`, `write` | Implement models and solvers, run studies and retain numerical records, and draft investigator-approved manuscripts |
| Independent checks | `review`, `prose`, `audit` | Check design readiness and retained scientific support (`review`), writing clarity (`prose`), and practice lean-ness (`audit`) |
| Sources | `zotero`, `data`, `digitize` | Retrieve source-linked provenance, manage retained data lineage, and digitize published plots with QA |
| Visualize | `plot`, `tikz`, `flowsheet`, `latex`, `quarto`, `beamer` | Render publication figures, process flowsheets, LaTeX articles, Quarto documents, and slide decks from retained values |

Direct execution is the default: skills carry work through connected routes
after an initial alignment round, using native host delegation only for bounded
independent tasks when useful. Source and Visualize skills return evidence or
rendered outputs to the invoking stage rather than adding extra workflow phases.

## Thin-skill and shared-reference doctrine

Public `SKILL.md` files stay short and route into versioned Markdown references
under `plugin/references/`. This avoids duplicating scientific rules across
19 skills and keeps each rule under a single owner:

- **Scientific discipline (`references/workflow/scientific-method.md`, `numerical-testing.md`):**
  separates code verification, solution verification, model validation, and
  uncertainty. Numerical tests are result-first and tied to physical or
  mathematical failure modes (balances, analytic/manufactured solutions,
  refinement order, independent implementations, certified bounds) rather than
  arbitrary line-coverage targets or unexplained global epsilons.
- **Project record ownership (`references/workflow/scientific-projects.md`, `analysis-sets.md`):**
  shared scientific context, equations, methods, evidence, decisions, and
  manuscript sources live under `docs/scientific/`; each bounded study owns its
  retained inputs, scripts, results, and figures under `analyses/<short-id>/`.
- **Independent review and investigator promotion (`operating-model.md`, `manuscript-review.md`):**
  rendering a figure or converging a solver never certifies a physical claim.
  Review inspects retained records and recomputes selected claims independently;
  the investigator approves the exact reviewed revision and its limits before
  manuscript use.
- **Concrete scientific language (`BANNED.md`, `scientific-writing.md`):**
  replaces vague software jargon and promotional writing tells with concrete
  quantities, equations, files, and evidence.

## Deterministic checks and opt-in hooks

Validation and safeguards run offline with standard Python (`PyYAML`, `NumPy`),
Git, Bash, and `ripgrep`:

- `pse-plugin/scripts/validate.sh`: verifies package inventory, runs unit and
  doctrine tests, checks hook templates, enforces `check_prose.py` with zero
  terminology violations across `plugin/`, scans for unresolved `TODO`
  placeholders, and syntax-checks every shell script (`bash -n`).
- `plugin/scripts/workflow/check_readiness.py`: read-only capability check
  reporting core tools, TeX/Quarto renderers, and optional source tools.
- `plugin/scripts/workflow/setup_scientific_project.py`: previews and writes
  `docs/scientific/README.md`, `docs/scientific/CONTEXT.md`, and the managed
  `<!-- PSE:BEGIN PROTOCOL -->` section in root `AGENTS.md`.
- `plugin/scripts/workflow/check_prose.py`: checks banned terminology,
  project glossary rules, reader-facing internal identifiers, and academic prose
  advisories.
- `plugin/scripts/workflow/install_pse_hooks.py` and `pse-test-gate.py`:
  optional, user-approved hooks for Claude Code and Codex that inject confirmed
  roles at session entry, block on banned terminology in session-written
  scientific prose at Stop, and report test-file edits as advisories. Hooks
  stay silent outside repositories containing `docs/scientific/CONTEXT.md`.

## Multi-host design

PSE makes no assumption about model provider, cloud vendor, or agent runtime:

- **Claude Code & Codex:** install directly from the repository-root
  `.claude-plugin/marketplace.json` catalog (`pse@pse`), with host-specific
  notes in `plugin/references/hosts/claude.md` and `codex.md`.
- **Any Agent / IDE (`SKILL.md` + `AGENTS.md`):** install the complete
  `pse-plugin/plugin/` directory anywhere via `./install.sh --target <dir>`
  (copy or symlink) and follow `plugin/references/hosts/generic.md`.
- **Optional `pse-zotero/` boundary:** bibliography authority stays in Zotero;
  the optional `pse-zotero/` companion exposes local source-linked evidence and
  data queries without storing private libraries or PDFs inside the plugin
  payload.

## Key architectural decisions

| Decision | Rationale |
|---|---|
| Single unified `pse` plugin payload | One installable tree avoids split namespaces, forwarding skills, and drifted copies of scientific rules. |
| Self-contained at runtime | PSE never requires another workflow plugin, hosted service, or specific model provider to run. |
| Git and issue tracker as sole state | No parallel lifecycle database; Git commits, issues, and retained analysis files stay authoritative. |
| Source commit + tree hash identity | Prevents version-number ceremony while letting installed copies be verified byte-for-byte against source. |
| Advisory science, deterministic prose/structure checks | Automated scripts enforce concrete terminology, inventory, and link integrity; scientific truth and claim boundaries remain with the investigator and domain evidence. |
