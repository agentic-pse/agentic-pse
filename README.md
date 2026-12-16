# Agentic PSE

*Full-stack, provider- and model-agnostic agentic coding for process systems engineering*

[![Validate PSE plugin](https://github.com/agentic-pse/agentic-pse/actions/workflows/validate.yml/badge.svg)](https://github.com/agentic-pse/agentic-pse/actions/workflows/validate.yml)

**Agentic PSE** turns any coding agent into a disciplined process systems
engineering collaborator across the computational stack—from reusable
thermodynamic and solver packages to equation-oriented flowsheets, parameter
estimation, numerical diagnosis, techno-economic analysis, and independent
scientific review.

It works with **any simulator or numerical stack** (Pyomo, IDAES, IPOPT,
CasADi, Aspen, custom Python/C++/Rust/Julia solvers) and **any coding agent or
model** (Claude Code, Codex, Antigravity, Cursor, OpenCode,
Windsurf, GitHub Copilot, or any host reading `SKILL.md` and `AGENTS.md`).

![HDA recycle optimization and VLE comparison](examples/hda-recycle-optimization/analyses/hda-recycle-optimization/figures/hda-optimization-and-vle.png)

*From the worked [HDA recycle optimization study](examples/hda-recycle-optimization/):
solving a toluene hydrodealkylation recycle flowsheet in Pyomo with IPOPT,
overturning a cooling-water local optimum with a certified global upper bound,
and comparing ideal VLE against PC-SAFT at 35 bar.*

## Modular organization architecture

The `agentic-pse` GitHub organization separates core scientific modeling from
visualization/manuscripts, bibliographic/extraction tools, and public benchmark
methodology across four public repositories:

- **[`pse` (`agentic-pse/agentic-pse`, this repository)](https://github.com/agentic-pse/agentic-pse):**
  15 skills arranged into three feature packs
  (`core`, `study`, `idaes`), canonical shared `plugin/kit/`, and the unified
  `pse` marketplace catalog.
- **[`pse-visualize` (`agentic-pse/pse-visualize`)](https://github.com/agentic-pse/pse-visualize):**
  9 engineering visualization, ISO 10628 flowsheet, LaTeX/Quarto/Beamer/Touying
  document and slide, scientific writing, and prose-inspection skills (`plot`,
  `tikz`, `flowsheet`, `latex`, `quarto`, `beamer`, `touying`, `write`, `prose`),
  invoked as `pse-visualize:<skill>` when installed.
- **[`pse-sources` (`agentic-pse/pse-sources`)](https://github.com/agentic-pse/pse-sources):**
  3 bibliographic verification, Zotero evidence, and calibrated
  figure-digitization skills (`cite`, `zotero`, `digitize`), invoked as
  `pse-sources:<skill>` when installed, plus the `pse-zotero` Python package.
- **[`benchmarks` (`agentic-pse/benchmarks`)](https://github.com/agentic-pse/benchmarks):**
  public evaluation methodology and redacted aggregate leaderboards keyed by
  plugin source commit and payload tree hash.

All three plugins share one hash-locked `plugin/kit/` agreement and remain
self-contained at runtime with zero required cross-plugin dependencies.

### Core feature packs

| Pack | Skills (`pse:<skill>`) |
|---|---|
| `core` (always on) | `setup`, `diagnose`, `build`, `review`, `research` |
| `study` | `design`, `analyze`, `audit`, `data` |
| `idaes` (suggested when detected) | `idaes`, `idaes-diagnose`, `idaes-scale-init`, `idaes-properties`, `idaes-units-flowsheets`, `idaes-costing` |

Start with [`pse:idaes`](plugin/references/idaes/ecosystem-overview.md#skill-routing-map)
for IDAES, PrOMMiS, WaterTAP, and PARETO. The [helper guide](plugin/README.md#idaes-helpers)
covers model checks and [upstream preflight](plugin/scripts/workflow/upstream_preflight.py).

### Install

All hosts share the exact same core skills (`pse:<skill>`), references,
templates, and Python checks. The root `.claude-plugin/marketplace.json` catalog
serves `pse` locally from `./plugin` and includes `git-subdir` entries for
`pse-visualize` and `pse-sources` (each companion repository also ships its own
standalone root catalog). Choose the path for your agent:

#### Claude Code

```bash
claude plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
claude plugin install pse@pse
# Companion plugins from the same catalog (or add each repo's own marketplace):
# claude plugin install pse-visualize@pse
# claude plugin install pse-sources@pse
```

See the [Claude Code host guide](plugin/references/hosts/claude.md)
for local checkouts, `CLAUDE.md` imports, and optional hooks.

#### Codex

```bash
codex plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
codex plugin add pse@pse
# Companion plugins from the same catalog (or add each repo's own marketplace):
# codex plugin add pse-visualize@pse
# codex plugin add pse-sources@pse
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

- **[IDAES convergence rescue](examples/idaes-convergence-rescue/)** (`analysis`) — five-stage IDAES 2.13 recycle-flash rescue (`S0`–`S4`) exercising `collect_idaes_diagnostics.py`, `audit_scaling.py`, and `flowsheet_report.py`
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
