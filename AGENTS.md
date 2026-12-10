# Agentic PSE

This repository is the canonical source for the 10-skill `pse` core plugin (Agentic PSE), the canonical shared `plugin/kit/`, the unified `pse` marketplace catalog, its validation suite, and worked examples. Sibling organization repositories own visualization and manuscript tooling ([`agentic-pse/pse-visualize`](https://github.com/agentic-pse/pse-visualize)), bibliographic verification, Zotero evidence, and figure digitization ([`agentic-pse/pse-sources`](https://github.com/agentic-pse/pse-sources)), and public evaluation methodology ([`agentic-pse/benchmarks`](https://github.com/agentic-pse/benchmarks)).

- `plugin/` owns the installable `pse` plugin payload: 10 skills across three packs (`core`, `study`, `idaes`), references, canonical shared `kit/`, assets, scripts, and Setup.
- `.claude-plugin/marketplace.json` owns the root marketplace catalog (`pse` from `./plugin` plus `git-subdir` entries for `pse-visualize` and `pse-sources`).
- `scripts/`, `tests/`, `docs/`, and `examples/` own validation, packaging, kit synchronization, architecture documentation, and worked studies.
- `.github/` owns the issue and pull request templates, public hygiene check, CI workflows, and shared contributing and security files.

## Plugin rules

- Keep public skills thin and place shared doctrine under `plugin/references/`.
- Write doctrine as named principles: a short name, the rule, and its reason in a sentence or two. Generalize an incident into the principle it shows, or sharpen an existing one, instead of adding a case-specific rule. Each principle has one owning reference; other files link to it.
- Keep `plugin/kit/` and repo-level kit files synchronized and locked in `kit.lock.json` (`python3 scripts/sync-kit.py --check-lock`; update with `--write-lock` and propagate one-way to companion checkouts with `--sync-to`). Kit Markdown files link only to other kit files.
- Keep PSE self-contained at runtime. Cross-plugin skill mentions (`pse-visualize:*`, `pse-sources:*`) follow the soft-dependency rule in `plugin/kit/CONTRACT.md` ("when installed" plus a standalone fallback).
- Use scientific language: questions, equations, methods, reference cases, numerical behavior, uncertainty, evidence, interpretation, and claims.
- Reject generic coverage targets and helper-by-helper test expansion. Tests protect front-door behavior, scientific doctrine, installation, and destructive-operation safeguards.
- Keep the issue tracker and live Git state authoritative. Do not create a lifecycle database.
- Keep the plugin about scientific and engineering work. Do not prescribe issue-tracker project management (milestones, labels, boards) or agent-harness control.
- Match validation to the requested scope and honor explicit test waivers; report checks not run. Private evaluation harnesses and their run bases live outside this repository, so a checkout here never contains hidden answers or trusted verifiers. Never copy private evaluation material here, and never hand a checkout of this repository to an evaluation candidate.
- Identify delivered plugin content by source commit and payload hash, not release numbers. No version bump, release tag, or benchmark score is required for merge. Verify installation when deployment is requested.
- This repository is public. Run `.github/check-public-hygiene.sh` before committing; CI rejects local home paths, credentials, private repository names, private benchmark material, and unpublished project data. Generalize field examples before committing them.

Do not edit deployed copies or plugin caches. After a merge that changes `plugin/`, update a clean `main` checkout and, when deployment is authorized, run `./scripts/sync-live.sh --validate` there. The [contributor guide](docs/CONTRIBUTING.md#validation-and-contributor-checks) lists what the script installs and which hosts need a separate step.
