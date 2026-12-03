# Agentic PSE Architecture

Agentic PSE is a provider- and model-agnostic skill plugin for process systems
engineering (PSE) and computational science repositories. It supports both
reusable scientific software packages (`repository role: tool`) and bounded
scientific studies (`repository role: analysis`), structuring work from
governing equations and numerical verification through equation-oriented
flowsheets, retained analysis records, independent review, publication figures,
and investigator-approved manuscripts.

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
    .antigravity-plugin/plugin.json  Antigravity plugin metadata
    BANNED.md                     Vague-language ban list enforced by check_prose.py
    README.md                     Standalone plugin user guide
    skills/<skill>/SKILL.md       All 19 callable skills (pse:<skill>)
    references/
      workflow/                   Operating model, scientific method, numerical testing, domain standards, writing, Git/GitHub
      sources/                    Zotero and source-lineage boundaries
      visualize/                  Plotting, LaTeX, Quarto, slide decks, release QA
      hosts/                      Host guides (claude.md, codex.md, antigravity.md, generic.md)
    assets/                       Process symbol library (Typst), CONTEXT.md & CONTEXT-tool.md, Matplotlib/LaTeX/Quarto templates
    scripts/
      workflow/                   Readiness, project setup, prose check (--claims), hook installer
      sources/                    Standalone verify_citations.py, bibliography sync
      visualize/                  latex_visual_qa.py (layout/DPI/contrast), submission_preflight.py, LaTeX toolchain check
  examples/                       Worked studies & packages (eos-derivative-kernel, HDA recycle, heptane, binary flash, heat-equation, Quarto)
  scripts/                        Offline validation (validate.sh), package inventory, local sync helpers
  tests/                          Front-door, doctrine, trigger BM25/byte-cap, example, installation, and safeguard tests
pse-zotero/                       Optional source-linked Zotero and scientific data companion
```

Installed payloads are identified by source commit and SHA-256 tree hash
(`scripts/package_inventory.py`), not semantic release numbers.

## Skill family

All 19 skills live in one `pse:<skill>` namespace and separate workflow stages
from supporting capabilities:

| Group | Skills | Role |
|---|---|---|
| Research and design | `setup`, `research`, `diagnose`, `design` | Prepare `analysis` or `tool` scientific records (1-question fast path), inspect literature and failures, and specify equations, methods, and checks (or a bounded Quick Feasibility Probe) before coding |
| Execute and deliver | `build`, `analyze`, `write` | Implement models and solver kernels, run studies and retain numerical records, and draft investigator-approved manuscripts and referee rebuttals |
| Independent checks | `review`, `prose`, `audit` | Check design readiness and retained scientific support (`review`), writing clarity (`prose`), and practice lean-ness (`audit`) |
| Sources | `zotero`, `data`, `digitize` | Retrieve source-linked provenance, manage retained data lineage, and digitize published plots with QA |
| Visualize | `plot`, `tikz`, `flowsheet`, `latex`, `quarto`, `beamer` | Render publication figures, ISO 10628 BFDs/PFDs, LaTeX articles, Quarto documents, and slide decks from retained values |

Skills carry work through connected stages after an initial alignment round.
PSE does not divide, assign, or route work between agents; that belongs to the
user and their host. Source and Visualize skills return evidence or
rendered outputs to the invoking stage rather than adding extra workflow phases.

## Thin-skill and shared-reference doctrine

Public `SKILL.md` files stay short (enforced under 12 KB per skill in CI) and
route into versioned Markdown references under `plugin/references/`. This
avoids duplicating scientific rules across 19 skills and keeps each rule under
a single owner:

- **Role-aware project scaffolding (`assets/workflow/project/CONTEXT.md`, `CONTEXT-tool.md`, `skills/setup/SKILL.md`):**
  `pse:setup` inspects the repository, infers `repository role: analysis` or
  `repository role: tool`, and presents defaults in a one-question fast path
  (`Accept defaults` or `Customize`). `CONTEXT-tool.md` adds package scope,
  public validation boundaries, exact derivative invariants, two verification
  tiers, and deterministic work-count gates. Snakemake stays strictly opt-in
  and is omitted unless requested or already present (`Snakefile`).
- **Scientific discipline and engineering-standard alignment (`references/workflow/`):**
  - `numerical-testing.md` & `scientific-method.md`: code verification,
    solution verification (Roache GCI for discretized PDEs/DAEs), validation
    uncertainty budget aligned with **ASME V&V 10 & V&V 20**, exact
    derivatives/Hessians, physically scaled comparisons, and deterministic
    work-count ceilings.
  - `thermodynamics-and-properties.md` & `estimation-and-surrogates.md`:
    property-package interface principles aligned with **CAPE-OPEN Thermo
    v1.1**, **IUPAC/NIST ThermoML**, **NIST TDE / DIPPR 801**, and **JCGM
    100:2008 (GUM)** uncertainty weighting, observation admissibility/quarantine,
    Michelsen TPD stability, and held-out series validation.
  - `flowsheets.md`, `dynamics-and-tea.md`, & `skills/flowsheet/SKILL.md`:
    **IDAES / Pyomo / IPOPT** equation-oriented diagnostics
    (`DiagnosticsToolbox`, `SVDToolbox`, `derivative_test`, active-bound and
    dual audits), **AACE RP 18R-97 (2020)** Estimate Classes 1–5 and **DOE/NETL
    QGESS** (`NETL-PUB-22580` / `DOE-NETL-2024/4856`) five-tier capital ladder,
    and **ISO 10628-1/2**, minimal **ANSI/ISA-5.1-2024** primary loops, and
    **DEXPI** data-centric diagram separation.
  - *Scope boundary:* references align with engineering principles and
    conventions without implementing binary COM/COBIA middleware, full P&IDs or
    DEXPI XML exports, or claiming third-party standard certification.
- **Project record ownership and exploratory probes (`scientific-projects.md`, `analysis-sets.md`, `operating-model.md`):**
  shared scientific context, equations, methods, evidence, decisions, and
  manuscript sources live under `docs/scientific/`; each bounded study owns its
  retained inputs, scripts, results, and figures under `analyses/<short-id>/`.
  `pse:design` provides an opt-in **Quick feasibility probe** escape hatch
  whose outputs are stamped exploratory and cannot be promoted without full
  Design, Build, and Review.
- **Independent review, writing, and investigator promotion (`operating-model.md`, `manuscript-review.md`, `scientific-writing.md`):**
  rendering a figure or converging a solver never certifies a physical claim.
  Review inspects retained records and recomputes selected claims independently;
  the investigator approves the exact reviewed revision and its limits before
  manuscript use. `scientific-writing.md` and `manuscript-review.md` also cover
  atomic peer-review rebuttals, journal template currency, and the fresh-reader
  test.
- **Concrete scientific language (`BANNED.md`, `scientific-writing.md`):**
  replaces vague software jargon and promotional writing tells with concrete
  quantities, equations, files, and evidence.

## Deterministic checks and opt-in hooks

Validation and safeguards run offline with standard Python (`PyYAML`, `NumPy`),
Git, Bash, and `ripgrep`:

- `pse-plugin/scripts/validate.sh`: verifies package inventory, runs all unit,
  doctrine, example (including `eos-derivative-kernel`), and offline BM25
  skill-trigger + 12 KB skill byte-cap tests (`tests/test_skill_triggers.py`
  against `tests/skill_trigger_evals.json`), checks hook templates, enforces
  `check_prose.py` with zero terminology violations across `plugin/`, scans for
  unresolved `TODO` placeholders, and syntax-checks every shell script
  (`bash -n`).
- `plugin/scripts/workflow/check_readiness.py`: read-only capability check
  reporting `Core`, `Documents (Plain LaTeX)`, `Documents (Quarto / Beamer /
  ChemE)`, `Visuals & QA` (`matplotlib`, `cv2`, PDF visual QA tools, Typst +
  Latin Modern OTF), `Workflow automation (optional)` (opt-in Snakemake), and
  `Sources` (including zero-dependency `verify_citations.py` alongside optional
  `pse-zotero`).
- `plugin/scripts/workflow/setup_scientific_project.py`: previews and writes
  `docs/scientific/README.md`, role-aware `docs/scientific/CONTEXT.md`
  (`CONTEXT.md` or `CONTEXT-tool.md`), and the managed
  `<!-- PSE:BEGIN PROTOCOL -->` section in root `AGENTS.md`.
- `plugin/scripts/workflow/check_prose.py`: checks banned terminology, project
  glossary rules, reader-facing internal identifiers, numeric density, academic
  prose advisories, and optional `--claims` unanchored-prose paragraphs
  (paragraphs of at least 40 words lacking numbers, citations, or
  equation/figure/table/section references).
- `plugin/scripts/sources/verify_citations.py`: zero-dependency standard-library
  BibTeX verifier querying Crossref, DataCite, OpenAlex, and arXiv for title,
  first-author surname, year, and retraction signals, with idempotent
  `--annotate` comments and `--json` reporting.
- `plugin/scripts/visualize/submission_preflight.py`: pre-upload auditor for
  LaTeX manuscripts checking archive size, `.bbl` presence, missing or
  case-mismatched includes, stray editorial/auxiliary files, private comments,
  and optional `--double-blind` leaks.
- `plugin/scripts/visualize/latex_visual_qa.py`: checks PDF text overlaps,
  margin encroachments, embedded raster image DPI (`pdfimages -list`), and
  rendered grayscale contrast (`pdftoppm` PGM) across `article`, `beamer`, and
  `standalone` profiles.
- `plugin/scripts/workflow/install_pse_hooks.py` and `pse-test-gate.py`:
  one optional, user-approved Stop hook for Claude Code, Codex, and Antigravity
  that blocks on banned terminology in session-written scientific prose and
  reports test-file edits. It dates the session from the host's transcript and
  reads the starting state from Git, so nothing runs at session entry. The hook
  stays silent outside repositories containing `docs/scientific/CONTEXT.md`.

## Multi-host design

PSE makes no assumption about model provider, cloud vendor, or agent runtime:

- **Claude Code & Codex:** install directly from the repository-root
  `.claude-plugin/marketplace.json` catalog (`pse@pse`), with host-specific
  notes in `plugin/references/hosts/claude.md` and `codex.md`.
- **Antigravity:** install the same directory natively with
  `agy plugin install`, with notes in `plugin/references/hosts/antigravity.md`.
- **Any Agent / IDE (`SKILL.md` + `AGENTS.md`):** install the complete
  `pse-plugin/plugin/` directory anywhere via `./install.sh --target <dir>`
  (copy or symlink) and follow `plugin/references/hosts/generic.md`.
- **Optional `pse-zotero/` boundary:** bibliography authority stays in Zotero
  when adopted; the optional `pse-zotero/` companion exposes local
  source-linked evidence and data queries without storing private libraries or
  PDFs inside the plugin payload, while `verify_citations.py` enables
  standalone citation verification without Zotero.

## Key architectural decisions

| Decision | Rationale |
|---|---|
| Single unified `pse` plugin payload | One installable tree avoids split namespaces, forwarding skills, and drifted copies of scientific rules. |
| Self-contained at runtime | PSE never requires another workflow plugin, hosted service, Zotero, Snakemake, or a specific model provider to run. |
| Role-aware `analysis` and `tool` tracks | Reusable thermodynamic/solver packages need derivative invariants and work-count gates without study-manuscript ceremony; studies need retained results and claim promotion. |
| Git and issue tracker as sole state | No parallel lifecycle database; Git commits, issues, and retained analysis files stay authoritative. |
| Source commit + tree hash identity | Prevents version-number ceremony while letting installed copies be verified byte-for-byte against source. |
| Advisory science, deterministic prose/structure/trigger checks | Automated scripts enforce concrete terminology, inventory, link integrity, skill discoverability (BM25 + byte cap), and submission preflight; scientific truth and claim boundaries remain with the investigator and domain evidence. |
