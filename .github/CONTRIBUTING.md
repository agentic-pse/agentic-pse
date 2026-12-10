# Contributing

1. Open an issue before a substantial change. Visualization, plotting, diagram,
   slide, and prose-inspection changes belong in
   [`agentic-pse/pse-visualize`](https://github.com/agentic-pse/pse-visualize);
   bibliographic, Zotero, and figure-digitization changes belong in
   [`agentic-pse/pse-sources`](https://github.com/agentic-pse/pse-sources).
2. Follow the root `AGENTS.md` and the
   [plugin contributor guide](../docs/CONTRIBUTING.md), which map where to edit
   and what checks to run.
3. Make the smallest change that resolves the issue. Run `./scripts/validate.sh`
   and `.github/check-public-hygiene.sh` from the repository root; CI runs the
   same checks.
4. In the pull request, state what changed, what was validated, and any known
   limits.

This repository is public. Never commit credentials, local home paths,
references to non-public repositories, private benchmark material, hidden
answers, or trusted verifiers.
