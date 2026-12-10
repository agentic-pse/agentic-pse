# Agentic PSE

*Full-stack, provider- and model-agnostic agentic coding for process systems engineering*

Agentic PSE turns a coding agent into a disciplined process systems engineering
collaborator across four connected layers:

1. **Thermodynamic & solver packages (`repository role: tool`):** exact first
   and second derivatives and Hessians, CAPE-OPEN Thermo v1.1 interface
   principles, single-boundary input validation, typed outcomes, and
   deterministic work-count gates.
2. **Thermodynamics, speciation & parameter estimation:** Michelsen TPD phase
   stability, Gibbs–Duhem and NIST TDE / DIPPR 801 data consistency, GUM
   uncertainty weighting, observation quarantine, and held-out series
   validation.
3. **Equation-oriented optimization, flowsheets & TEA:** Pyomo, IDAES, and
   IPOPT diagnostics (`DiagnosticsToolbox`, `SVDToolbox`, `derivative_test`),
   certified global bounds alongside local incumbents, and AACE RP 18R-97 /
   DOE/NETL QGESS techno-economic analysis.
4. **Manuscripts, figures & peer review:** standalone `verify_citations.py`,
   `check_prose.py` (`--claims`), `latex_visual_qa.py`,
   `submission_preflight.py`, structured referee rebuttals, and ISO 10628
   BFDs/PFDs.

It works with any simulator and any coding agent. Reviewers who did not produce
a result check it, selected claims are recomputed independently from retained
records, and the investigator approves the exact reviewed revision, its
intended use, and its limits before the manuscript uses it. The plugin supplies
its skills as `pse:<skill>` for Claude Code, Codex, Antigravity, and any agent or IDE reading
`SKILL.md` and `AGENTS.md`.

## Worked examples

- **Reusable packages (`tool`):**
  [Peng–Robinson derivative kernel](https://github.com/tannerpolley/agentic-pse/tree/main/pse-plugin/examples/eos-derivative-kernel)
  (self-contained Python/NumPy exact derivatives, boundary refusals, and
  work-count ceilings) and
  [`tannerpolley/epcsaft`](https://github.com/tannerpolley/epcsaft) (public
  electrolyte PC-SAFT package built with the `tool`-role workflow).
- **HDA recycle and optimization study (`analysis`):** solves a toluene
  hydrodealkylation recycle flowsheet in Pyomo with IPOPT, overturns a
  cooling-water local optimum using a certified global upper bound, and
  compares ideal VLE with PC-SAFT at 35 bar.
  [HDA recycle and optimization](https://github.com/tannerpolley/agentic-pse/tree/main/pse-plugin/examples/hda-recycle-optimization)
- **Heptane vapor-pressure study (`analysis`):** compares a published Antoine
  correlation against independent experimental measurements and illustrates
  independent review from retained records.
  [Heptane study](https://github.com/tannerpolley/agentic-pse/tree/main/pse-plugin/examples/heptane-vapor-pressure)
- **Binary flash pressure selection (`analysis`):** shows how a mass-basis
  product specification changes the selection between two flash pressures.
  [Flash pressure selection](https://github.com/tannerpolley/agentic-pse/tree/main/pse-plugin/examples/flash-pressure-selection)

An additional numerical-verification and manuscript example lives under
`pse-plugin/examples/heat-equation`.

## Install

### Claude Code

With Claude Code installed, run:

```bash
claude plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
claude plugin install pse@pse
```

### Codex

With Codex installed, run:

```bash
codex plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
codex plugin add pse@pse
```

### Antigravity

With the Antigravity CLI installed, run this from a clone of the repository:

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
agy plugin install agentic-pse/pse-plugin/plugin
```

### Any Agent / IDE (`SKILL.md` + `AGENTS.md`)

Clone the repository and run the root `install.py` helper (Python 3.11+
standard library only; `py install.py` on native Windows; `./install.sh`
forwards to it):

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
cd agentic-pse
python3 install.py --target ~/.local/share/agentic-pse
python3 install.py --list-packs
python3 install.py --layout flat --target ~/.claude/skills --packs core,idaes
```

The default `plugin` layout copies the whole plugin directory; use `--symlink`
to track a checkout directly, or point `--target` at a workspace skill
directory (such as `.cursor/skills/pse` or `.github/skills/pse`). The `flat`
layout writes one `pse-<skill>/` folder per selected skill plus `pse-shared/`
into a skills root; `--packs`, `--include-skills`, and `--exclude-skills` choose
the skills, and `core` is always installed.

### Feature packs

The 21 skills form six packs, owned by `packs.json`:

| Pack | Skills |
|---|---|
| `core` (always on) | `setup`, `diagnose`, `build`, `review`, `research` |
| `study` | `design`, `analyze`, `audit` |
| `figures` | `plot`, `flowsheet` |
| `sources` | `zotero`, `data`, `digitize` |
| `writing` | `write`, `prose`, `latex`, `quarto`, `beamer`, `touying`, `tikz` |
| `idaes` (suggested when detected) | `idaes` |

`pse:idaes` applies IDAES, PrOMMiS, WaterTAP, and PARETO conventions. Before an
upstream commit or pull request,
`python3 scripts/workflow/upstream_preflight.py --repo <checkout>` (add
`--staged` before a commit) checks the branch against the gates that repository
declares: test markers, license headers, local agent files, and the pull
request template.

The Claude Code and Codex marketplace commands load `pse-plugin/plugin/` from the repository-root
catalog. See the [Claude Code](references/hosts/claude.md),
[Codex](references/hosts/codex.md), [Antigravity](references/hosts/antigravity.md),
and [generic agent](references/hosts/generic.md) host references for local-checkout
installation, updates, and `AGENTS.md` wiring. The optional
[Stop hook](references/hosts/stop-hooks.md) requires separate opt-in; it is
unnecessary for a first run.

## Check your machine

Ask the agent to run this from the installed plugin root (the directory with
`skills/` and `scripts/`):

```bash
python3 scripts/workflow/check_readiness.py
```

In a source checkout, run it from `pse-plugin/plugin/`. It reports local tools,
missing capabilities, and the skills they enable. It installs nothing and
contacts no paid service. Readiness is reported across independent categories:

| Category | External tools | What you can do |
|---|---|---|
| Core | Git and Python ≥ 3.11 | Setup, planning, Design, Build, Analyze, Review, `check_prose.py`, `check_dataset.py`, `verify_citations.py`, and `submission_preflight.py` |
| Documents (Plain LaTeX) | Any of `lualatex`, `pdflatex`, `xelatex`, or `tectonic`; `latexmk`, `biber`/`bibtex`, and the LuaLaTeX + Biber house templates are reported separately | Compile LaTeX articles (`pse:latex`) and TikZ figures (`pse:tikz`) |
| Documents (Quarto / Beamer / ChemE) | Quarto, `beamer.cls`, `mhchem.sty`, LaTeX toolchain check | Render Quarto manuscripts (`pse:quarto`) and slide decks (`pse:beamer`) |
| Visuals & QA | `matplotlib`, `cv2`, PDF QA (`pymupdf-lite>=2.2,<3`, `numpy`), `pdffonts`, Typst 0.15 or newer (on `PATH` or the pinned copy) + Latin Modern OTF | Publication plots (`pse:plot`), plot digitization (`pse:digitize`), `latex_visual_qa.py`, process flowsheets (`pse:flowsheet`), and Typst presentations and posters (`pse:touying`) |
| Sources | `pse-zotero`; optional Mathpix credentials | Local Zotero source lineage, evidence search, and bibliography export; standalone `verify_citations.py` and `check_dataset.py` work without Zotero |
| Workflow automation (opt-in) | Snakemake | Optional step automation only when a repository uses a `Snakefile` or explicitly requests Snakemake |

Running a project's model also requires that project's scientific software.
The readiness report distinguishes an executable being present from a complete
rendering toolchain or a configured source library. A missing category leaves
independent work available. A flat install without `flowsheet` or `touying`
omits the symbol library, and the report says so.

## Your first five minutes

You do not need to memorize commands—describe your goal in plain English or
start with `/pse:setup` in Claude Code, `$pse:setup` in Codex, or
`skills/setup/SKILL.md` in any other host.

**Short `pse:setup` interview:** Setup detects the repository (remotes,
Python stack, PR template, documents, existing records) and asks two or three
questions: the footprint (`skills-only` writes nothing and is the
default recommendation for shared upstream repositories; `local` keeps records
out of Git; `committed` tracks them), the packs to enable, and, only when records are
written, the repository role (`analysis`, `tool`, or `hybrid`), workflow rigor,
and host instruction files. Defaults are no hooks, no source/data adoption, and
no Snakemake. After preview and approval, Setup writes `docs/pse/README.md`,
`docs/pse/CONTEXT.md`, and the managed protocol block in `AGENTS.md`.
Repositories set up with the earlier `docs/scientific/` directory keep
working. After a plugin update, ask your agent to refresh PSE setup to
preview and apply mechanical setup upgrades cleanly in one pass.

### `tool` vs. `analysis` workflows side by side

| Stage | Reusable package (`repository role: tool`) | Scientific study (`repository role: analysis`) |
|---|---|---|
| `pse:design` | Define governing equations, public validation boundary, typed refusals, derivative/invariant falsifiers, and work-count ceilings (Capability shape). | State the question, equations, domain, method, correctness checks, comparisons, and claim limits (Result shape). |
| `pse:build` | Implement the numerical kernel under one owner with exact derivatives and boundary validation. | Implement the agreed model, study scripts, and checks. |
| `pse:analyze` | Run multi-state verification sweeps and work-count checks when numerical evidence is needed. | Run the study, inspect balances/residuals/convergence, and keep **retained values** with provenance. |
| `pse:review` | Check derivatives, physical invariants, boundary refusals, and work-count ceilings (Capability lens). | Independently verify retained records, recompute selected claims, and bound claim limits (Result lens). |
| `pse:write` | Document equations, usage boundaries, or a methods paper when publishing. | Promote investigator-approved results into a manuscript ([Review and investigator promotion](references/workflow/operating-model.md#continuation-and-investigator-promotion)) and run the [story-spine read](references/workflow/manuscript-review.md#story-spine-read). |

**Quick feasibility probe (opt-in escape hatch):** when solver convergence,
equation-of-state behavior, or flowsheet initialization is uncertain, `pse:design`
allows one bounded exploratory probe before paying for a full study design.
Probe outputs are stamped exploratory and cannot be cited as confirmatory
evidence without full Design, Build, and Review.

### Standalone publishing and QA checks (zero Zotero required)

Run these directly from the plugin root on any manuscript or BibTeX file:

- `python3 scripts/sources/verify_citations.py references.bib --annotate` —
  zero-dependency verifier checking Crossref, DataCite, OpenAlex, and arXiv for
  title, author, year, and retraction signals (`--json` for a structured report).
- `python3 scripts/sources/check_dataset.py data/ [--strict]` — read-only,
  standard-library check of `dataset.toml` manifests and self-describing CSVs:
  units, basis, sources, censoring, and file hashes (`--init` prints a starter
  `dataset.toml`).
- `python3 scripts/visualize/submission_preflight.py paper.tex [--double-blind]` —
  pre-upload audit for archive size, `.bbl` presence, missing or
  case-mismatched includes, stray editorial/aux files, private comments,
  optional `--double-blind` leaks, and a stale bibliography snapshot when a
  Better BibTeX export is recorded or passed with `--bib-source`.
- `python3 scripts/workflow/check_prose.py --claims paper.tex` — checks banned
  terminology, glossary rules, reader-facing internal identifiers, numeric
  density, and, with `--claims`, paragraphs of at least 40 words that lack a
  number, citation, or equation/figure/table/section reference.
  An Editorial Health Summary opens the report when it finds repeated
  qualifiers, caveat endings, internal residue, or long raw supplement tables.
- `python3 scripts/visualize/latex_visual_qa.py paper.pdf --profile article --output-dir .qa` —
  checks text overlaps, page margins, embedded raster DPI, and grayscale contrast
  for the `article`, `beamer`, and `standalone` profiles.

The first session establishes the question and next action. Research and
design covers Setup, Research, Diagnose, and Design; Execute and deliver covers
Build, Analyze, and authorized Write and delivery. Independent `review` checks
scientific support, and `prose` checks writing quality. The
[workflow terminology](references/workflow/terminology.md) defines these terms.

## Process diagrams and visualization

`pse:flowsheet` includes a Typst chemical-engineering symbol library for
publication-grade BFDs and PFDs aligned with ISO 10628-1/2 and minimal
ANSI/ISA-5.1 primary regulatory control loops (`TIC`, `PIC`, `FIC`, `LIC`) tied
to a retained H&MB table. Full P&IDs, piping specifications, and safety
interlock diagrams are outside scope.

![Process engineering symbol gallery](assets/visualize/process-symbols/gallery.png)

*Built-in Typst chemical-engineering flowsheet symbol library in
`assets/visualize/process-symbols/`.*

## Prior art and credits

- Artur M. Schweidtmann's ChemE-as-Code combines agent skills, deterministic
  checks, and engineering sign-off for versioned plant design.
  [ChemE-as-Code](https://github.com/ChemE-as-Code/core), [arXiv:2611.07947](https://arxiv.org/abs/2611.07947)
- John Kitchin's Knowhow (MIT) provides skills for IDAES, optimization,
  scientific review, and writing. [Knowhow](https://github.com/jkitchin/knowhow)
- PrOMMiS PSE Skills covers building and diagnosing IDAES and WaterTAP
  flowsheets. [PrOMMiS PSE Skills](https://github.com/prommis/pse-skills)
- Ahuora agent plugins (MIT) expose flowsheet building and diagnosis through
  MCP. [Ahuora agent plugins](https://github.com/waikato-ahuora-smart-energy-systems/ahuora-agent-plugins)
- Writing-tell advisories draw on KalarisLabs' academic writing skill (MIT).
  [unslop-academic-writing](https://github.com/KalarisLabs/research-agent-skills/tree/28c7166/skills/unslop-academic-writing)

## Platform support

Validation and commands are tested on Linux in CI. macOS is supported (including
native Apple Silicon and Intel Typst builds for process flowsheets). On native
Windows, `install.py`, readiness and setup detection, `upstream_preflight.py`,
and the `build.py` figure builder (alongside `build.sh`) run, with a Windows CI
job; POSIX shell helpers (such as Quarto's `render.sh`) need Git Bash or WSL,
and the optional Stop hooks are POSIX-only (use WSL).

The [public source](https://github.com/tannerpolley/agentic-pse) identifies
payloads by source commit and content hash. Contributor checks live in the
parent `pse-plugin/README.md`.
