# Agentic PSE

*Provider- and model-agnostic agentic coding for process systems engineering*

[![Validate PSE plugin](https://github.com/tannerpolley/agentic-pse/actions/workflows/validate.yml/badge.svg)](https://github.com/tannerpolley/agentic-pse/actions/workflows/validate.yml)

**Agentic PSE** turns a general coding agent into a disciplined computational
engineering collaborator. Instead of stopping at "the solver converged" or
generating disconnected plots, it carries a research question through stated
equations, result-first numerical checks, retained calculation records,
independent review and recomputation, publication-grade process diagrams, and
an investigator-approved manuscript.

It works with **any simulator** (Pyomo, IDAES, Aspen, CasADi, custom PDE/ODE
solvers) and **any coding agent or model** (Claude Code, Codex, Cursor, Gemini
CLI / Antigravity, OpenCode, Windsurf, GitHub Copilot, or any host reading
`SKILL.md` and `AGENTS.md`).

![HDA recycle optimization and VLE comparison](pse-plugin/examples/hda-recycle-optimization/analyses/hda-recycle-optimization/figures/hda-optimization-and-vle.png)

*From the worked [HDA recycle optimization study](pse-plugin/examples/hda-recycle-optimization/):
overturning a local cooling-water optimum with a certified global upper bound
and comparing ideal VLE against PC-SAFT at 35 bar.*

![Process engineering symbol gallery](pse-plugin/plugin/assets/visualize/process-symbols/gallery.png)

*Built-in Typst chemical-engineering flowsheet symbol library included in
`pse-plugin/plugin/assets/visualize/process-symbols/`.*

## Install

All hosts share the exact same 19 skills (`pse:<skill>`), references, templates,
and Python checks. Choose the route for your agent:

### Claude Code

```bash
claude plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
claude plugin install pse@pse
```

See the [Claude Code host guide](pse-plugin/plugin/references/hosts/claude.md)
for local checkouts, `CLAUDE.md` imports, and optional hooks.

### Codex

```bash
codex plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
codex plugin add pse@pse
```

See the [Codex host guide](pse-plugin/plugin/references/hosts/codex.md) for
local checkouts, updates, and optional hooks.

### Any Agent / IDE (`SKILL.md` + `AGENTS.md`)

Clone the repository and install the complete `pse-plugin/plugin/` directory
(copy or symlink) into your agent's skill directory or a shared local folder:

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
cd agentic-pse
./install.sh --target ~/.local/share/agentic-pse
# Or symlink into a workspace (Cursor, Gemini CLI / Antigravity, OpenCode, Windsurf, Copilot):
# ./install.sh --symlink --target /path/to/project/.cursor/skills/pse
```

`install.sh` requires only standard Bash and `tar` (no `uv`, Python,
`pse-zotero`, or host CLI required). See the
[generic agent and IDE guide](pse-plugin/plugin/references/hosts/generic.md)
for wiring `AGENTS.md` and invoking skills in any host.

## Worked examples

- **[HDA recycle and optimization study](pse-plugin/examples/hda-recycle-optimization/)**:
  solves a toluene hydrodealkylation recycle flowsheet in Pyomo with Ipopt,
  overturns a cooling-water local optimum using a certified global upper bound,
  and compares ideal VLE with PC-SAFT at 35 bar.
- **[Binary flash pressure selection](pse-plugin/examples/flash-pressure-selection/)**:
  shows how a mass-basis product specification changes the choice between two
  flash pressures.
- **[Heptane vapor-pressure study](pse-plugin/examples/heptane-vapor-pressure/)**:
  compares a thermodynamic model with experimental measurements and illustrates
  independent review from retained records.

Secondary numerical-verification and typesetting examples remain under
`pse-plugin/examples/` ([`heat-equation`](pse-plugin/examples/heat-equation/)
and [`quarto-chemical-engineering-showcase`](pse-plugin/examples/quarto-chemical-engineering-showcase/)).

## Optional companion: `pse-zotero/`

[`pse-zotero/`](pse-zotero/README.md) is an **optional** source-linked research
and scientific data companion for investigators who want local Zotero citation
lineage and structured extraction alongside PSE. The core `pse` plugin works
standalone without installing or configuring `pse-zotero/`.

## Platform support

- **Linux:** tested on every push and pull request in CI (`validate.yml`).
- **macOS:** supported, including native Apple Silicon and Intel Typst
  `v0.15.1` builds for process flowsheets and portable `install.sh`.
- **Windows:** supported via WSL.

## Documentation

- [Install and use the Agentic PSE plugin](pse-plugin/plugin/README.md)
- [Architecture and design decisions](pse-plugin/docs/ARCHITECTURE.md)
- [Plugin contributor guide](pse-plugin/README.md)
- [Prior art and credits](pse-plugin/plugin/README.md#prior-art-and-credits)
- [Optional PSE Zotero companion](pse-zotero/README.md)
