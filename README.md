# Agentic PSE

*Full-stack, provider- and model-agnostic agentic coding for process systems engineering*

[![Validate PSE plugin](https://github.com/agentic-pse/agentic-pse/actions/workflows/validate.yml/badge.svg)](https://github.com/agentic-pse/agentic-pse/actions/workflows/validate.yml)

**Agentic PSE** turns any coding agent into a disciplined process systems
engineering collaborator across the full computational stack—from reusable
thermodynamic and solver packages to equation-oriented flowsheets, parameter
estimation, techno-economic analysis, and submission-ready manuscripts.

It works with **any simulator or numerical stack** (Pyomo, IDAES, IPOPT,
CasADi, Aspen, custom Python/C++/Rust/Julia solvers) and **any coding agent or
model** (Claude Code, Codex, Antigravity, Cursor, OpenCode,
Windsurf, GitHub Copilot, or any host reading `SKILL.md` and `AGENTS.md`).

![HDA recycle optimization and VLE comparison](examples/hda-recycle-optimization/analyses/hda-recycle-optimization/figures/hda-optimization-and-vle.png)

*From the worked [HDA recycle optimization study](examples/hda-recycle-optimization/):
solving a toluene hydrodealkylation recycle flowsheet in Pyomo with IPOPT,
overturning a cooling-water local optimum with a certified global upper bound,
and comparing ideal VLE against PC-SAFT at 35 bar.*

## Modular plugin family

The Agentic PSE organization splits into three self-contained plugins sharing
one hash-locked `plugin/kit/` contract:

- **`pse` (`agentic-pse`, this repository):** 10 core workflow, numerical,
  dataset, audit, and IDAES skills (`setup`, `research`, `diagnose`, `design`,
  `build`, `analyze`, `review`, `audit`, `idaes`, `data`), arranged into three
  feature packs (`core`, `study`, `idaes`).
- **`pse-visualize` (`pse-visualize:<skill>` when installed):** 9 visualization,
  document, slide/poster, writing, and prose-inspection skills (`plot`, `tikz`,
  `flowsheet`, `latex`, `quarto`, `beamer`, `touying`, `write`, `prose`).
- **`pse-sources` (`pse-sources:<skill>` when installed):** 3 source and
  bibliography skills (`cite`, `zotero`, `digitize`) plus the optional
  `pse-zotero` companion.

### Core feature packs

| Pack | Skills |
|---|---|
| `core` (always on) | `setup`, `diagnose`, `build`, `review`, `research` |
| `study` | `design`, `analyze`, `audit`, `data` |
| `idaes` (suggested when detected) | `idaes`: IDAES, PrOMMiS, WaterTAP, and PARETO conventions, with [`upstream_preflight.py`](plugin/scripts/workflow/upstream_preflight.py) |

### Install

All hosts share the exact same skills (`pse:<skill>`), references,
templates, and Python checks. Choose the path for your agent:

#### Claude Code

```bash
claude plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
claude plugin install pse@pse
```

See the [Claude Code host guide](plugin/references/hosts/claude.md)
for local checkouts, `CLAUDE.md` imports, and optional hooks.

#### Codex

```bash
codex plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
codex plugin add pse@pse
```

See the [Codex host guide](plugin/references/hosts/codex.md) for
local checkouts, updates, and optional hooks.

#### Antigravity

```bash
git clone https://github.com/agentic-pse/agentic-pse.git
agy plugin install ./agentic-pse/plugin
```

See the [Antigravity host guide](plugin/references/hosts/antigravity.md)
for workspace installs, `AGENTS.md` rules, updates, and the optional hook.

#### Any Agent / IDE (`SKILL.md` + `AGENTS.md`)

```bash
git clone https://github.com/agentic-pse/agentic-pse.git
cd agentic-pse
python3 install.py --target ~/.local/share/agentic-pse
# Or install selected packs in flat layout:
# python3 install.py --layout flat --target ~/.claude/skills --packs core,study,idaes
```

`install.py` needs only Python 3.11 or newer and its standard library and runs
natively on Windows (`py install.py`); `./install.sh` forwards to it. See the
[generic agent and IDE guide](plugin/references/hosts/generic.md)
for wiring `AGENTS.md` and invoking skills in any host.

## Aligned engineering standards

| Domain | Standards & conventions | How Agentic PSE applies them |
|---|---|---|
| Property packages & solver kernels | **CAPE-OPEN Thermo v1.1** | Decoupled material state vs. evaluator, explicit SI/basis/reference-state boundaries, exact analytical derivatives, pre-solve `Validate()` boundary refusals |
| Thermophysical data & uncertainty | **IUPAC/NIST ThermoML**, **JCGM 100:2008 (GUM)**, **NIST TDE & DIPPR 801** | Standard vs. expanded ($U = ku$) uncertainty conversion, pure-endpoint ($F_{\mathrm{pure}}$) and cross-property consistency, quality tiers, mandatory $T_{\min}/T_{\max}$ bounds |
| Verification & validation | **ASME V&V 10 & V&V 20** | Separation of code verification, solution verification (including GCI for discretized PDEs/DAEs), and validation uncertainty budget $u_{\mathrm{val}} = \sqrt{u_{\mathrm{num}}^2 + u_{\mathrm{input}}^2 + u_D^2}$ |
| Equation-oriented optimization | **IDAES / Pyomo / IPOPT EO QA conventions** | Pre-solve structural singularity (`DiagnosticsToolbox`), `SVDToolbox` scaling, `derivative_test` for external callbacks, active-bound and dual audits |
| Techno-economic analysis | **AACE RP 18R-97 (2020)**, **DOE/NETL QGESS** (`NETL-PUB-22580` / `DOE-NETL-2024/4856`) | Estimate Classes 1–5 with asymmetric accuracy bands separate from contingency; five-tier capital ladder (`BEC → EPCC → TPC → TOC → TASC`) |

## Worked examples

- **[Peng–Robinson derivative kernel](examples/eos-derivative-kernel/)** (`tool`)
- **[`tannerpolley/epcsaft`](https://github.com/tannerpolley/epcsaft)** (`tool`)
- **[HDA recycle optimization](examples/hda-recycle-optimization/)** (`analysis`)
- **[Heptane vapor-pressure study](examples/heptane-vapor-pressure/)** (`analysis`)
- **[Binary flash pressure selection](examples/flash-pressure-selection/)** (`analysis`)
- **[Heat-equation verification](examples/heat-equation/)** (`analysis`)

## Documentation

- [Install and use the Agentic PSE plugin](plugin/README.md)
- [Architecture and design decisions](docs/ARCHITECTURE.md)
- [Plugin contributor guide](docs/CONTRIBUTING.md)
- [Prior art and credits](plugin/README.md#prior-art-and-credits)
