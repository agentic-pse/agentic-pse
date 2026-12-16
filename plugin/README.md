# Agentic PSE (`pse`)

*Core scientific workflow, numerical diagnosis, modeling, and independent review for process systems engineering*

Agentic PSE turns a coding agent into a disciplined process systems engineering
collaborator across reusable packages and scientific studies:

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
4. **Companion plugins (when installed):**
   [`pse-visualize`](https://github.com/agentic-pse/pse-visualize) adds figures,
   diagrams, flowsheets, LaTeX/Quarto/Beamer/Touying rendering, scientific
   writing, and prose inspection (`pse-visualize:<skill>` when installed);
   [`pse-sources`](https://github.com/agentic-pse/pse-sources) adds tool-agnostic
   citation verification, Zotero evidence and PDF transcription, and figure
   digitization (`pse-sources:<skill>` when installed).

It works with any simulator and any coding agent. Reviewers who did not produce
a result check it, selected claims are recomputed independently from retained
records, and the investigator approves the exact reviewed revision, its
intended use, and its limits before a deliverable uses it. Core supplies its
15 skills as `pse:<skill>` for Claude Code, Codex, Antigravity, and any agent or
IDE reading `SKILL.md` and `AGENTS.md`.

## Worked examples

- **Reusable packages (`tool`):**
  [Peng–Robinson derivative kernel](https://github.com/agentic-pse/agentic-pse/tree/main/examples/eos-derivative-kernel)
  (self-contained Python/NumPy exact derivatives, boundary refusals, and
  work-count ceilings) and
  [`tannerpolley/epcsaft`](https://github.com/tannerpolley/epcsaft) (public
  electrolyte PC-SAFT package built with the `tool`-role workflow).
- **HDA recycle and optimization study (`analysis`):** solves a toluene
  hydrodealkylation recycle flowsheet in Pyomo with IPOPT, overturns a
  cooling-water local optimum using a certified global upper bound, and
  compares ideal VLE with PC-SAFT at 35 bar.
  [HDA recycle and optimization](https://github.com/agentic-pse/agentic-pse/tree/main/examples/hda-recycle-optimization)
- **Heptane vapor-pressure study (`analysis`):** compares a published Antoine
  correlation against independent experimental measurements and illustrates
  independent review from retained records.
  [Heptane study](https://github.com/agentic-pse/agentic-pse/tree/main/examples/heptane-vapor-pressure)
- **Binary flash pressure selection (`analysis`):** shows how a mass-basis
  product specification changes the selection between two flash pressures.
  [Flash pressure selection](https://github.com/agentic-pse/agentic-pse/tree/main/examples/flash-pressure-selection)

An additional numerical-verification example lives under `examples/heat-equation`.

## Install

### Claude Code

```bash
claude plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
claude plugin install pse@pse
# Companion plugins from the same catalog (or add each repo's own marketplace):
# claude plugin install pse-visualize@pse
# claude plugin install pse-sources@pse
```

### Codex

```bash
codex plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
codex plugin add pse@pse
# Companion plugins from the same catalog (or add each repo's own marketplace):
# codex plugin add pse-visualize@pse
# codex plugin add pse-sources@pse
```

### Antigravity

```bash
git clone https://github.com/agentic-pse/agentic-pse.git
agy plugin install ./agentic-pse/plugin
```

### Any Agent / IDE (`SKILL.md` + `AGENTS.md`)

Clone the repository and run the root `install.py` helper (Python 3.11+
standard library only; `py install.py` on native Windows; `./install.sh`
forwards to it):

```bash
git clone https://github.com/agentic-pse/agentic-pse.git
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

The 15 core skills form three packs, owned by `packs.json`:

| Pack | Skills |
|---|---|
| `core` (always on) | `setup`, `diagnose`, `build`, `review`, `research` |
| `study` | `design`, `analyze`, `audit`, `data` |
| `idaes` (suggested when detected) | `idaes`, `idaes-diagnose`, `idaes-scale-init`, `idaes-properties`, `idaes-units-flowsheets`, `idaes-costing` |

### IDAES helpers

The [routing map](references/idaes/ecosystem-overview.md#skill-routing-map)
pairs each skill with its modeling references. Run the [helpers](scripts/idaes/)
with `--json` for structured findings. Live checks execute trusted model code
and need the model's Python environment.

| Helper | What it checks |
|---|---|
| `env_inventory.py` | Package versions, imports, and solver availability |
| `collect_idaes_diagnostics.py` | Active equations, variables, and structural issues |
| `audit_scaling.py` | Scaling conventions and model magnitudes |
| `verify_property_block.py` | Property callbacks and state blocks |
| `flowsheet_report.py` | Flowsheet convergence and stream results |
| `verify_costing_order.py` | Costing block construction order |

`pse:idaes` applies IDAES, PrOMMiS, WaterTAP, and PARETO conventions. Before an
upstream commit or pull request,
`python3 scripts/workflow/upstream_preflight.py --repo <checkout>` (add
`--staged` before a commit) checks the branch against the gates that repository
declares: test markers, license headers, local agent files, and the pull
request template.

The Claude Code and Codex marketplace commands load `plugin/` from the repository-root
catalog. See the [Claude Code](references/hosts/claude.md),
[Codex](references/hosts/codex.md), [Antigravity](references/hosts/antigravity.md),
and [generic agent](references/hosts/generic.md) host references for local-checkout
installation, updates, and `AGENTS.md` wiring. The optional
[Stop hook](references/hosts/stop-hooks.md) requires separate opt-in; it is
unnecessary for a first run.

## Check your machine

Run this from the installed plugin root (the directory with `skills/` and `scripts/`):

```bash
python3 scripts/workflow/check_readiness.py
```

In a source checkout, run it from `plugin/`. It reports core prerequisites,
optional workflow automation, and Stop-hook availability; companion plugins
(`pse-visualize` and `pse-sources`) report their own readiness when installed.

| Category | External tools | What you can do |
|---|---|---|
| Core | Git and Python ≥ 3.11 | All 15 [skills](#feature-packs), `check_prose.py`, `check_dataset.py`, and `check_analysis_authority.py` |
| Workflow automation (opt-in) | Snakemake | Optional step automation only when a repository uses a `Snakefile` or explicitly requests Snakemake |
| Stop hooks (opt-in) | POSIX shell + Python ≥ 3.11 | Optional Stop-time prose, setup-drift, and analysis-authority checks |

## Your first five minutes

Describe your goal in plain English or start with `/pse:setup` in Claude Code,
`$pse:setup` in Codex, or `skills/setup/SKILL.md` in any other host.

**Short `pse:setup` interview:** Setup detects the repository (remotes,
Python stack, PR template, documents, existing records) and asks two or three
questions: the footprint (`skills-only` writes nothing and is the
default recommendation for shared upstream repositories; `local` keeps records
out of Git; `committed` tracks them), the packs (and companion plugins when installed),
and, only when records are written, the repository role (`analysis`, `tool`, or
`hybrid`), workflow rigor, and host instruction files. After preview and approval,
Setup writes `docs/pse/README.md`, `docs/pse/CONTEXT.md`, and the managed
protocol block in `AGENTS.md`. Repositories with legacy `docs/scientific/` or
legacy `pse packs:` (`figures`, `sources`, `writing`) keep working and refresh
without drift loops.

### `tool` vs. `analysis` workflows side by side

| Stage | Reusable package (`repository role: tool`) | Scientific study (`repository role: analysis`) |
|---|---|---|
| `pse:design` | Define governing equations, public validation boundary, typed refusals, derivative/invariant falsifiers, and work-count ceilings (Capability shape). | State the question, equations, domain, method, correctness checks, comparisons, and claim limits (Result shape). |
| `pse:build` | Implement the numerical kernel under one owner with exact derivatives and boundary validation. | Implement the agreed model, study scripts, and checks. |
| `pse:analyze` | Run multi-state verification sweeps and work-count checks when numerical evidence is needed. | Run the study, inspect balances/residuals/convergence, and keep **retained values** with provenance. |
| `pse:review` | Check derivatives, physical invariants, boundary refusals, and work-count ceilings (Capability lens). | Independently verify retained records, recompute selected claims, and bound claim limits (Result lens). |
| Deliverables | Document equations and usage boundaries (or draft a methods paper via `pse-visualize:write` when installed). | Promote investigator-approved results ([Review and investigator promotion](references/workflow/operating-model.md#continuation-and-investigator-promotion)) and author deliverables (`pse-visualize:write` when installed). |

**Quick feasibility probe (opt-in escape hatch):** when solver convergence,
equation-of-state behavior, or flowsheet initialization is uncertain, `pse:design`
allows one bounded exploratory probe before paying for a full study design.

### Standalone checks (zero external services required)

Run these directly from the plugin root:

- `python3 scripts/workflow/check_dataset.py data/ [--strict]` — read-only,
  standard-library check of `dataset.toml` files and self-describing CSVs:
  units, basis, sources, censoring, and file hashes (`--init` prints a starter
  `dataset.toml`).
- `python3 scripts/workflow/check_analysis_authority.py validate` — validates
  `analyses/authority.json` reportable result files and Git fingerprints.
- `python3 kit/check_prose.py --claims paper.tex` — checks banned
  terminology, glossary rules, reader-facing internal identifiers, numeric
  density, and, with `--claims`, unanchored prose paragraphs.

The [workflow terminology](references/workflow/terminology.md) and
[cross-plugin shared agreement](kit/CONTRACT.md) define shared terms and records.

## Prior art and credits

- Artur M. Schweidtmann's ChemE-as-Code combines agent skills, deterministic
  checks, and engineering sign-off for versioned plant design.
  [ChemE-as-Code](https://github.com/ChemE-as-Code/core), [arXiv:2611.07947](https://arxiv.org/abs/2611.07947)
- John Kitchin's Knowhow (MIT) provides skills for IDAES, optimization,
  scientific review, and writing. [Knowhow](https://github.com/jkitchin/knowhow)
- [PrOMMiS PSE Skills](https://github.com/prommis/pse-skills), when installed,
  supports interactive IDAES and WaterTAP flowsheet construction and diagnosis.
- Ahuora agent plugins (MIT) expose flowsheet building and diagnosis through
  MCP. [Ahuora agent plugins](https://github.com/waikato-ahuora-smart-energy-systems/ahuora-agent-plugins)
- Writing-tell advisories draw on KalarisLabs' academic writing skill (MIT).
  [unslop-academic-writing](https://github.com/KalarisLabs/research-agent-skills/tree/28c7166/skills/unslop-academic-writing)

## Platform support

Validation and commands are tested on Linux in CI. macOS is supported. On native
Windows, `install.py`, readiness and setup detection, `check_dataset.py`,
`check_analysis_authority.py`, and `upstream_preflight.py` run natively with a
Windows CI job; the optional Stop hooks are POSIX-only (use WSL).

The [public source](https://github.com/agentic-pse/agentic-pse) identifies
payloads by source commit and content hash; public evaluation methodology lives
in [`agentic-pse/benchmarks`](https://github.com/agentic-pse/benchmarks).
Contributor checks live in `docs/CONTRIBUTING.md`.
