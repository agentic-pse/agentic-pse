from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugin/scripts/workflow/setup_scientific_project.py"
sys.path.insert(0, str(ROOT / "plugin/scripts/workflow"))
BEGIN = "<!-- PSE:BEGIN PROTOCOL -->"
END = "<!-- PSE:END PROTOCOL -->"
ROLE = "chemical engineer and computational thermodynamics researcher"
DUTIES = "Own the ePC-SAFT parameter decisions and their numerical evidence."
LEGACY_POINTER = "Use the installed PSE skills and read docs/pse/README.md before route selection."
AGENT_ROLE = "chemical engineer and heat-transfer modeling researcher"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


setup = load_module("setup_scientific_project", SCRIPT)

ADOPTION_POINTER = "Use the source/data adoption recorded in `docs/pse/CONTEXT.md`."
ROUTES = "\n".join(
    f"- {line.strip()}"
    for line in (ROOT / "plugin/assets/workflow/skill-routing.txt").read_text(encoding="utf-8").splitlines()
    if line.strip()
)
PRE_FEATURE_PROTOCOL = f"""## PSE Protocol

**Agent role:** Work as {ROLE}.
**Repository role:** analysis.

{DUTIES}

Apply this scientific role to investigation, implementation, review, handoffs,
and responses. Establish the physical question, quantities, basis, assumptions,
and numerical evidence before changing a calculation. Reuse accepted decisions.

Use the installed PSE skills: before doing a stage's work, invoke its skill
(Claude Code: the Skill tool; Codex: open its SKILL.md). A delegated task routes
by its role, and a request that names `pse:<skill>` uses that skill. Read
`docs/pse/README.md` and the sections of `docs/pse/CONTEXT.md`
the task needs before selecting the evidence-justified route.

{ROUTES}

For a requested retrospective, invoke `pse:audit` and use its retrospective reference.

Report the engineering result or capability, supporting evidence, meaning,
and limits before software provenance. Do not invent physical results.

This section is maintained by PSE Setup from the confirmed scientific context.
Revise its inputs through Setup rather than maintaining a separate copy here."""


def run(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, text=True, capture_output=True, check=False)


class SetupReconciliationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name).resolve()

    def agents(self) -> str:
        return (self.repo / "AGENTS.md").read_text(encoding="utf-8")

    def context(self) -> str:
        return (self.repo / "docs/pse/CONTEXT.md").read_text(encoding="utf-8")

    def block(self, text: str) -> str:
        self.assertEqual(text.count(BEGIN), 1)
        self.assertEqual(text.count(END), 1)
        return text[text.index(BEGIN):text.index(END) + len(END)]

    def check(self, *extra: str) -> subprocess.CompletedProcess[str]:
        return run("--repo", str(self.repo), "--check-routing", *extra, cwd=self.repo)

    def approve(self, *extra: str, role: str = "analysis") -> subprocess.CompletedProcess[str]:
        return run("--repo", str(self.repo), "--reconcile", "--approve", "--role", role, *extra, cwd=self.repo)

    def legacy_repository(self) -> None:
        (self.repo / "AGENTS.md").write_text(
            f"# My project\n\nKeep the custom build notes.\n\n{LEGACY_POINTER}\n\nKeep this project-specific note.\n",
            encoding="utf-8",
        )
        scientific = self.repo / "docs/pse"
        scientific.mkdir(parents=True)
        (scientific / "README.md").write_text("# Scientific project records\n", encoding="utf-8")
        (scientific / "CONTEXT.md").write_text(
            "# Scientific context\n\nrepository role: analysis\n\n"
            "Project vocabulary: [GLOSSARY.md](../../GLOSSARY.md).\n\n"
            "## Question and intended use\n\nCooling rate.\n",
            encoding="utf-8",
        )

    def test_fresh_reconcile_scaffolds_core_optional_records_and_repeats_idempotently(self):
        configs = [self.repo / ".codex/hooks.json", self.repo / ".claude/settings.json", self.repo / ".agents/hooks.json"]
        for config in configs:
            config.parent.mkdir(parents=True)
            config.write_text("unrelated configuration; Setup must not parse or change it")

        preview = run("--repo", str(self.repo), "--reconcile", "--role", "tool",
                      "--optional", "formulation,writing", cwd=self.repo)
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertIn("docs/pse/CONTEXT.md", preview.stdout)
        self.assertIn("docs/pse/README.md", preview.stdout)
        self.assertIn("docs/pse/formulation.md", preview.stdout)
        self.assertIn("No files were written by this preview.", preview.stdout)
        self.assertFalse((self.repo / "AGENTS.md").exists())
        self.assertFalse((self.repo / "docs/pse/CONTEXT.md").exists())

        # The agent role is optional; its unfilled template stub is dropped rather than left for review.
        no_agent = self.approve(role="tool")
        self.assertEqual(0, no_agent.returncode, no_agent.stderr)
        self.assertNotIn("**Agent role:**", self.agents())
        self.assertNotIn("Setup records one `agent role:", self.context())
        self.assertIn("workflow rigor: advisory", self.context())

        applied = self.approve("--agent-role", ROLE, "--responsibilities", DUTIES,
                               "--optional", "formulation,writing", role="tool")
        self.assertEqual(0, applied.returncode, applied.stderr)
        text = self.agents()
        block = self.block(text)
        lines = [line for line in block.splitlines()[1:-1] if line.strip()]
        self.assertEqual(lines[0], "## PSE Protocol")
        self.assertEqual(lines[1], f"**Agent role:** Work as {ROLE}.")
        self.assertEqual(lines[2], "**Repository role:** tool.")
        self.assertIn(DUTIES, block)
        self.assertTrue(text.startswith("# PSE project guidance\n\n" + BEGIN), text[:120])
        self.assertNotIn("MUST use the installed PSE skills", text)
        self.assertNotIn("PSE execution mode", text)
        self.assertIn(f"## Agent role\n\nagent role: {ROLE}\n\n{DUTIES}\n", self.context())
        self.assertIn("repository role: tool", self.context())
        for heading in (
            "## Package scope and public interface",
            "## Equations and derivative invariants",
            "## Owners and downstream consumers",
            "## Verification tiers and work-count gates",
        ):
            self.assertIn(heading, self.context())
        self.assertNotIn("## Question and intended use", self.context())
        readme = (self.repo / "docs/pse/README.md").read_text(encoding="utf-8")
        self.assertIn("Research before Design or Build", readme)
        self.assertIn("Diagnose first", readme)
        self.assertTrue((self.repo / "docs/pse/formulation.md").is_file())
        self.assertTrue((self.repo / "docs/pse/writing/STYLE.md").is_file())
        self.assertEqual(0, self.check().returncode)

        # Existing optional files and unrelated host configs are never overwritten.
        (self.repo / "docs/pse/formulation.md").write_text("# Custom formulation\n")
        before = (text, self.context())
        again = self.approve("--optional", "formulation,writing", role="tool")
        self.assertEqual(0, again.returncode, again.stderr)
        self.assertEqual((self.agents(), self.context()), before)
        self.assertEqual("# Custom formulation\n", (self.repo / "docs/pse/formulation.md").read_text())
        for config in configs:
            self.assertEqual("unrelated configuration; Setup must not parse or change it", config.read_text())

    def test_requires_role_and_refuses_symlinks_before_writes(self):
        missing_role = run("--repo", str(self.repo), "--reconcile", "--approve", cwd=self.repo)
        self.assertEqual(2, missing_role.returncode)
        self.assertIn("--role is required", missing_role.stderr)

        no_mode = run("--repo", str(self.repo), cwd=self.repo)
        self.assertEqual(2, no_mode.returncode)

        self.approve("--agent-role", AGENT_ROLE, role="tool")
        context = self.repo / "docs/pse/CONTEXT.md"
        for ambiguous in (
            "# Scientific context\nrepository role: report\n",
            "# Scientific context\nrepository role: analysis\nrepository role: tool\n",
            "# Scientific context\nrepository role:\nanalysis\n",
        ):
            context.write_text(ambiguous, encoding="utf-8")
            self.assertIsNone(setup.repository_role(context))
            self.assertIsNone(setup.plan_reconciliation(self.repo)["repository_role"])

        for parent_escape in (False, True):
            with self.subTest(parent_escape=parent_escape), tempfile.TemporaryDirectory() as directory:
                base = Path(directory).resolve()
                escaped = base / "repo"
                escaped.mkdir()
                external = base / "external.md"
                external.write_text("# External\n", encoding="utf-8")
                if parent_escape:
                    ext_dir = base / "ext-docs"
                    (ext_dir / "scientific").mkdir(parents=True)
                    target = ext_dir / "scientific/CONTEXT.md"
                    target.write_text("# External\n", encoding="utf-8")
                    (escaped / "docs").symlink_to(ext_dir, target_is_directory=True)
                else:
                    (escaped / "docs/pse").mkdir(parents=True)
                    (escaped / "docs/pse/CONTEXT.md").symlink_to(external)
                    target = external
                plan = setup.plan_reconciliation(escaped, "tool")
                with self.assertRaises(setup.SetupError):
                    setup.apply_reconciliation(escaped, plan, "tool", AGENT_ROLE)
                self.assertEqual("# External\n", target.read_text(encoding="utf-8"))
                self.assertFalse((escaped / "AGENTS.md").exists())

    def test_previews_and_reconciles_custom_agents_and_status_only(self):
        agents = self.repo / "AGENTS.md"
        agents.write_text("# Repository\n\nKeep this guidance.\n\nUse PSE and read docs/pse/CONTEXT.md.\n")
        before = agents.read_text()
        report = setup.routing_report(self.repo, "analysis", AGENT_ROLE)
        self.assertEqual("insert", report["action"])
        self.assertNotIn("Use PSE and read docs/pse/CONTEXT.md.", report["proposed"])
        self.assertIn("docs/pse/README.md", report["proposed"])
        self.assertIn("Keep this guidance.", report["proposed"])

        check = self.check()
        self.assertEqual(1, check.returncode)
        self.assertIn("needs reconciliation", check.stdout)
        self.assertEqual(before, agents.read_text())

        status = self.check("--status-only")
        self.assertEqual(0, status.returncode, status.stderr)
        payload = json.loads(status.stdout)
        self.assertEqual("missing", payload["block"])
        self.assertTrue(payload["commit"])

        bad_status = run("--repo", str(self.repo), "--check-routing", "--status-only", "--approve",
                         "--role", "analysis", cwd=self.repo)
        self.assertEqual(2, bad_status.returncode)

        agents.write_text(
            "# Repository\n\nUse PSE and read docs/pse/CONTEXT.md. "
            "Keep the laboratory safety instructions in this paragraph.\n"
        )
        mixed = setup.routing_report(self.repo, "analysis", AGENT_ROLE)
        self.assertEqual("insert", mixed["action"])
        self.assertIn("Keep the laboratory safety instructions", mixed["proposed"])

        agents.write_text(before)
        applied = self.approve("--agent-role", AGENT_ROLE)
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertIn("Keep this guidance.", self.agents())
        self.assertTrue(setup.routing_report(self.repo)["satisfied"])
        self.assertEqual(0, self.check().returncode)
        self.assertEqual("current", json.loads(self.check("--status-only").stdout)["block"])

    def test_glossary_coexistence_and_prose_avoid_rules_preservation(self):
        # Without root GLOSSARY.md: no broken link and no GLOSSARY.md created.
        self.approve("--agent-role", ROLE)
        self.assertNotIn(setup.GLOSSARY_LINK, self.context())
        self.assertFalse((self.repo / "GLOSSARY.md").exists())

        # Add root GLOSSARY.md, mapped glossary, and ## Prose avoid rules in CONTEXT.md.
        root_glossary = (
            "# Heat\n\n## Language\n\n**flux**:\nHeat rate per area.\n"
            "Source: paper §1\nScope: `engine/*`\n"
        )
        (self.repo / "GLOSSARY.md").write_text(root_glossary, encoding="utf-8")
        (self.repo / "GLOSSARY-MAP.md").write_text(
            "# Glossary Map\n\n## Contexts\n\n- [Data](./src/data/GLOSSARY.md): retained data\n",
            encoding="utf-8",
        )
        (self.repo / "src/data").mkdir(parents=True)
        mapped = "# Data\n\n## Language\n\n**parcel**:\nA partition group.\nSource: sourceless\n"
        (self.repo / "src/data/GLOSSARY.md").write_text(mapped, encoding="utf-8")
        prose_section = (
            "\n## Prose avoid rules\n\n"
            "| Avoid | Prefer | Meaning | Scope | Exceptions | Evidence |\n"
            "|---|---|---|---|---|---|\n"
            "| heat token | flux | Prefer the scientific name. | manuscripts/* | heat token identifier | user correction |\n"
        )
        (self.repo / "docs/pse/CONTEXT.md").write_text(self.context() + prose_section, encoding="utf-8")

        plan = setup.plan_reconciliation(self.repo, "analysis")
        self.assertEqual({"GLOSSARY.md", "src/data/GLOSSARY.md"}, set(plan["glossaries"]))
        self.assertIn("parcel", plan["sourceless_terms"])
        self.assertNotIn("flux", plan["sourceless_terms"])

        setup.apply_reconciliation(self.repo, plan, "analysis", ROLE)
        self.assertEqual(root_glossary, (self.repo / "GLOSSARY.md").read_text(encoding="utf-8"))
        self.assertEqual(mapped, (self.repo / "src/data/GLOSSARY.md").read_text(encoding="utf-8"))
        self.assertIn(setup.GLOSSARY_LINK, self.context())
        self.assertIn("## Prose avoid rules", self.context())
        self.assertIn("| heat token | flux |", self.context())

        # Verify check_prose.py honors the preserved ## Prose avoid rules table.
        (self.repo / "manuscripts").mkdir()
        checker = ROOT / "plugin/kit/check_prose.py"
        prose = self.repo / "manuscripts/report.md"
        prose.write_text("The heat token identifier is fixed.\n", encoding="utf-8")
        ok = subprocess.run([sys.executable, str(checker), "--root", str(self.repo), str(prose)],
                            text=True, capture_output=True)
        self.assertEqual(0, ok.returncode, ok.stdout + ok.stderr)
        prose.write_text("The heat token changed.\n", encoding="utf-8")
        bad = subprocess.run([sys.executable, str(checker), "--root", str(self.repo), str(prose)],
                             text=True, capture_output=True)
        self.assertEqual(1, bad.returncode, bad.stdout + bad.stderr)
        self.assertIn("heat token", bad.stdout)

    def test_source_data_adoption_lifecycle(self):
        first = self.approve("--agent-role", ROLE, "--responsibilities", DUTIES,
                             "--source-data-adoption", "zotero")
        self.assertEqual(0, first.returncode, first.stderr)
        self.assertIn("source/data adoption: zotero", self.context())
        self.assertEqual(self.block(self.agents()).count(ADOPTION_POINTER), 1)
        before = (self.agents(), self.context())

        again = self.approve("--source-data-adoption", "zotero")
        self.assertEqual(0, again.returncode, again.stderr)
        self.assertEqual((self.agents(), self.context()), before)

        revised = self.approve("--source-data-adoption", "project-data")
        self.assertEqual(0, revised.returncode, revised.stderr)
        self.assertIn("source/data adoption: project-data", self.context())
        self.assertNotIn("source/data adoption: zotero", self.context())
        self.assertEqual(self.block(self.agents()).count(ADOPTION_POINTER), 1)

        cleared = self.approve("--source-data-adoption", "none")
        self.assertEqual(0, cleared.returncode, cleared.stderr)
        self.assertIn("source/data adoption: none", self.context())
        self.assertEqual(self.block(self.agents()).count(ADOPTION_POINTER), 0)

        proposed = self.check("--role", "analysis", "--source-data-adoption", "zotero")
        self.assertEqual(1, proposed.returncode)
        self.assertIn("Routing: needs reconciliation", proposed.stdout)

    def test_unset_source_data_adoption_leaves_existing_block_unchanged(self):
        initial = self.approve("--agent-role", ROLE, "--responsibilities", DUTIES)
        self.assertEqual(0, initial.returncode, initial.stderr)
        before = (self.agents(), self.context())
        again = self.approve()
        self.assertEqual(0, again.returncode, again.stderr)
        self.assertEqual((self.agents(), self.context()), before)
        self.assertNotIn(ADOPTION_POINTER, self.block(self.agents()))
        self.assertNotIn("source/data adoption:", self.context())

    def test_stale_pse_protocol_block_updates_in_place_preserving_notes(self):
        self.legacy_repository()
        first = self.approve("--agent-role", ROLE, "--source-data-adoption", "zotero")
        self.assertEqual(0, first.returncode, first.stderr)
        current = self.agents()
        self.assertIn(ADOPTION_POINTER, self.block(current))
        stale = current.replace(self.block(current), self.block(current).replace("pse:audit", "pse:old-audit"))
        path = self.repo / "AGENTS.md"
        path.write_text(stale + "\nKeep the investigator's notes.\n", encoding="utf-8")
        check = self.check()
        self.assertEqual(1, check.returncode)
        self.assertIn("Managed PSE Protocol block: stale", check.stdout)
        reconciled = self.approve()
        self.assertEqual(0, reconciled.returncode, reconciled.stderr)
        self.assertEqual(path.read_text(encoding="utf-8"), current + "\nKeep the investigator's notes.\n")
        self.assertEqual(0, self.check().returncode)

    def test_reconcile_refreshes_retrospective_routing_without_changing_adoption(self):
        self.legacy_repository()
        context = self.context() + (
            "\n## Source/data adoption\n\nsource/data adoption: zotero\n"
            f"\n## Agent role\n\nagent role: {ROLE}\n\n{DUTIES}\n"
        )
        (self.repo / "docs/pse/CONTEXT.md").write_text(context, encoding="utf-8")
        block = f"{BEGIN}\n{PRE_FEATURE_PROTOCOL}\n{END}"
        (self.repo / "AGENTS.md").write_text(f"# My project\n\n{block}\n", encoding="utf-8")
        check = self.check()
        self.assertEqual(1, check.returncode)
        self.assertIn("Managed PSE Protocol block: stale", check.stdout)

        again = self.approve()
        self.assertEqual(0, again.returncode, again.stderr)
        self.assertEqual(self.context(), context)
        updated = self.block(self.agents())
        self.assertNotIn(ADOPTION_POINTER, updated)
        self.assertIn("Companion plugins (`pse-visualize` and `pse-sources`) route their own skills when installed.", updated)
        line = next(line for line in updated.splitlines() if line.startswith("For retrospectives,"))
        for target in ("pse:audit", "references/workflow/retrospective.md"):
            self.assertIn(f"`{target}`", line)
        self.assertEqual(0, self.check().returncode)

    def test_pointer_only_repository_upgrades_preserving_guidance(self):
        self.legacy_repository()
        check = self.check()
        self.assertEqual(1, check.returncode)
        self.assertIn("Managed PSE Protocol block: missing; agent role: missing", check.stdout)

        applied = self.approve("--agent-role", ROLE)
        self.assertEqual(0, applied.returncode, applied.stderr)
        text = self.agents()
        block = self.block(text)
        self.assertTrue(text.startswith("# My project\n\n" + BEGIN), text[:120])
        self.assertIn("Keep the custom build notes.", text)
        self.assertIn("Keep this project-specific note.", text)
        self.assertNotIn(LEGACY_POINTER, text)
        self.assertIn("**Repository role:** analysis.", block)
        self.assertIn(f"agent role: {ROLE}", self.context())
        self.assertIn("Cooling rate.", self.context())
        self.assertEqual(0, self.check().returncode)

    def test_role_change_manual_drift_and_malformed_markers(self):
        self.legacy_repository()
        self.assertEqual(0, self.approve("--agent-role", ROLE).returncode)

        changed = self.approve("--agent-role", "heat-transfer modeling researcher",
                               "--responsibilities", "Own the cooling model.")
        self.assertEqual(0, changed.returncode, changed.stderr)
        text = self.agents()
        self.assertIn("**Agent role:** Work as heat-transfer modeling researcher.", text)
        self.assertNotIn(ROLE, text)
        self.assertNotIn(ROLE, self.context())
        self.assertIn("Own the cooling model.", self.context())
        self.assertIn("Own the cooling model.", self.block(text))

        (self.repo / "AGENTS.md").write_text(
            text.replace("Work as heat-transfer", "Work as a manually edited"), encoding="utf-8"
        )
        drift = self.check()
        self.assertEqual(1, drift.returncode)
        self.assertIn("Managed PSE Protocol block: stale", drift.stdout)
        self.assertIn("-**Agent role:** Work as a manually edited", drift.stdout)
        self.assertIn("+**Agent role:** Work as heat-transfer", drift.stdout)
        repaired = self.approve()
        self.assertEqual(0, repaired.returncode, repaired.stderr)
        self.assertEqual(self.agents(), text)

        broken = text + "\n" + BEGIN + "\n"
        (self.repo / "AGENTS.md").write_text(broken, encoding="utf-8")
        self.assertIn("malformed", self.check().stdout)
        refused = self.approve()
        self.assertEqual(1, refused.returncode)
        self.assertIn("unmatched", refused.stderr)
        self.assertEqual(self.agents(), broken)

    def test_role_specific_context_scaffold_preserves_analysis_and_tool_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            analysis_repo = Path(directory) / "analysis-repo"
            tool_repo = Path(directory) / "tool-repo"
            analysis_repo.mkdir()
            tool_repo.mkdir()

            analysis_run = run(
                "--repo", str(analysis_repo), "--reconcile", "--approve",
                "--role", "analysis", "--agent-role", AGENT_ROLE,
                "--source-data-adoption", "none", cwd=analysis_repo,
            )
            self.assertEqual(0, analysis_run.returncode, analysis_run.stderr)
            analysis_ctx = (analysis_repo / "docs/pse/CONTEXT.md").read_text(encoding="utf-8")
            self.assertIn("repository role: analysis", analysis_ctx)
            self.assertIn("## Question and intended use", analysis_ctx)
            self.assertNotIn("## Package scope and public interface", analysis_ctx)
            self.assertEqual(0, run("--repo", str(analysis_repo), "--check-routing", cwd=analysis_repo).returncode)

            # Planning without --role then approving as tool still scaffolds the tool template.
            plan = setup.plan_reconciliation(tool_repo)
            setup.apply_reconciliation(tool_repo, plan, "tool", ROLE, DUTIES, "project-data")
            tool_ctx = (tool_repo / "docs/pse/CONTEXT.md").read_text(encoding="utf-8")
            self.assertIn("repository role: tool", tool_ctx)
            self.assertIn("## Package scope and public interface", tool_ctx)
            self.assertIn("## Equations and derivative invariants", tool_ctx)
            self.assertIn("## Verification tiers and work-count gates", tool_ctx)
            self.assertIn("source/data adoption: project-data", tool_ctx)
            self.assertNotIn("## Question and intended use", tool_ctx)
            self.assertEqual(0, run("--repo", str(tool_repo), "--check-routing", cwd=tool_repo).returncode)

    def _init_git_repo(self) -> None:
        for cmd in (
            ["git", "init"],
            ["git", "config", "user.name", "Test User"],
            ["git", "config", "user.email", "test@example.com"],
        ):
            res = subprocess.run(cmd, cwd=self.repo, text=True, capture_output=True, check=False)
            self.assertEqual(0, res.returncode, res.stderr)

    def _git_commit_all(self, message: str = "commit") -> None:
        add = subprocess.run(["git", "add", "-A"], cwd=self.repo, text=True, capture_output=True, check=False)
        self.assertEqual(0, add.returncode, add.stderr)
        commit = subprocess.run(["git", "commit", "-m", message], cwd=self.repo, text=True, capture_output=True, check=False)
        self.assertEqual(0, commit.returncode, commit.stderr)

    def _seed_drifted_git_repo(self) -> tuple[str, str]:
        self._init_git_repo()
        applied = self.approve("--agent-role", ROLE, "--responsibilities", DUTIES)
        self.assertEqual(0, applied.returncode, applied.stderr)
        # 1. Stale AGENTS.md managed block + custom note.
        current_agents = self.agents()
        stale_agents = current_agents.replace("pse:audit", "pse:old-audit") + "\nKeep custom investigator notes.\n"
        (self.repo / "AGENTS.md").write_text(stale_agents, encoding="utf-8")
        # 4 & 5b. Unfilled CONTEXT.md stubs, empty glossary row, duplicated Retained source records, obsolete Snakemake.
        context_text = (
            self.context()
            + "\n## Glossary\n\n| Term | Meaning | Source |\n| --- | --- | --- |\n|  |  |  |\n"
            + "\n## Optional Snakemake adoption\n\nsnakemake adoption: deferred\n"
            + "\n## Retained source records\n\n### docs/pse/CONTEXT.md\n\n# Scientific context\n\nPrior retained notes.\n"
        )
        (self.repo / "docs/pse/CONTEXT.md").write_text(context_text, encoding="utf-8")
        # Historical ADR that must never be modified.
        adr = self.repo / "docs/pse/decisions/0001-record.md"
        adr.parent.mkdir(parents=True, exist_ok=True)
        adr_text = "# ADR 0001\n\nHistorical decision.\n"
        adr.write_text(adr_text, encoding="utf-8")
        # 5a. Empty repo-local .codex/hooks.json shell + .claude/settings.json with real user settings.
        (self.repo / ".codex").mkdir(parents=True, exist_ok=True)
        (self.repo / ".codex/hooks.json").write_text(
            json.dumps({"description": "PSE project hooks", "hooks": {}}, indent=2) + "\n",
            encoding="utf-8",
        )
        (self.repo / ".claude").mkdir(parents=True, exist_ok=True)
        (self.repo / ".agents").mkdir()
        (self.repo / ".agents/hooks.json").write_text("{}\n", encoding="utf-8")
        claude_settings = json.dumps({"hooks": {}, "permissions": {"allow": ["Bash(pytest)"]}}, indent=2) + "\n"
        (self.repo / ".claude/settings.json").write_text(claude_settings, encoding="utf-8")
        self._git_commit_all("seed drifted repo")
        # 3. Redundant tracked AGENTS.md (duplicated) + unrelated entries in .git/info/exclude.
        exclude = self.repo / ".git/info/exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text("# local notes\nAGENTS.md\nscratch/local.tmp\n/AGENTS.md\n", encoding="utf-8")
        return context_text, claude_settings

    def test_refresh_preview_detects_all_five_drift_classes_without_mutating(self):
        context_before, claude_settings_before = self._seed_drifted_git_repo()
        agents_before = self.agents()
        exclude_before = (self.repo / ".git/info/exclude").read_text(encoding="utf-8")

        preview_json = run("--repo", str(self.repo), "--refresh", "--json", cwd=self.repo)
        self.assertEqual(0, preview_json.returncode, preview_json.stderr)
        data = json.loads(preview_json.stdout)
        self.assertFalse(data["applied"])
        self.assertTrue(data["has_drift"])
        self.assertEqual([], data["dirty_tracked_files"])
        # Drift class 1: stale AGENTS.md managed block.
        self.assertTrue(data["agents_protocol"]["drift"])
        self.assertEqual("stale", data["agents_protocol"]["block"])
        self.assertEqual("regenerate", data["agents_protocol"]["action"])
        # Drift class 2: missing CLAUDE.md.
        self.assertTrue(data["claude_md"]["drift"])
        self.assertEqual("missing", data["claude_md"]["status"])
        # Drift class 3: redundant tracked AGENTS.md in .git/info/exclude.
        self.assertTrue(data["git_exclude"]["drift"])
        self.assertTrue(data["git_exclude"]["agents_tracked"])
        self.assertEqual(["AGENTS.md", "/AGENTS.md"], data["git_exclude"]["redundant_tracked_agents"])
        self.assertEqual(["/AGENTS.md"], data["git_exclude"]["duplicate_managed_entries"])
        # Drift class 4: unfilled CONTEXT.md stubs, empty glossary row, duplicated Retained source records.
        self.assertTrue(data["context_stubs"]["drift"])
        self.assertIn("unfilled scientific question stub", data["context_stubs"]["placeholders"])
        self.assertTrue(data["context_stubs"]["empty_glossary_rows"])
        self.assertTrue(data["context_stubs"]["duplicated_retained_records"])
        # Drift class 5: empty repo-local hook shell + obsolete Snakemake without Snakefile.
        self.assertTrue(data["hook_shells"]["drift"])
        self.assertEqual([".codex/hooks.json", ".agents/hooks.json"], data["hook_shells"]["empty_hook_shells"])
        self.assertEqual([".claude/settings.json"], data["hook_shells"]["empty_hooks_with_other_settings"])
        self.assertTrue(data["obsolete_snakemake"]["drift"])
        self.assertFalse(data["obsolete_snakemake"]["has_snakefile"])
        self.assertTrue(any("Snakemake" in item or "snakemake" in item for item in data["obsolete_snakemake"]["matches"]))

        # Human-readable preview reports every class and writes nothing.
        preview_text = run("--repo", str(self.repo), "--refresh", cwd=self.repo)
        self.assertEqual(0, preview_text.returncode, preview_text.stderr)
        for snippet in (
            "AGENTS.md managed block: stale",
            "CLAUDE.md @AGENTS.md import: missing",
            "tracked AGENTS.md redundantly listed",
            "unfilled scientific question stub",
            "Retained source records",
            ".codex/hooks.json",
            "obsolete Snakemake boilerplate",
            "install_pse_hooks.py --diagnose",
            "No files were written by this preview.",
        ):
            self.assertIn(snippet, preview_text.stdout)
        self.assertEqual(agents_before, self.agents())
        self.assertEqual(context_before, self.context())
        self.assertEqual(exclude_before, (self.repo / ".git/info/exclude").read_text(encoding="utf-8"))
        self.assertEqual(claude_settings_before, (self.repo / ".claude/settings.json").read_text(encoding="utf-8"))

        # CLAUDE.md without @AGENTS.md is unwired; with @AGENTS.md is current; Snakefile clears Snakemake drift.
        (self.repo / "CLAUDE.md").write_text("# Claude instructions\n", encoding="utf-8")
        unwired = setup.refresh_report(self.repo)
        self.assertTrue(unwired["claude_md"]["drift"])
        self.assertEqual("unwired", unwired["claude_md"]["status"])
        (self.repo / "CLAUDE.md").write_text("# Claude instructions\n\n@AGENTS.md\n", encoding="utf-8")
        (self.repo / "Snakefile").write_text("rule all:\n    input: []\n", encoding="utf-8")
        wired = setup.refresh_report(self.repo)
        self.assertFalse(wired["claude_md"]["drift"])
        self.assertEqual("current", wired["claude_md"]["status"])
        self.assertFalse(wired["obsolete_snakemake"]["drift"])
        self.assertTrue(wired["obsolete_snakemake"]["has_snakefile"])

    def test_refresh_and_detect_preview_authority_of_an_unenrolled_repo_without_writing(self):
        self._init_git_repo()
        self.assertEqual(0, self.approve().returncode)
        for name in ("analyses/old-fit/results/fit.csv", "analyses/old-fit/scripts/fit.py", "analyses/_site/index.html",
                     ".pse-runs/old-fit/1/cases.csv"):
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("1\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text(".pse-runs/\nanalyses/_site/\n", encoding="utf-8")
        self._git_commit_all("brownfield")
        # A force-added scratch file is what the read-only preview must surface.
        add = subprocess.run(["git", "add", "-f", ".pse-runs/old-fit/1/cases.csv"], cwd=self.repo, capture_output=True)
        self.assertEqual(0, add.returncode)
        self._git_commit_all("smuggle scratch")
        before = subprocess.run(["git", "status", "--porcelain", "--ignored"], cwd=self.repo, text=True,
                                capture_output=True).stdout
        files = sorted(path.relative_to(self.repo) for path in (self.repo / "analyses").rglob("*"))

        report = json.loads(run("--repo", str(self.repo), "--refresh", "--json", cwd=self.repo).stdout)
        authority = report["analysis_authority"]
        self.assertEqual(("committed", False, ["analyses/old-fit"]),
                         (authority["footprint"], authority["enrolled"], authority["unenrolled_studies"]))
        self.assertEqual([".pse-runs/old-fit/1/cases.csv"], [item["path"] for item in authority["findings"]])
        self.assertTrue(report["has_drift"])
        steps = "\n".join(report["next_steps"])
        self.assertIn("enroll analyses/old-fit in analyses/authority.json on its next promotion", steps)
        text = run("--repo", str(self.repo), "--refresh", cwd=self.repo).stdout
        self.assertIn("6. Analysis authority: not enrolled", text)
        self.assertIn("unenrolled study folder (enrollment preview): analyses/old-fit", text)
        detected = json.loads(run("--repo", str(self.repo), "--detect", cwd=self.repo).stdout)
        self.assertEqual(authority, detected["analysis_authority"])

        # Fork-local records change only the enrollment advice.
        subprocess.run(["git", "rm", "-rq", "--cached", "docs/pse"], cwd=self.repo, check=True)
        self.assertIn("visible upstream", "\n".join(setup.refresh_report(self.repo)["next_steps"]))
        subprocess.run(["git", "reset", "-q"], cwd=self.repo, check=True)

        self.assertFalse((self.repo / "analyses/authority.json").exists())
        self.assertEqual(files, sorted(path.relative_to(self.repo) for path in (self.repo / "analyses").rglob("*")))
        self.assertEqual(before, subprocess.run(["git", "status", "--porcelain", "--ignored"], cwd=self.repo,
                                                text=True, capture_output=True).stdout)

    def test_nested_brownfield_root_staged_study_and_monorepo_project_scoping(self):
        authority_mod = load_module("check_analysis_authority_setup_test",
                                    ROOT / "plugin/scripts/workflow/check_analysis_authority.py")
        gate = load_module("pse_test_gate_setup_test", ROOT / "plugin/scripts/workflow/pse-test-gate.py")

        # 1. Nested brownfield root (analyses/prototypes/foo) and newly staged study must not trigger false unenrolled warnings.
        self._init_git_repo()
        self.assertEqual(0, self.approve().returncode)
        fit = self.repo / "analyses/prototypes/foo/results/fit.csv"
        fit.parent.mkdir(parents=True, exist_ok=True)
        fit.write_text("x\n1\n", encoding="utf-8")
        doc = {"schema": 1, "studies": {"foo": {
            "root": "analyses/prototypes/foo",
            "supporting": {"fit": {"path": "analyses/prototypes/foo/results/fit.csv", "reader": "notebook"}},
        }}}
        (self.repo / "analyses/authority.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
        self._git_commit_all("enroll brownfield")
        report = setup.refresh_report(self.repo)["analysis_authority"]
        self.assertEqual((True, [], []), (report["enrolled"], report["findings"], report["unenrolled_studies"]))

        # Staging a newly promoted study alongside authority.json before committing stays consistent with HEAD.
        new_fit = self.repo / "analyses/new-study/results/table.csv"
        new_fit.parent.mkdir(parents=True, exist_ok=True)
        new_fit.write_text("x\n2\n", encoding="utf-8")
        doc["studies"]["new"] = {
            "root": "analyses/new-study",
            "supporting": {"table": {"path": "analyses/new-study/results/table.csv", "reader": "notebook"}},
        }
        (self.repo / "analyses/authority.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
        subprocess.run(["git", "add", "analyses/new-study", "analyses/authority.json"], cwd=self.repo, check=True)
        staged_report = setup.refresh_report(self.repo)["analysis_authority"]
        self.assertEqual([], staged_report["unenrolled_studies"])

        # 2. Monorepo nested PSE project scopes Setup and Stop hook checks to the nested project only.
        mono = Path(self.tmp.name) / "monorepo"
        nested = mono / "nested"
        nested.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=mono, check=True)
        (mono / "other/.snakemake").mkdir(parents=True)
        (mono / "other/.snakemake/log").write_text("noise\n", encoding="utf-8")
        (nested / "analyses/fit/results").mkdir(parents=True)
        (nested / "analyses/fit/results/fit.csv").write_text("x\n1\n", encoding="utf-8")
        self.assertEqual(0, run("--repo", str(nested), "--reconcile", "--approve", "--role", "analysis",
                                "--agent-role", ROLE, cwd=nested).returncode)
        subprocess.run(["git", "add", "-A", "-f"], cwd=mono, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                        "commit", "-qm", "monorepo"], cwd=mono, check=True)
        nested_report = setup.refresh_report(nested)["analysis_authority"]
        self.assertEqual((False, [], ["analyses/fit"]),
                         (nested_report["enrolled"], nested_report["findings"], nested_report["unenrolled_studies"]))

        nested_doc = {"schema": 1, "studies": {"fit": {
            "root": "analyses/fit",
            "current": {"intended_use": "Report fit", "review": "PR 5",
                        "artifacts": {"fit": "analyses/fit/results/fit.csv"}, "fingerprint": "pending"},
        }}}
        (nested / "analyses/authority.json").write_text(json.dumps(nested_doc, indent=2), encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=mono, check=True)
        nested_doc["studies"]["fit"]["current"]["fingerprint"] = authority_mod.compute_fingerprint(
            nested, "fit", staged=True, project=nested)
        (nested / "analyses/authority.json").write_text(json.dumps(nested_doc, indent=2), encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=mono, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                        "commit", "-qm", "enroll nested"], cwd=mono, check=True)
        self.assertIsNone(gate.authority_report(nested))

        extra = nested / "analyses/fit/results/option_2.csv"
        extra.write_text("x\n9\n", encoding="utf-8")
        subprocess.run(["git", "add", str(extra)], cwd=mono, check=True)
        hook_msg = gate.authority_report(nested) or ""
        self.assertIn("analyses/fit/results/option_2.csv", hook_msg)
        self.assertNotIn("other/.snakemake/log", hook_msg)

    def test_refresh_approve_refuses_dirty_tracked_tree_unless_allow_dirty(self):
        self._seed_drifted_git_repo()
        # Dirty a tracked file without committing it.
        (self.repo / "docs/pse/README.md").write_text("# Modified tracked file\n", encoding="utf-8")
        agents_before = self.agents()

        # Read-only preview works on dirty repo and reports dirty_tracked_files.
        preview = run("--repo", str(self.repo), "--refresh", "--json", cwd=self.repo)
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertEqual(["docs/pse/README.md"], json.loads(preview.stdout)["dirty_tracked_files"])

        # Apply without --allow-dirty refuses (exit 1) and does not mutate AGENTS.md.
        refused = run("--repo", str(self.repo), "--refresh", "--approve", cwd=self.repo)
        self.assertEqual(1, refused.returncode)
        self.assertIn("dirty working tree", refused.stderr)
        self.assertEqual(agents_before, self.agents())

        # Apply with --allow-dirty succeeds and repairs AGENTS.md so --check-routing passes.
        allowed = run("--repo", str(self.repo), "--refresh", "--approve", "--allow-dirty", cwd=self.repo)
        self.assertEqual(0, allowed.returncode, allowed.stderr)
        self.assertIn("Keep custom investigator notes.", self.agents())
        self.assertEqual(0, self.check().returncode)

    def test_refresh_approve_applies_safe_fixes_and_prunes_only_empty_hook_shells(self):
        context_before, claude_settings_before = self._seed_drifted_git_repo()
        adr_path = self.repo / "docs/pse/decisions/0001-record.md"
        adr_before = adr_path.read_text(encoding="utf-8")

        # 1. Apply without --prune-empty-hooks: updates AGENTS.md and cleans .git/info/exclude, keeps hook shells & user prose.
        applied = run("--repo", str(self.repo), "--refresh", "--approve", "--json", cwd=self.repo)
        self.assertEqual(0, applied.returncode, applied.stderr)
        payload = json.loads(applied.stdout)
        self.assertTrue(payload["applied"])
        self.assertTrue(payload["routing_satisfied"])
        self.assertEqual(["AGENTS.md", "/AGENTS.md"], payload["removed_exclude_entries"])
        self.assertEqual([], payload["pruned_hook_shells"])
        self.assertEqual(0, self.check().returncode)
        self.assertIn("Keep custom investigator notes.", self.agents())
        self.assertEqual("# local notes\nscratch/local.tmp\n", (self.repo / ".git/info/exclude").read_text(encoding="utf-8"))
        self.assertTrue((self.repo / ".codex/hooks.json").is_file())
        self.assertEqual(claude_settings_before, (self.repo / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(context_before, self.context())
        self.assertEqual(adr_before, adr_path.read_text(encoding="utf-8"))

        # 2. Commit AGENTS.md, then run --refresh --approve --prune-empty-hooks.
        self._git_commit_all("apply refresh")
        pruned = run("--repo", str(self.repo), "--refresh", "--approve", "--prune-empty-hooks", "--json", cwd=self.repo)
        self.assertEqual(0, pruned.returncode, pruned.stderr)
        pruned_payload = json.loads(pruned.stdout)
        self.assertEqual([".codex/hooks.json", ".agents/hooks.json"], pruned_payload["pruned_hook_shells"])
        self.assertFalse((self.repo / ".codex/hooks.json").exists())
        self.assertFalse((self.repo / ".agents/hooks.json").exists())
        # .claude/settings.json has real user settings ("permissions") and MUST be preserved verbatim.
        self.assertTrue((self.repo / ".claude/settings.json").is_file())
        self.assertEqual(claude_settings_before, (self.repo / ".claude/settings.json").read_text(encoding="utf-8"))
        # Non-mechanical review items remain guided in next_steps; user prose and historical records stay untouched.
        steps_text = "\n".join(pruned_payload["next_steps"])
        self.assertIn("CLAUDE.md", steps_text)
        self.assertIn("CONTEXT.md", steps_text)
        self.assertIn("Snakemake", steps_text)
        self.assertIn("install_pse_hooks.py --diagnose", steps_text)
        self.assertEqual(context_before, self.context())
        self.assertEqual(adr_before, adr_path.read_text(encoding="utf-8"))

    def test_refresh_rejects_reconcile_override_flags(self):
        self._seed_drifted_git_repo()
        for extra in (
            ("--role", "tool"),
            ("--agent-role", "override role"),
            ("--responsibilities", "override paragraph"),
            ("--source-data-adoption", "zotero"),
            ("--optional", "methods"),
        ):
            res = run("--repo", str(self.repo), "--refresh", "--approve", *extra, cwd=self.repo)
            self.assertNotEqual(0, res.returncode, extra)
            self.assertIn("belong to --reconcile, not --refresh", res.stderr)

    def test_refresh_reports_missing_core_readme_and_keeps_routing_satisfied_false(self):
        self._seed_drifted_git_repo()
        (self.repo / "docs/pse/README.md").unlink()
        self._git_commit_all("remove core readme")

        preview = run("--repo", str(self.repo), "--refresh", cwd=self.repo)
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertIn("missing core record: docs/pse/README.md", preview.stdout)
        self.assertIn("Scaffold missing core scientific record(s)", preview.stdout)

        applied = run("--repo", str(self.repo), "--refresh", "--approve", "--json", cwd=self.repo)
        self.assertEqual(0, applied.returncode, applied.stderr)
        payload = json.loads(applied.stdout)
        self.assertFalse(payload["routing_satisfied"])
        self.assertFalse(payload["after"]["agents_protocol"]["targets"]["docs/pse/README.md"])
        self.assertIn("docs/pse/README.md", "\n".join(payload["next_steps"]))

    def test_refresh_recreating_missing_agents_block_preserves_persisted_source_adoption(self):
        self.assertEqual(
            0,
            self.approve("--agent-role", ROLE, "--responsibilities", DUTIES, "--source-data-adoption", "zotero").returncode,
        )
        # Remove the managed block, leaving only a legacy pointer paragraph while CONTEXT.md keeps zotero adoption.
        (self.repo / "AGENTS.md").write_text(
            "# Project\n\nUse the installed PSE skills and read docs/pse/CONTEXT.md.\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=self.repo, check=True)
        self._git_commit_all("seed legacy pointer with persisted zotero adoption")

        applied = run("--repo", str(self.repo), "--refresh", "--approve", "--json", cwd=self.repo)
        self.assertEqual(0, applied.returncode, applied.stderr)
        payload = json.loads(applied.stdout)
        self.assertTrue(payload["routing_satisfied"])
        self.assertIn("Use the source/data adoption recorded in `docs/pse/CONTEXT.md`.", self.agents())
        self.assertEqual(0, self.check().returncode)

    def test_refresh_strips_retired_execution_mode_and_delegation_boilerplate(self):
        self._init_git_repo()
        self.assertEqual(0, self.approve("--agent-role", ROLE, "--responsibilities", DUTIES).returncode)
        current_agents = self.agents()
        retired = (
            "PSE execution mode: direct.\n\n"
            "Use native host delegation for bounded independent work when useful. The\n"
            "current task remains accountable for the result.\n\n"
        )
        old_agents = current_agents.replace(
            f"{END}\n\n",
            f"{END}\n\n{retired}",
            1,
        ) + "\nKeep custom investigator notes.\n"
        (self.repo / "AGENTS.md").write_text(old_agents, encoding="utf-8")
        self._git_commit_all("seed old template agents")

        preview = run("--repo", str(self.repo), "--refresh", "--json", cwd=self.repo)
        self.assertEqual(0, preview.returncode, preview.stderr)
        preview_data = json.loads(preview.stdout)
        self.assertTrue(preview_data["agents_protocol"]["drift"])
        self.assertEqual("regenerate", preview_data["agents_protocol"]["action"])
        self.assertEqual(old_agents, self.agents())

        applied = run("--repo", str(self.repo), "--refresh", "--approve", "--json", cwd=self.repo)
        self.assertEqual(0, applied.returncode, applied.stderr)
        payload = json.loads(applied.stdout)
        self.assertTrue(payload["routing_satisfied"])
        refreshed = self.agents()
        self.assertNotIn("PSE execution mode", refreshed)
        self.assertNotIn("Use native host delegation", refreshed)
        self.assertIn("Keep custom investigator notes.", refreshed)
        self.assertEqual(current_agents + "\nKeep custom investigator notes.\n", refreshed)
        self.assertEqual(0, self.check().returncode)

    def test_refresh_strips_retired_boilerplate_preserving_fenced_blank_lines(self):
        self._init_git_repo()
        self.assertEqual(0, self.approve("--agent-role", ROLE, "--responsibilities", DUTIES).returncode)
        current_agents = self.agents()
        fenced_notes = (
            "\n## Investigator example\n\n"
            "```python\n"
            "alpha = 1\n"
            "\n"
            "\n"
            "beta = 2\n"
            "```\n"
        )
        retired = (
            "PSE execution mode: direct.\n\n"
            "Use native host delegation for bounded independent work when useful. The\n"
            "current task remains accountable for the result.\n\n"
        )
        old_agents = current_agents.replace(f"{END}\n\n", f"{END}\n\n{retired}", 1) + fenced_notes
        (self.repo / "AGENTS.md").write_text(old_agents, encoding="utf-8")
        self._git_commit_all("seed agents with retired boilerplate and fenced blank lines")

        applied = run("--repo", str(self.repo), "--refresh", "--approve", "--json", cwd=self.repo)
        self.assertEqual(0, applied.returncode, applied.stderr)
        refreshed = self.agents()
        self.assertNotIn("PSE execution mode", refreshed)
        self.assertNotIn("Use native host delegation", refreshed)
        self.assertEqual(current_agents + fenced_notes, refreshed)
        self.assertIn("alpha = 1\n\n\nbeta = 2\n", refreshed)

    def test_legacy_cse_block_is_replaced_in_place_by_refresh_and_reconcile(self):
        self._init_git_repo()
        self.assertEqual(
            0,
            self.approve("--agent-role", ROLE, "--responsibilities", DUTIES, "--source-data-adoption", "zotero").returncode,
        )
        block = self.block(self.agents())
        self.assertIn(ADOPTION_POINTER, block)
        intro = "# My project\n\nRead the build notes first.\n\n"
        notes = (
            "## Investigator notes\n\n"
            "The retired `CSE execution mode: direct.` paragraph is explained here.\n\n"
            "```markdown\nCSE execution mode: direct.\n\n\nbeta = 2\n```\n"
        )
        legacy_block = block.replace("PSE", "CSE").replace("pse:", "cse:")
        legacy = f"{intro}{legacy_block}\n\nCSE execution mode: baton.\n\n{notes}"
        path = self.repo / "AGENTS.md"
        path.write_text(legacy, encoding="utf-8")
        self._git_commit_all("seed legacy CSE block")
        self.assertIn("Managed PSE Protocol block: stale", self.check().stdout)

        for mode in (("--refresh",), ("--reconcile", "--role", "analysis")):
            with self.subTest(mode=mode[0]):
                path.write_text(legacy, encoding="utf-8")
                preview = run("--repo", str(self.repo), *mode, cwd=self.repo)
                self.assertEqual(0, preview.returncode, preview.stderr)
                self.assertEqual(legacy, self.agents())
                applied = run("--repo", str(self.repo), *mode, "--approve", cwd=self.repo)
                self.assertEqual(0, applied.returncode, applied.stderr)
                self.assertEqual(f"{intro}{block}\n\n{notes}", self.agents())
                self.assertEqual(0, self.check().returncode)

        for broken in (f"{legacy}\n{block}\n", legacy.replace("CSE:END", "PSE:END")):
            path.write_text(broken, encoding="utf-8")
            refused = self.approve()
            self.assertEqual(1, refused.returncode)
            self.assertIn("duplicate or unmatched", refused.stderr)
            self.assertEqual(broken, self.agents())


    def _git(self, *args: str) -> str:
        res = subprocess.run(["git", *args], cwd=self.repo, text=True, capture_output=True, check=False)
        self.assertEqual(0, res.returncode, res.stderr)
        return res.stdout

    def test_fork_local_setup_keeps_every_pse_file_out_of_upstream(self):
        self._init_git_repo()
        (self.repo / "README.md").write_text("# Upstream library\n", encoding="utf-8")
        (self.repo / "CLAUDE.md").write_text("Upstream maintainer notes.\n", encoding="utf-8")
        self._git_commit_all("upstream")
        tracked = self._git("ls-files")

        preview = run("--repo", str(self.repo), "--reconcile", "--fork-local", "--role", "analysis", cwd=self.repo)
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertIn("Would add to .git/info/exclude", preview.stdout)
        self.assertFalse((self.repo / "docs").exists())

        for _ in range(2):  # a rerun adds no duplicate exclude entries
            applied = self.approve("--fork-local", "--agent-role", ROLE)
            self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertTrue((self.repo / "docs/pse/CONTEXT.md").is_file())
        self.assertIn(BEGIN, self.agents())
        self.assertEqual("", self._git("status", "--porcelain", "--untracked-files=all"))
        self.assertEqual(tracked, self._git("ls-files"))
        self.assertEqual("Upstream maintainer notes.\n", (self.repo / "CLAUDE.md").read_text(encoding="utf-8"))
        exclude = (self.repo / ".git/info/exclude").read_text(encoding="utf-8").splitlines()
        for entry in ("/AGENTS.md", "/docs/pse", "/.claude/settings.json"):
            self.assertEqual(1, exclude.count(entry), entry)
        self.assertNotIn("/CLAUDE.md", exclude)  # tracked upstream: excluding it would hide nothing
        refresh = run("--repo", str(self.repo), "--refresh", cwd=self.repo)
        self.assertIn(".git/info/exclude: clean", refresh.stdout)

    def test_fork_local_setup_refuses_to_modify_tracked_upstream_guidance(self):
        self._init_git_repo()
        (self.repo / "AGENTS.md").write_text("# Upstream agent guidance\n", encoding="utf-8")
        self._git_commit_all("upstream")
        refused = self.approve("--fork-local", "--agent-role", ROLE)
        self.assertEqual(1, refused.returncode)
        self.assertIn("will not modify tracked upstream files: AGENTS.md", refused.stderr)
        self.assertEqual("# Upstream agent guidance\n", self.agents())
        self.assertFalse((self.repo / "docs").exists())
        self.assertEqual("", self._git("status", "--porcelain", "--untracked-files=all"))

    def test_existing_block_reports_the_project_data_adoption_context_declares(self):
        from pse_hook_common import block_adoption

        applied = self.approve("--agent-role", ROLE, "--source-data-adoption", "project-data")
        self.assertEqual(0, applied.returncode, applied.stderr)
        block = self.block(self.agents())
        self.assertEqual("project-data", block_adoption(block, self.context()))
        self.assertIsNone(block_adoption(block.replace(ADOPTION_POINTER, ""), self.context()))
        self.assertEqual(0, self.check().returncode)


    def legacy_configured_repository(self) -> None:
        """A repository configured before the rename: docs/scientific/, no PSE settings, tracked."""
        from pse_hook_common import render_protocol

        self._init_git_repo()
        records = self.repo / "docs/scientific"
        records.mkdir(parents=True)
        (records / "README.md").write_text("# Scientific project records\n", encoding="utf-8")
        (records / "CONTEXT.md").write_text(
            f"# Scientific context\n\nrepository role: analysis\n\n## Agent role\n\nagent role: {ROLE}\n\n{DUTIES}\n\n"
            "## Question and intended use\n\nCooling rate.\n", encoding="utf-8")
        block = render_protocol("analysis", ROLE, DUTIES, records="docs/scientific")
        (self.repo / "AGENTS.md").write_text(f"# Project\n\n{block}\n", encoding="utf-8")
        (self.repo / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
        (self.repo / "NOTES.md").write_text("See docs/scientific/CONTEXT.md for the question.\n", encoding="utf-8")
        self._git_commit_all("configured before the rename")

    def test_legacy_records_directory_passes_routing_and_refresh_without_drift(self):
        self.legacy_configured_repository()
        self.assertEqual(0, self.check().returncode, self.check().stdout)
        report = json.loads(run("--repo", str(self.repo), "--refresh", "--json", cwd=self.repo).stdout)
        self.assertFalse(report["has_drift"], report)
        self.assertEqual("docs/scientific", report["records_dir"])
        self.assertEqual("ready", report["records_migration"]["status"])
        self.assertTrue(any("--migrate-records-dir" in step for step in report["next_steps"]))
        self.assertFalse((self.repo / "docs/pse").exists())
        # Reconcile keeps writing to the legacy directory rather than splitting the records.
        applied = self.approve("--packs", "core,study")
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertFalse((self.repo / "docs/pse").exists())
        self.assertIn("pse packs: core,study", (self.repo / "docs/scientific/CONTEXT.md").read_text())

    def test_migrate_records_dir_previews_then_moves_tracked_and_untracked_records(self):
        self.legacy_configured_repository()
        (self.repo / "docs/scientific/scratch.md").write_text("Untracked note.\n", encoding="utf-8")
        before = self._git("status", "--porcelain")
        preview = run("--repo", str(self.repo), "--refresh", "--migrate-records-dir", cwd=self.repo)
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertIn("No files were written by this preview.", preview.stdout)
        self.assertIn("NOTES.md", preview.stdout)
        self.assertEqual(before, self._git("status", "--porcelain"))
        self.assertFalse((self.repo / "docs/pse").exists())

        applied = run("--repo", str(self.repo), "--refresh", "--migrate-records-dir", "--approve", "--json", cwd=self.repo)
        self.assertEqual(0, applied.returncode, applied.stderr)
        result = json.loads(applied.stdout)
        self.assertTrue(result["applied"])
        self.assertFalse((self.repo / "docs/scientific").exists())
        self.assertEqual("Untracked note.\n", (self.repo / "docs/pse/scratch.md").read_text())
        status = self._git("status", "--porcelain")
        self.assertIn("R  docs/scientific/CONTEXT.md -> docs/pse/CONTEXT.md", status)
        self.assertIn("?? docs/pse/scratch.md", status)
        self.assertIn("`docs/pse/CONTEXT.md`", self.agents())
        self.assertNotIn("docs/scientific", self.agents())
        self.assertEqual(["NOTES.md"], result["mentions"])  # user prose is listed, never rewritten
        self.assertIn("docs/scientific/CONTEXT.md", (self.repo / "NOTES.md").read_text())
        self.assertEqual(0, self.check().returncode)

    def test_migrate_records_dir_in_a_local_footprint_updates_the_exclude_entry(self):
        self._init_git_repo()
        (self.repo / "README.md").write_text("# Upstream library\n", encoding="utf-8")
        self._git_commit_all("upstream")
        (self.repo / "docs/scientific").mkdir(parents=True)
        self.assertEqual(0, self.approve("--footprint", "local").returncode)
        exclude = self.repo / ".git/info/exclude"
        self.assertIn("/docs/scientific", exclude.read_text().splitlines())
        applied = run("--repo", str(self.repo), "--refresh", "--migrate-records-dir", "--approve", cwd=self.repo)
        self.assertEqual(0, applied.returncode, applied.stderr)
        lines = exclude.read_text().splitlines()
        self.assertIn("/docs/pse", lines)
        self.assertNotIn("/docs/scientific", lines)
        self.assertTrue((self.repo / "docs/pse/CONTEXT.md").is_file())
        self.assertEqual("", self._git("status", "--porcelain", "--untracked-files=all"))

    def test_migrate_records_dir_reports_split_brain_and_changes_nothing(self):
        self.legacy_configured_repository()
        (self.repo / "docs/pse").mkdir()
        (self.repo / "docs/pse/README.md").write_text("# New\n", encoding="utf-8")
        result = run("--repo", str(self.repo), "--refresh", "--migrate-records-dir", "--approve", cwd=self.repo)
        self.assertEqual(1, result.returncode)
        self.assertIn("split-brain", result.stdout)
        self.assertTrue((self.repo / "docs/scientific/CONTEXT.md").is_file())
        self.assertEqual("# New\n", (self.repo / "docs/pse/README.md").read_text())

    def detect(self, home: Path) -> dict:
        result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(self.repo), "--detect"], cwd=self.repo,
                                text=True, capture_output=True, check=False, env={**os.environ, "HOME": str(home)})
        self.assertEqual(0, result.returncode, result.stderr)
        return json.loads(result.stdout)

    def test_detect_recommends_skills_only_for_an_upstream_ecosystem_repository(self):
        home = Path(self.tmp.name + "-home")
        self.addCleanup(shutil.rmtree, home, True)
        (home / ".claude/skills/prommis-flowsheet").mkdir(parents=True)
        self._init_git_repo()
        self._git("remote", "add", "origin", "https://github.com/IDAES/idaes-pse.git")
        (self.repo / ".github").mkdir()
        (self.repo / ".github/PULL_REQUEST_TEMPLATE.md").write_text(
            "## Checklist\n\n- [ ] I disclosed any use of LLMs or generative AI tools.\n", encoding="utf-8")
        (self.repo / "pyproject.toml").write_text(
            '[project]\nname = "idaes-pse"\ndependencies = ["pyomo>=6.7", "numpy"]\n', encoding="utf-8")
        self._git_commit_all("upstream")
        facts = self.detect(home)
        self.assertEqual("skills-only", facts["recommended_footprint"])
        self.assertEqual(["core", "idaes"], facts["recommended_packs"])
        self.assertEqual(["pse"], facts["recommended_plugins"])
        self.assertEqual(["IDAES"], facts["ecosystem_orgs"])
        self.assertTrue(facts["pr_template_llm_disclosure"])
        self.assertEqual(["idaes", "pyomo"], facts["python_stack"])
        self.assertEqual(["prommis-flowsheet"], facts["prommis_skills"])
        self.assertFalse(facts["tracks_agents_md"])
        self.assertEqual(sys.platform, facts["os"])

        exclude = self.repo / ".git/info/exclude"
        before = (self._git("status", "--porcelain", "--untracked-files=all"), exclude.read_bytes())
        applied = self.approve("--footprint", "skills-only")
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertIn("skills-only", applied.stdout)
        self.assertEqual(before, (self._git("status", "--porcelain", "--untracked-files=all"), exclude.read_bytes()))
        self.assertFalse((self.repo / "docs").exists())

    def test_detect_recommends_committed_records_for_a_standalone_repository(self):
        self._init_git_repo()
        (self.repo / "paper.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
        facts = self.detect(Path(self.tmp.name))
        self.assertEqual("committed", facts["recommended_footprint"])
        self.assertEqual(["core"], facts["recommended_packs"])
        self.assertEqual(["pse", "pse-visualize"], facts["recommended_plugins"])
        self.assertTrue(facts["latex"])

    def test_switching_footprint_to_skills_only_never_deletes_records(self):
        self.assertEqual(0, self.approve("--agent-role", ROLE).returncode)
        before = {path: path.read_bytes() for path in self.repo.rglob("*") if path.is_file()}
        switched = self.approve("--footprint", "skills-only")
        self.assertEqual(0, switched.returncode, switched.stderr)
        self.assertIn("existing records under docs/pse/ are kept", switched.stdout)
        self.assertEqual(before, {path: path.read_bytes() for path in self.repo.rglob("*") if path.is_file()})

    def test_pack_scoping_and_skill_overrides_render_without_false_drift(self):
        from pse_hook_common import resolve_pack_skills

        applied = self.approve("--packs", "core,study", "--include-skills", "idaes", "--exclude-skills", "audit")
        self.assertEqual(0, applied.returncode, applied.stderr)
        context = self.context()
        for line in ("pse packs: core,study", "pse include skills: idaes", "pse exclude skills: audit"):
            self.assertIn(line, context)
        block = self.block(self.agents())
        named = set(__import__("re").findall(r"(?<![\w-])pse:([a-z][a-z-]*)", block))
        self.assertEqual(resolve_pack_skills(["core", "study"], ["idaes"], ["audit"]), named)
        self.assertEqual(0, self.check().returncode)
        report = json.loads(run("--repo", str(self.repo), "--refresh", "--json", cwd=self.repo).stdout)
        self.assertFalse(report["agents_protocol"]["drift"], report["agents_protocol"])
        # Removing the line returns to every pack.
        self.assertEqual(0, self.approve("--packs", "", "--include-skills", "", "--exclude-skills", "").returncode)
        self.assertNotIn("pse packs:", self.context())
        self.assertIn("pse:audit", self.agents())
        refused = self.approve("--packs", "core,figure")
        self.assertEqual(1, refused.returncode)
        self.assertIn("unknown PSE pack: figure", refused.stderr)

    def test_legacy_companion_packs_refresh_with_one_advisory_and_zero_stop_hook_drift(self):
        """Acceptance check A6: `pse packs: core,writing,figures` refreshes to core-only + 1 advisory + zero Stop drift."""
        self._init_git_repo()
        self.assertEqual(0, self.approve("--agent-role", ROLE, "--packs", "core").returncode)
        context_path = self.repo / "docs/pse/CONTEXT.md"
        context_path.write_text(
            context_path.read_text(encoding="utf-8").replace("pse packs: core", "pse packs: core,writing,figures"),
            encoding="utf-8",
        )
        # Write an old pre-split block so `--refresh --approve` refreshes it to core-only.
        (self.repo / "AGENTS.md").write_text(f"{BEGIN}\n{PRE_FEATURE_PROTOCOL}\n{END}\n", encoding="utf-8")
        self._git_commit_all("legacy packs")

        refreshed = run("--repo", str(self.repo), "--refresh", "--approve", "--json", cwd=self.repo)
        self.assertEqual(0, refreshed.returncode, refreshed.stderr)
        payload = json.loads(refreshed.stdout)
        self.assertEqual(1, len(payload["advisories"]), payload["advisories"])
        self.assertIn("writing, figures", payload["advisories"][0])
        named = set(__import__("re").findall(r"(?<![\w-])pse:([a-z][a-z-]*)", self.block(self.agents())))
        self.assertEqual({"setup", "diagnose", "build", "review", "research"}, named)

        # Next refresh and next Stop hook run report zero drift.
        second = json.loads(run("--repo", str(self.repo), "--refresh", "--json", cwd=self.repo).stdout)
        self.assertFalse(second["agents_protocol"]["drift"], second["agents_protocol"])
        transcript = self.repo / "session.jsonl"
        transcript.write_text("", encoding="utf-8")
        gate = subprocess.run(
            [sys.executable, str(ROOT / "plugin/scripts/workflow/pse-test-gate.py"), "Stop"],
            cwd=self.repo,
            env={**os.environ, "HOME": str(self.repo)},
            input=json.dumps({"cwd": str(self.repo), "session_id": "a6-next-run", "transcript_path": str(transcript)}),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, gate.returncode, gate.stderr)
        self.assertEqual("", gate.stdout.strip())

    def test_hybrid_role_rigor_and_prose_gate_settings_are_recorded(self):
        applied = self.approve("--workflow-rigor", "gated", "--prose-gate", "advisory", role="hybrid")
        self.assertEqual(0, applied.returncode, applied.stderr)
        context = self.context()
        self.assertIn("repository role: hybrid", context)
        self.assertEqual(1, context.count("workflow rigor:"))
        self.assertIn("## PSE settings\n\nworkflow rigor: gated\nprose gate: advisory\n", context)
        self.assertIn("**Repository role:** hybrid.", self.agents())
        self.assertNotIn("**Agent role:**", self.agents())
        self.assertEqual(0, self.check().returncode)
        # A later pass that omits the settings keeps them.
        self.assertEqual(0, self.approve(role="hybrid").returncode)
        self.assertEqual(context, self.context())

    def test_instruction_targets_write_thin_pointers_and_preserve_existing_guidance(self):
        (self.repo / "GEMINI.md").write_text("# Gemini\n\nKeep this.\n", encoding="utf-8")
        for _ in range(2):  # a rerun adds no second pointer
            applied = self.approve("--instruction-targets", "claude,copilot,cursor,gemini")
            self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertEqual("@AGENTS.md\n", (self.repo / "CLAUDE.md").read_text())
        gemini = (self.repo / "GEMINI.md").read_text()
        self.assertTrue(gemini.startswith("# Gemini\n\nKeep this.\n\n"))
        self.assertEqual(1, gemini.count("AGENTS.md"))
        for path in (".github/copilot-instructions.md", ".cursor/rules/pse.mdc"):
            self.assertIn("root `AGENTS.md`", (self.repo / path).read_text())
        self.assertIn("alwaysApply: true", (self.repo / ".cursor/rules/pse.mdc").read_text())
        self.assertIn(BEGIN, self.agents())

    def test_instruction_target_none_writes_records_only(self):
        applied = self.approve("--instruction-targets", "none")
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertFalse((self.repo / "AGENTS.md").exists())
        self.assertTrue((self.repo / "docs/pse/CONTEXT.md").is_file())
        self.assertEqual(1, self.approve("--instruction-targets", "none,claude").returncode)

    def test_recorded_instruction_target_none_is_not_drift_until_retracted(self):
        gate = load_module("pse_test_gate", ROOT / "plugin/scripts/workflow/pse-test-gate.py")
        context = self.repo / "docs/pse/CONTEXT.md"
        for footprint in ("committed", "local"):
            with self.subTest(footprint=footprint):
                shutil.rmtree(self.repo)
                self.repo.mkdir()
                subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
                applied = self.approve("--footprint", footprint, "--instruction-targets", "none")
                self.assertEqual(0, applied.returncode, applied.stderr)
                self.assertIn("## PSE settings", self.context())
                self.assertIn("\ninstruction targets: none\n", self.context())
                # A later pass that omits the choice keeps it.
                self.assertEqual(0, self.approve("--footprint", footprint).returncode)
                self.assertFalse((self.repo / "AGENTS.md").exists())
                routed = self.check()
                self.assertEqual(0, routed.returncode, routed.stdout + routed.stderr)
                report = setup.refresh_report(self.repo)
                self.assertEqual("opted-out", report["agents_protocol"]["block"])
                self.assertFalse(report["agents_protocol"]["drift"])
                self.assertFalse(report["claude_md"]["drift"])
                setup.apply_refresh(self.repo, allow_dirty=True)
                self.assertFalse((self.repo / "AGENTS.md").exists())
                self.assertIsNone(gate.setup_report(self.repo, context))

        self.assertEqual(0, self.approve("--instruction-targets", "agents").returncode)
        self.assertNotIn("instruction targets", self.context())
        self.block(self.agents())
        (self.repo / "AGENTS.md").unlink()
        self.assertEqual(1, self.check().returncode)
        self.assertIsNotNone(gate.setup_report(self.repo, context))

    def test_local_footprint_excludes_every_instruction_target_and_refuses_tracked_ones(self):
        self._init_git_repo()
        (self.repo / "README.md").write_text("# Upstream library\n", encoding="utf-8")
        self._git_commit_all("upstream")
        applied = self.approve("--footprint", "local", "--instruction-targets", "claude,copilot,cursor,gemini")
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertEqual("", self._git("status", "--porcelain", "--untracked-files=all"))
        exclude = (self.repo / ".git/info/exclude").read_text().splitlines()
        for entry in ("/AGENTS.md", "/CLAUDE.md", "/GEMINI.md", "/.github/copilot-instructions.md",
                      "/.cursor/rules/pse.mdc", "/docs/pse"):
            self.assertIn(entry, exclude)

        other = Path(self.tmp.name) / "tracked-gemini"
        other.mkdir()
        self.repo = other
        self._init_git_repo()
        (other / "GEMINI.md").write_text("# Upstream Gemini notes\n", encoding="utf-8")
        self._git_commit_all("upstream")
        refused = self.approve("--footprint", "local", "--instruction-targets", "gemini")
        self.assertEqual(1, refused.returncode)
        self.assertIn("will not modify tracked upstream files: GEMINI.md", refused.stderr)
        self.assertEqual("# Upstream Gemini notes\n", (other / "GEMINI.md").read_text())
        self.assertFalse((other / "docs").exists())


class UserAgentsFilesTests(unittest.TestCase):
    def test_setup_and_refresh_leave_a_user_role_models_file_or_link_alone(self):
        for kind in ("file", "dangling link"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                repo, home = Path(directory) / "repo", Path(directory) / "home"
                own = repo / ".agents/role-models.json"
                own.parent.mkdir(parents=True)
                home.mkdir()
                if kind == "file":
                    own.write_text('{"mine": true}\n', encoding="utf-8")
                else:
                    own.symlink_to(home / "gone.json")
                subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
                exclude = repo / ".git/info/exclude"
                exclude.write_text("/.agents/role-models.json\n/.agents/role-models.json\n", encoding="utf-8")
                before = exclude.read_text(encoding="utf-8")
                with mock.patch.dict(os.environ, {"HOME": str(home)}):
                    for arguments in (("--reconcile", "--approve", "--role", "analysis", "--agent-role", ROLE),
                                      ("--refresh", "--approve", "--allow-dirty")):
                        applied = run("--repo", str(repo), *arguments, cwd=repo)
                        self.assertEqual(0, applied.returncode, applied.stderr)
                        self.assertNotIn("role-models", applied.stdout)
                if kind == "file":
                    self.assertFalse(own.is_symlink())
                    self.assertEqual('{"mine": true}\n', own.read_text(encoding="utf-8"))
                else:
                    self.assertEqual(str(home / "gone.json"), os.readlink(own))
                self.assertEqual(before, exclude.read_text(encoding="utf-8"))
                self.assertEqual([], list(home.iterdir()))


if __name__ == "__main__":
    unittest.main()
