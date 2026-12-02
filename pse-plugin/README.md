# Agentic PSE

*Agentic coding for process systems engineering*

See the [public README](plugin/README.md) for installation, the HDA recycle and
optimization study, binary flash pressure selection, the heptane vapor-pressure
study, and prior art and credits.

This repository is the source for the single `pse` plugin. The installable
payload lives in [`plugin/`](plugin/); contributor checks and setup commands
live in [`scripts/`](scripts/); the plugin architecture overview lives in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Repository-only examples, tests,
and archived material stay outside the payload; private evaluation harnesses
outside this repository own live workflow and routing evaluation.

## Where to work

- Scientific workflow, source, and rendering skills: [`plugin/skills/`](plugin/skills/)
- Shared doctrine and tool references: [`plugin/references/`](plugin/references/)
- Architecture and design summary: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- Offline source validation: prepare the ignored `.venv` as documented below,
  then run `./scripts/validate.sh`. This does not invoke a host CLI, package
  resolver, renderer, or model.
- Isolated installation check: `python -m unittest discover -s tests/integration -p 'test_installation.py' -v`
- Selected rendering check: `python -m unittest discover -s tests/integration -p 'test_rendering.py' -v`
- Codex runtime check: `./scripts/sync-live.sh --check` builds a task-owned Zotero wheel and verifies its CLI
  schemas. It is not the offline source command.
- Explicit reviewed installation: `./scripts/sync-live.sh --validate` installs the Zotero runtime and
  `pse@pse` from this repository's marketplace into Codex, and refreshes registered Claude Code copies from
  the same catalog. Upgrading an earlier install replaces the legacy
  registrations while retaining their enabled settings and Claude scopes.
  Registered user hooks refresh in place. For repository-scoped hooks,
  rerun the [host's installer](plugin/references/hosts/codex.md) with
  `--repo` and the relevant `--agent`. Run `pse:setup` to reconcile the
  managed protocol in an existing project.

Prepare source-validation dependencies once without changing host state:

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements-validation.txt
PSE_VALIDATION_PYTHON=.venv/bin/python ./scripts/validate.sh
```

Claude Code, Codex, and any agent supporting `SKILL.md` + `AGENTS.md` use the
same 19 skills and scientific content. See the host-specific setup and
diagnostics in [`plugin/references/hosts/codex.md`](plugin/references/hosts/codex.md),
[`plugin/references/hosts/claude.md`](plugin/references/hosts/claude.md), and
[`plugin/references/hosts/generic.md`](plugin/references/hosts/generic.md).

The two execution phases are Research and design, then Execute and deliver.
Independent Review checks design readiness before execution and delivered
evidence afterward; it is not a third phase. Direct execution is the default,
with native host delegation for bounded independent work when useful. Host tools
supply any delegated tasks and completion delivery; PSE owns scientific stages
and acceptance.

Live model-backed workflow and routing trials live in a separate private
evaluation harness outside this repository and are never part of plugin
validation. Do not run live Zotero or corpus checks or live installation while
validating this candidate.
