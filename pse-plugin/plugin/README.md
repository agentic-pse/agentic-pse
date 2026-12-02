# Agentic PSE

*Agentic coding for process systems engineering*

Agentic PSE helps investigators carry a research question through equations,
numerical work, checked results, and a manuscript. Its research-to-manuscript
handoff works with any simulator. Reviewers who did not produce the result
check it, selected claims are recomputed independently from retained records,
and the investigator approves the exact reviewed revision, its intended use,
and its limits before the manuscript uses it. The plugin supplies 19 skills
as `pse:<skill>` for Claude Code and Codex.

## Worked examples

- The **HDA recycle and optimization study** solves a toluene hydrodealkylation
  recycle flowsheet in Pyomo with Ipopt, overturns a cooling-water local
  optimum using a certified global upper bound, and compares ideal VLE with
  PC-SAFT at 35 bar.
  [HDA recycle and optimization](https://github.com/tannerpolley/agentic-pse/tree/main/pse-plugin/examples/hda-recycle-optimization)
- The **binary flash pressure-selection example** shows how a mass-basis product
  specification changes the choice between two flash pressures.
  [Flash pressure selection](https://github.com/tannerpolley/agentic-pse/tree/main/pse-plugin/examples/flash-pressure-selection)
- The **heptane vapor-pressure study** compares a thermodynamic model with
  experimental measurements and uses the retained comparison to illustrate
  the independent review step. [Heptane study](https://github.com/tannerpolley/agentic-pse/tree/main/pse-plugin/examples/heptane-vapor-pressure)

Additional numerical-verification and LaTeX-typesetting references remain under
`pse-plugin/examples/` (`heat-equation` and `quarto-chemical-engineering-showcase`).

## Install

With Claude Code installed, run:

```bash
claude plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
claude plugin install pse@pse
```

With Codex installed, run:

```bash
codex plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
codex plugin add pse@pse
```

Use a host version with plugin marketplace support and read access to the Git
address. These commands use the repository-root catalog and load
`pse-plugin/plugin/`. The [Claude Code](references/hosts/claude.md) and
[Codex](references/hosts/codex.md) references record the documentation checked,
local-checkout installation, updates, and optional hooks. Hooks require
separate opt-in; they are unnecessary for a first run.

## Check your machine

Ask the agent to run this from the installed plugin root (the directory with
`skills/` and `scripts/`):

```bash
python3 scripts/workflow/check_readiness.py
```

In a source checkout, run it from `pse-plugin/plugin/`. It reports tools,
missing capabilities, and the skills they enable. It installs nothing and
contacts no paid service. The three tiers are independent additions:

| Tier | External tools | What you can do |
|---|---|---|
| Core | Git and Python | Setup, research planning, Design, Build, Analyze, Review, and writing checks; running a model also needs that project's scientific software |
| Documents | Quarto; LuaLaTeX and `latexmk`; optional Snakemake | Render articles, slides, diagrams, and plots; Snakemake manages adopted calculation steps |
| Sources | `pse-zotero`; optional Mathpix credentials | Inspect and curate Zotero sources and scientific data; Mathpix transcribes PDFs when needed |

The readiness report distinguishes an executable being present from a complete
rendering toolchain or a configured source library. A missing tier leaves
independent work available.

## Your first five minutes

Open your project in the agent host and invoke `/pse:setup` in Claude Code or
`$pse:setup` in Codex. Setup inspects the repository, recommends `analysis`
(a study answering a question) or `tool` (reusable scientific software), and
asks one round of questions. It previews and writes two scientific records
and a managed protocol in `AGENTS.md`. Defaults are no hooks, no source/data
adoption, and no Snakemake.

Then start one bounded study:

1. `pse:design`: state the question, equations, method, a correctness check
   where code correctness is at stake, and the comparisons a result will be
   reported against, such as data uncertainty or a literature model. A limit
   fails a result only when its origin is named. Accept the complete plan
   before execution.
2. `pse:build`: implement the agreed calculation and its checks.
3. `pse:analyze`: run it and inspect balances, residuals, convergence, and
   failed cases. Keep **retained values**: saved numerical inputs and results
   with their origin, so later figures can be checked against them.
   Summarize the retained results and limitations in chat.
4. `pse:review`: independently check the retained evidence and the limits of
   the claim. Review also checks design readiness before Build.
5. `pse:write`: bring retained results into a manuscript through
   [Review and investigator promotion](references/workflow/operating-model.md#continuation-and-investigator-promotion).
   Use the [story-spine read](references/workflow/manuscript-review.md#story-spine-read)
   when revisions change the argument.

The first session establishes the question and next action.
[Workflow terminology](references/workflow/terminology.md)

Research and design covers Setup, Research, Diagnose, and Design.
Execute and deliver covers Build, Analyze, and authorized Write
and delivery.
Independent `review` checks scientific support; `prose` checks writing quality.
Direct execution is the default, with native host delegation for bounded
independent work when useful.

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

## Platform limits

The plugin's commands and validation are tested on Linux. macOS and Windows
have not been tested.

The [public source](https://github.com/tannerpolley/agentic-pse) identifies
payloads by source commit and content hash. Contributor checks live in the
parent `pse-plugin/README.md`.
