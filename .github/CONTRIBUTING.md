# Contributing

1. Open an issue before a substantial change.
2. Follow the root `AGENTS.md` and the `AGENTS.md` of each folder you change.
   The [plugin contributor guide](../pse-plugin/README.md) and the
   [PSE Zotero guide](../pse-zotero/CONTRIBUTING.md) map where to edit and what
   to run; they override this default.
3. Make the smallest change that resolves the issue. Run `scripts/validate.sh`
   in each folder you changed and `.github/check-public-hygiene.sh` from the
   repository root; CI runs the same checks.
4. In the pull request, state what changed, what was validated, and any known
   limits.

This repository is public. Never commit credentials, local home paths,
references to non-public repositories, private benchmark material, hidden
answers, or trusted verifiers.
