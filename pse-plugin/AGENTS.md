# Agentic PSE plugin repository

This repository is the canonical source for the `pse` plugin, whose official
name is Agentic PSE.

- Keep public skills thin and place shared doctrine under `references/`.
- Write doctrine as named principles: a short name, the rule, and its reason in a sentence or two. Generalize an incident into the principle it shows, or sharpen an existing one, instead of adding a case-specific rule. Each principle has one owning reference; other files link to it.
- Keep PSE self-contained. Do not add runtime dependencies on another workflow or skill family.
- Use scientific language: questions, equations, methods, reference cases, numerical behavior, uncertainty, evidence, interpretation, and claims.
- Reject generic coverage targets and helper-by-helper test expansion. Tests protect front-door behavior, scientific doctrine, installation, and destructive-operation safeguards.
- Keep the issue tracker and live Git state authoritative. Do not create a lifecycle database.
- Standalone issues are normal. Every open issue belongs to one milestone under the shared milestone convention, reconciled by Setup; labels, Projects, issue relationships, and Actions remain optional repository context.
- Match validation to the requested scope and honor explicit test waivers; report checks not run. Model-backed workflow and routing evaluation lives in a separate private evaluation harness and is never part of plugin validation.
- Identify delivered plugin content by source commit and payload hash, not release numbers. No version bump, release tag, or benchmark score is required for merge. Verify installation when deployment is requested.
- Keep tracked content fit for a public repository: no local home paths, credentials, private repository names, private benchmark material, or unpublished project data. Generalize field examples before committing them.

Do not edit deployed copies or plugin caches. After a merge that changes the
plugin or `pse-zotero/`, update a clean `main` checkout and, when deployment is
authorized, run `./scripts/sync-live.sh --validate` there. The
[contributor guide](README.md#validation-and-contributor-checks) lists what the
script installs and which hosts need a separate step.
