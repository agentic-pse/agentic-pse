# Agentic PSE Sources

This repository is the canonical source for the `pse-sources` plugin (Agentic PSE Sources), its validation suite, and the `pse-zotero/` companion package.

- `plugin/` owns the installable `pse-sources` plugin payload: skills (`cite`, `zotero`, `digitize`), `references/sources/`, shared `kit/`, and `scripts/sources/`.
- `pse-zotero/` owns the source-linked research companion for Zotero (read `pse-zotero/AGENTS.md` and run its commands from `pse-zotero/` when changing it).
- `scripts/`, `tests/`, and `docs/` own validation, packaging, architecture documentation, and deployment helpers.
- `.github/` owns the public hygiene check and CI workflows.

## Plugin rules

- Keep public skills thin and place shared doctrine under `plugin/references/sources/`.
- Write doctrine as named principles: a short name, the rule, and its reason in a sentence or two. Generalize an incident into the principle it shows, or sharpen an existing one, instead of adding a case-specific rule. Each principle has one owning reference; other files link to it.
- Keep `plugin/kit/` and repo-level kit files synchronized from `agentic-pse` core and locked in `kit.lock.json` (`python3 scripts/sync-kit.py --check-lock`). Do not edit kit files only in this leaf repository; kit Markdown files link only to other kit files.
- Keep `pse-sources` self-contained at runtime. Cross-plugin skill mentions (`pse:*`, `pse-visualize:*`) follow the soft-dependency rule in `plugin/kit/CONTRACT.md` ("when installed" plus a standalone fallback).
- Use scientific language: questions, equations, methods, reference cases, numerical behavior, uncertainty, evidence, interpretation, and claims.
- Reject generic coverage targets and helper-by-helper test expansion. Tests protect front-door behavior, bibliographic verification, digitization QA, installation, and destructive-operation safeguards.
- Identify delivered plugin content by source commit and payload hash, not release numbers. No version bump, release tag, or benchmark score is required for merge. Verify installation when deployment is requested.
- This repository is public. Run `.github/check-public-hygiene.sh` before committing; CI rejects local home paths, credentials, private repository names, private benchmark material, and unpublished project data.

Do not edit deployed copies or plugin caches. After a merge that changes `plugin/` or `pse-zotero/`, update a clean `main` checkout and, when deployment is authorized, run `./scripts/sync-live.sh --validate` there. See the [contributor guide](docs/CONTRIBUTING.md#validation-and-contributor-checks).
