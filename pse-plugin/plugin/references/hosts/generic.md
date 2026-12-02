# Generic agent and IDE host reference

Agentic PSE uses plain Markdown skills (`SKILL.md`), shared references
(`references/`), project records (`AGENTS.md` and `docs/scientific/`), and
standard Python scripts. Any coding agent or IDE that reads Markdown files and
runs shell commands can use the full 19-skill surface without a specific
provider, model, or plugin marketplace.

This guide covers hosts such as Cursor, Gemini CLI / Antigravity, OpenCode,
Windsurf, GitHub Copilot, and custom local agent setups. For native marketplace
installation and opt-in hooks, see [Claude Code](claude.md) and [Codex](codex.md).

## Install the plugin files

Clone the repository and use the root `install.sh` helper to copy or symlink
the `pse-plugin/plugin/` directory into any location your agent or workspace
reads:

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
cd agentic-pse
./install.sh --target ~/.local/share/agentic-pse
```

Use `--symlink` to track a local checkout directly, or `--dry-run` to preview
the operation before writing:

```bash
./install.sh --symlink --target ~/.local/share/agentic-pse --dry-run
./install.sh --symlink --target ~/.local/share/agentic-pse
```

Common workspace-local skill paths include:

| Host or IDE | Example `--target` path |
|---|---|
| Shared local directory | `~/.local/share/agentic-pse` |
| Cursor | `<project>/.cursor/skills/pse` |
| Gemini CLI / Antigravity | `<project>/.gemini/skills/pse` |
| OpenCode | `<project>/.opencode/skills/pse` |
| Windsurf | `<project>/.windsurf/skills/pse` |
| GitHub Copilot | `<project>/.github/skills/pse` |

Keep the installed `plugin/` directory intact rather than copying individual
`SKILL.md` files on their own. Each skill links to shared guidance under
`../../references/` and `../../BANNED.md` and runs helper scripts under
`scripts/`.

## Wire project instructions

Run the readiness and project setup commands from the installed plugin root
(the directory containing `skills/` and `scripts/`):

```bash
python3 scripts/workflow/check_readiness.py
python3 scripts/workflow/setup_scientific_project.py --repo <project-root> --reconcile
```

After reviewing the preview, run the setup command with `--approve` and the
confirmed `--role` (`analysis` or `tool`), `--agent-role`, and
`--responsibilities`. Setup writes `docs/scientific/README.md`,
`docs/scientific/CONTEXT.md`, and the managed `<!-- PSE:BEGIN PROTOCOL -->`
section in root `AGENTS.md`.

If your host reads a different root instruction file instead of `AGENTS.md`
(such as `.cursorrules`, `.github/copilot-instructions.md`, or `GEMINI.md`),
keep `AGENTS.md` as the single source of the managed protocol and add a short
pointer in that host file instructing the agent to read `AGENTS.md` and the
installed `skills/` directory.

## Invoke skills and checks

When your host discovers `SKILL.md` directories natively, invoke a stage by
name (for example `pse:setup`, `pse:design`, `pse:build`, `pse:analyze`,
`pse:review`, or `pse:write`). Otherwise, tell the agent directly which skill
file to follow:

> Read `<installed-pse>/skills/design/SKILL.md` and follow its instructions
> for this repository.

Direct execution is the default. Optional subagents or parallel workers may be
used when the host provides them for bounded independent work, but no stage
requires them.

Automated entry and stop hooks are specific to Claude Code and Codex. On other
hosts, rely on the managed `AGENTS.md` protocol and run the prose checker
directly when reviewing scientific writing:

```bash
python3 <installed-pse>/scripts/workflow/check_prose.py <files-or-directories>
```
