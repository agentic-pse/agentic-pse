# Agentic PSE

*Full-stack agentic coding for process systems engineering*

See the [public README](plugin/README.md) for installation, the 4-layer PSE
stack, worked `tool` and `analysis` examples (`eos-derivative-kernel`,
`hda-recycle-optimization`, `heptane-vapor-pressure`,
`flash-pressure-selection`), standalone publishing tools, and prior art and
credits.

This directory is the source for the single `pse` plugin. The installable
payload lives in [`plugin/`](plugin/); contributor checks and setup commands
live in [`scripts/`](scripts/); the plugin architecture overview lives in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Repository-only examples, tests,
and archived material stay outside the payload; private evaluation harnesses
outside this repository own live model-backed workflow and routing evaluation.

## Where to work

- Scientific workflow, source, and rendering skills: [`plugin/skills/`](plugin/skills/)
- Shared doctrine, engineering-standards alignment, and host references:
  [`plugin/references/`](plugin/references/)
- Role-aware project templates (`CONTEXT.md` for `analysis`, `CONTEXT-tool.md`
  for `tool`) and Typst/LaTeX/Quarto/Matplotlib assets: [`plugin/assets/`](plugin/assets/)
- Standalone deterministic checks:
  - [`plugin/scripts/sources/verify_citations.py`](plugin/scripts/sources/verify_citations.py):
    zero-dependency BibTeX verifier (Crossref, DataCite, OpenAlex, arXiv,
    retraction detection, `--annotate`).
  - [`plugin/scripts/visualize/submission_preflight.py`](plugin/scripts/visualize/submission_preflight.py):
    LaTeX/arXiv pre-submission and `--double-blind` audit.
  - [`plugin/scripts/visualize/latex_visual_qa.py`](plugin/scripts/visualize/latex_visual_qa.py):
    PDF layout, margin, embedded raster DPI, and grayscale contrast QA.
  - [`plugin/scripts/workflow/check_prose.py`](plugin/scripts/workflow/check_prose.py):
    banned terminology, glossary rules, reader-facing identifiers, numeric
    density, and `--claims` unanchored-prose advisories.
  - [`plugin/scripts/workflow/check_readiness.py`](plugin/scripts/workflow/check_readiness.py):
    read-only capability report across Core, Documents (Plain LaTeX / Quarto &
    Beamer & ChemE), Visuals & QA, Sources, and opt-in Snakemake workflow
    automation.
- Worked examples: [`examples/`](examples/), including the `tool`-role
  [`eos-derivative-kernel/`](examples/eos-derivative-kernel/) alongside
  `hda-recycle-optimization/`, `heptane-vapor-pressure/`,
  `flash-pressure-selection/`, `heat-equation/`, and
  `quarto-chemical-engineering-showcase/`.
- Architecture and design summary: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## Validation and contributor checks

- **Offline source validation:** prepare the ignored `.venv` as documented
  below, then run `./scripts/validate.sh`. It checks package inventory, runs
  all unit, doctrine, example, and offline BM25 skill-trigger + 12 KB skill
  byte-cap tests (`tests/test_skill_triggers.py`), validates hook templates,
  enforces `check_prose.py` with zero terminology violations across `plugin/`,
  scans for unresolved placeholders, and syntax-checks all shell scripts. This
  does not invoke a host CLI, package resolver, renderer, or model.
- **Isolated installation check:**
  `python -m unittest discover -s tests/integration -p 'test_installation.py' -v`
- **Selected rendering check:**
  `python -m unittest discover -s tests/integration -p 'test_rendering.py' -v`
- **Codex runtime check:** `./scripts/sync-live.sh --check` builds a task-owned
  Zotero wheel and verifies its CLI interfaces. It is not the offline source
  command.
- **Explicit reviewed installation:** `./scripts/sync-live.sh --validate`
  installs the Zotero runtime and `pse@pse` from this repository's marketplace
  into Codex, and refreshes registered Claude Code copies from the same
  catalog. Upgrading an earlier install replaces legacy registrations while
  retaining their enabled settings and Claude scopes. Registered user hooks
  refresh in place and lose retired events. Antigravity copies are not touched;
  rerun the [install command](plugin/references/hosts/antigravity.md). For repository-scoped hooks, rerun the
  [host's installer](plugin/references/hosts/codex.md) with `--repo` and the
  relevant `--agent`. Run `pse:setup` to reconcile the managed protocol in an
  existing project.

Prepare source-validation dependencies once without changing host state:

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements-validation.txt
PSE_VALIDATION_PYTHON=.venv/bin/python ./scripts/validate.sh
```

Claude Code, Codex, Antigravity, and any agent supporting `SKILL.md` +
`AGENTS.md` use the same 19 skills and scientific content. See the host-specific setup and
diagnostics in [`plugin/references/hosts/codex.md`](plugin/references/hosts/codex.md),
[`plugin/references/hosts/claude.md`](plugin/references/hosts/claude.md),
[`plugin/references/hosts/antigravity.md`](plugin/references/hosts/antigravity.md), and
[`plugin/references/hosts/generic.md`](plugin/references/hosts/generic.md).
Snakemake remains strictly opt-in and is left unconfigured unless requested or
already present.

The two execution phases are Research and design, then Execute and deliver.
Independent Review checks design readiness before execution and delivered
evidence afterward; it is not a third phase. PSE owns the scientific stages and
acceptance; how work is divided or assigned is left to the user and their host.

Live model-backed workflow and routing trials live in a separate private
evaluation harness outside this repository and are never part of plugin
validation. Do not run live Zotero or corpus checks or live installation while
validating this candidate.
