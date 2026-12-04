# Agentic PSE

This repository holds every Agentic PSE project in one Git history.

- `pse-plugin/` owns the PSE plugin: skills, references, assets, packaging, and Setup.
- `pse-zotero/` owns the source-linked research and scientific data companion.
- `.github/` owns the issue and pull request templates and the shared contributing and security files.

Before changing a project, read its `AGENTS.md` when present and run its
commands from that folder. One branch, commit, or pull request may span several
folders when the change belongs together.

Private evaluation harnesses and their run bases live outside this repository,
so a checkout here never contains hidden answers or trusted verifiers. Never
copy private evaluation material here, and never hand a checkout of this
repository to an evaluation candidate.

This repository is public. Run `.github/check-public-hygiene.sh` before
committing; CI rejects local home paths and references to non-public
repositories.
