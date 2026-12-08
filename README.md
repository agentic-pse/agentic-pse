# Agentic PSE

*Full-stack, provider- and model-agnostic agentic coding for process systems engineering*

[![Validate PSE plugin](https://github.com/tannerpolley/agentic-pse/actions/workflows/validate.yml/badge.svg)](https://github.com/tannerpolley/agentic-pse/actions/workflows/validate.yml)

**Agentic PSE** turns any coding agent into a disciplined process systems
engineering collaborator across the full computational stack—from reusable
thermodynamic and solver packages to equation-oriented flowsheets, parameter
estimation, techno-economic analysis, and submission-ready manuscripts.

It works with **any simulator or numerical stack** (Pyomo, IDAES, IPOPT,
CasADi, Aspen, custom Python/C++/Rust/Julia solvers) and **any coding agent or
model** (Claude Code, Codex, Antigravity, Cursor, OpenCode,
Windsurf, GitHub Copilot, or any host reading `SKILL.md` and `AGENTS.md`).

![HDA recycle optimization and VLE comparison](pse-plugin/examples/hda-recycle-optimization/analyses/hda-recycle-optimization/figures/hda-optimization-and-vle.png)

*From the worked [HDA recycle optimization study](pse-plugin/examples/hda-recycle-optimization/):
solving a toluene hydrodealkylation recycle flowsheet in Pyomo with IPOPT,
overturning a cooling-water local optimum with a certified global upper bound,
and comparing ideal VLE against PC-SAFT at 35 bar.*

## The 4-layer PSE stack

1. **Thermodynamic & solver packages (`repository role: tool`):** exact first
   and second derivatives and Hessians, CAPE-OPEN Thermo v1.1 interface
   principles, single-boundary input validation, typed outcomes (`ok`,
   `refused`, `unavailable`, `not_requested`), and deterministic work-count
   gates.
2. **Thermodynamics, speciation & parameter estimation:** Michelsen tangent
   plane distance (TPD) phase stability, Gibbs–Duhem and NIST TDE / DIPPR 801
   data consistency, GUM (`JCGM 100:2008`) uncertainty weighting, observation
   quarantine, and held-out experimental series validation.
3. **Equation-oriented optimization, flowsheets & TEA:** Pyomo, IDAES, and
   IPOPT structural and conditioning diagnostics (`DiagnosticsToolbox`,
   `SVDToolbox`, `derivative_test`), certified global bounds alongside local
   incumbents, and AACE RP 18R-97 / DOE/NETL QGESS techno-economic analysis.
4. **Manuscripts, figures & peer review:** standalone `verify_citations.py`
   (Crossref, DataCite, OpenAlex, and arXiv with Crossref/OpenAlex Retraction
   Watch–indexed retraction checks), `check_prose.py` (`--claims`),
   `latex_visual_qa.py`, `submission_preflight.py`, structured referee
   rebuttals, and ISO 10628 BFDs/PFDs.

## First 5 minutes

You do not need to memorize commands—install once and describe your task in
plain English. Your agent loads the matching `pse:<skill>` automatically, runs
`pse:setup` with a short interview on new repositories, and supports
`pse:setup` refresh mode to upgrade existing repositories after plugin updates.
Setup keeps project records in `docs/pse/`; on shared or upstream repositories
it recommends the `skills-only` footprint, which writes nothing.

The 20 skills are grouped into six feature packs:

| Pack | Skills |
|---|---|
| `core` (always on) | `setup`, `diagnose`, `build`, `review`, `research` |
| `study` | `design`, `analyze`, `audit` |
| `figures` | `plot`, `flowsheet` |
| `sources` | `zotero`, `data`, `digitize` |
| `writing` | `write`, `prose`, `latex`, `quarto`, `beamer`, `tikz` |
| `idaes` (suggested when detected) | `idaes`: IDAES, PrOMMiS, WaterTAP, and PARETO conventions, with [`upstream_preflight.py`](pse-plugin/plugin/scripts/workflow/upstream_preflight.py) checking a branch against the upstream repository's own pull request gates |

### Start by task

| Your goal | Repo role | Describe this to your coding agent |
|---|---|---|
| Verify EoS derivatives & work counts | `tool` | *"Check analytical derivatives, Gibbs–Duhem consistency, and Newton iteration counts in my equation-of-state kernel against central finite differences."* |
| Fit thermodynamic VLE data | `analysis` | *"Fit binary interaction parameters to this VLE dataset with GUM uncertainty weights, check Gibbs–Duhem consistency, and evaluate on held-out isotherms."* |
| Debug a Pyomo/IPOPT flowsheet solve | `analysis` / `tool` | *"Diagnose why this Pyomo/IPOPT recycle flowsheet stalls in restoration: check structural singularity, Jacobian scaling, active bounds, and external derivatives."* |
| Verify citations & run pre-submission checks | `analysis` | *"Verify every entry in `references.bib`, run `--claims` prose checks, check PDF layout/DPI/contrast, and run submission preflight before journal upload."* |
| Draw an ISO 10628 PFD from a stream table | `analysis` | *"Generate a publication-grade ISO 10628 PFD with minimal ISA-5.1 primary control loops from my converged H&MB stream table."* |

### Install

All hosts share the exact same skills (`pse:<skill>`), references,
templates, and Python checks. Choose the path for your agent:

#### Claude Code

```bash
claude plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
claude plugin install pse@pse
```

See the [Claude Code host guide](pse-plugin/plugin/references/hosts/claude.md)
for local checkouts, `CLAUDE.md` imports, and optional hooks.

#### Codex

```bash
codex plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
codex plugin add pse@pse
```

See the [Codex host guide](pse-plugin/plugin/references/hosts/codex.md) for
local checkouts, updates, and optional hooks.

#### Antigravity

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
agy plugin install agentic-pse/pse-plugin/plugin
```

See the [Antigravity host guide](pse-plugin/plugin/references/hosts/antigravity.md)
for workspace installs, `AGENTS.md` rules, updates, and the optional hook.

#### Any Agent / IDE (`SKILL.md` + `AGENTS.md`)

Clone the repository and run `install.py`. The default `plugin` layout copies
or symlinks the complete `pse-plugin/plugin/` directory; the `flat` layout
writes one `pse-<skill>/` folder per selected skill plus `pse-shared/`, for
hosts that read skills one folder deep:

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
cd agentic-pse
python3 install.py --target ~/.local/share/agentic-pse
# Or symlink into a workspace (Cursor, OpenCode, Windsurf, Copilot):
# python3 install.py --symlink --target /path/to/project/.cursor/skills/pse
# Or install selected packs, adding or dropping single skills:
# python3 install.py --layout flat --target ~/.claude/skills --packs core,idaes \
#   --include-skills plot --exclude-skills research
```

`install.py` needs only Python 3.11 or newer and its standard library (no `uv`,
`pse-zotero`, Snakemake, or host CLI) and runs natively on Windows
(`py install.py`); `./install.sh` forwards to it. See the
[generic agent and IDE guide](pse-plugin/plugin/references/hosts/generic.md)
for wiring `AGENTS.md` and invoking skills in any host.

#### Let your coding agent install and verify it for you

Paste this prompt into Claude Code, Codex, Antigravity, Cursor, or any terminal agent:

> Install Agentic PSE from `https://github.com/tannerpolley/agentic-pse.git`
> using the method for this host (or `python3 install.py --target ~/.local/share/agentic-pse`),
> run `python3 <installed-plugin-root>/scripts/workflow/check_readiness.py`, and
> tell me which capabilities are ready. Do not install extra system packages or
> enable hooks without asking.

## Aligned engineering standards

| Domain | Standards & conventions | How Agentic PSE applies them |
|---|---|---|
| Property packages & solver kernels | **CAPE-OPEN Thermo v1.1** | Decoupled material state vs. evaluator, explicit SI/basis/reference-state boundaries, exact analytical derivatives, pre-solve `Validate()` boundary refusals |
| Thermophysical data & uncertainty | **IUPAC/NIST ThermoML**, **JCGM 100:2008 (GUM)**, **NIST TDE & DIPPR 801** | Standard vs. expanded ($U = ku$) uncertainty conversion, pure-endpoint ($F_{\mathrm{pure}}$) and cross-property consistency, quality tiers, mandatory $T_{\min}/T_{\max}$ bounds |
| Verification & validation | **ASME V&V 10 & V&V 20** | Separation of code verification, solution verification (including GCI for discretized PDEs/DAEs), and validation uncertainty budget $u_{\mathrm{val}} = \sqrt{u_{\mathrm{num}}^2 + u_{\mathrm{input}}^2 + u_D^2}$ |
| Equation-oriented optimization | **IDAES / Pyomo / IPOPT EO QA conventions** | Pre-solve structural singularity (`DiagnosticsToolbox`), `SVDToolbox` scaling, `derivative_test` for external callbacks, active-bound and dual audits |
| Process diagrams | **ISO 10628-1/2**, **ANSI/ISA-5.1-2024**, **DEXPI** | Left-to-right BFDs/PFDs, numbered streams tied one-to-one to a retained H&MB table, primary regulatory control loops (`TIC`, `PIC`, `FIC`, `LIC`), data-centric separation of simulation data from drawing layout |
| Techno-economic analysis | **AACE RP 18R-97 (2020)**, **DOE/NETL QGESS** (`NETL-PUB-22580` / `DOE-NETL-2024/4856`) | Estimate Classes 1–5 with asymmetric accuracy bands separate from contingency; five-tier capital ladder (`BEC → EPCC → TPC → TOC → TASC`) |

**Scope boundary:** Agentic PSE aligns with the principles and conventions of
these standards; it does not implement binary COM/COBIA middleware, full
P&IDs or DEXPI XML exports, or claim third-party standard certification.

## Worked examples

### Reusable solver & property packages (`repository role: tool`)

- **[Peng–Robinson derivative kernel](pse-plugin/examples/eos-derivative-kernel/)**:
  self-contained Python/NumPy `tool`-role package demonstrating single-boundary
  input validation, typed outcomes, minimum-Gibbs compressibility root
  selection, exact analytical derivatives of $P$ and $\ln \phi_i$, and
  deterministic work-count ceilings.
- **[`tannerpolley/epcsaft`](https://github.com/tannerpolley/epcsaft)**:
  public electrolyte PC-SAFT package developed with the Agentic PSE `tool`-role
  workflow for exact thermodynamic derivatives and phase-equilibrium solvers.

### Scientific studies & publications (`repository role: analysis`)

- **[HDA recycle optimization](pse-plugin/examples/hda-recycle-optimization/)**:
  toluene hydrodealkylation recycle flowsheet in Pyomo with IPOPT, overturning
  a cooling-water local optimum via a certified global upper bound and
  comparing ideal VLE against PC-SAFT at 35 bar.
- **[Heptane vapor-pressure study](pse-plugin/examples/heptane-vapor-pressure/)**:
  compares a published Antoine correlation against independent experimental
  measurements with full provenance and independent review from retained records.
- **[Binary flash pressure selection](pse-plugin/examples/flash-pressure-selection/)**:
  shows how a mass-basis product specification changes the selection between
  two flash pressures.
- **[Heat-equation verification](pse-plugin/examples/heat-equation/)**:
  separates code verification, refinement order, stability, and monotonicity
  for FTCS and Crank-Nicolson on a single heat-equation mode.

## Process diagrams & visualization

Agentic PSE ships a Typst chemical-engineering symbol library (`pse:flowsheet`)
for publication-grade BFDs and PFDs aligned with ISO 10628-1/2 and minimal
ANSI/ISA-5.1 primary regulatory control loops (excluding full P&IDs, piping
specifications, and safety interlock diagrams), alongside Matplotlib
(`pse:plot`), TikZ (`pse:tikz`), LaTeX (`pse:latex`), Quarto (`pse:quarto`),
and Beamer (`pse:beamer`) skills with automated visual QA.

![Process engineering symbol gallery](pse-plugin/plugin/assets/visualize/process-symbols/gallery.png)

*Built-in Typst chemical-engineering flowsheet symbol library included in
`pse-plugin/plugin/assets/visualize/process-symbols/`.*

## Optional companion & workflow automation

- **[`pse-zotero/`](pse-zotero/README.md)** is an **optional companion** for
  investigators who want local Zotero citation lineage and structured data
  extraction alongside PSE. The core `pse` plugin—including standalone BibTeX
  verification via `verify_citations.py`—works without installing or
  configuring `pse-zotero/`.
- **Snakemake** is strictly **opt-in**: `pse:setup` leaves Snakemake
  unmentioned and unconfigured unless a repository already contains a
  `Snakefile` or the user explicitly requests it.

## Platform support

- **Linux:** tested on every push and pull request in CI (`validate.yml`).
- **macOS:** supported, including native Apple Silicon and Intel Typst
  `v0.15.1` builds for process flowsheets.
- **Windows:** `install.py`, readiness and setup detection,
  `upstream_preflight.py`, and the `build.py` figure builder run natively, with
  a Windows CI job; POSIX shell helpers (such as Quarto's `render.sh`) need Git
  Bash or WSL, and the optional Stop hooks are POSIX-only (use WSL).

## Documentation

- [Install and use the Agentic PSE plugin](pse-plugin/plugin/README.md)
- [Architecture and design decisions](pse-plugin/docs/ARCHITECTURE.md)
- [Plugin contributor guide](pse-plugin/README.md)
- [Prior art and credits](pse-plugin/plugin/README.md#prior-art-and-credits)
- [Optional PSE Zotero companion](pse-zotero/README.md)
