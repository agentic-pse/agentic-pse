from __future__ import annotations

from itertools import combinations
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
sys.path.insert(0, str(PLUGIN / "scripts/workflow"))
from pse_hook_common import legacy_pack_advisory, load_packs, render_protocol, resolve_pack_skills  # noqa: E402

PACKS = load_packs()["packs"]
OPTIONAL = [name for name, pack in PACKS.items() if pack["default"] != "always"]
ARGUMENTS = ("analysis", "numerical scientist", "Own the evidence.", "zotero")


def named_skills(text: str) -> set[str]:
    return set(re.findall(r"(?<![\w-])pse:([a-z][a-z-]*)", text))


class PackTests(unittest.TestCase):
    def test_every_skill_belongs_to_exactly_one_pack(self):
        members = [skill for pack in PACKS.values() for skill in pack["skills"]]
        self.assertEqual(sorted(path.name for path in (PLUGIN / "skills").iterdir()), sorted(members))
        for name, pack in PACKS.items():
            self.assertLessEqual({"label", "description", "default", "skills"}, set(pack), name)
            self.assertLessEqual(set(pack), {"label", "description", "default", "skills", "routing_line"}, name)
            if "routing_line" in pack:
                self.assertEqual(set(pack["skills"]), named_skills(pack["routing_line"]), name)
            self.assertIn(pack["default"], {"always", "auto", "opt-in"}, name)
        for item in load_packs()["partial_lines"]:
            self.assertEqual(set(item["skills"]), named_skills(item["text"]), item["text"])
        for skill, assets in load_packs().get("extra_assets", {}).items():
            self.assertIn(skill, members)
            for asset in assets:
                self.assertTrue((PLUGIN / asset).exists(), f"{skill}: {asset}")

    def test_undeclared_and_full_pack_repositories_render_the_same_bytes(self):
        golden = (ROOT / "tests/fixtures/packs/full-protocol.md").read_bytes().rstrip(b"\n")
        for packs in (None, [name for name in OPTIONAL if PACKS[name]["default"] != "auto"]):
            with self.subTest(packs=packs):
                self.assertEqual(golden, render_protocol(*ARGUMENTS, packs=packs).encode())

    def test_enabled_auto_packs_add_only_their_routing_line(self):
        line = f"- {PACKS['idaes']['routing_line']}"
        partial = next(
            f"- {item['text']}" for item in load_packs()["partial_lines"] if item["skills"] == ["idaes"]
        )
        undeclared = render_protocol(*ARGUMENTS, packs=None)
        self.assertNotIn(line, undeclared)
        enabled = render_protocol(*ARGUMENTS, packs=["core", "idaes"]).splitlines()
        self.assertIn(line, enabled)
        self.assertNotIn(partial, enabled)
        for kwargs in ({"packs": ["core"]}, {}):
            with self.subTest(**kwargs):
                block = render_protocol(*ARGUMENTS, include_skills=["idaes"], **kwargs)
                lines = block.splitlines()
                self.assertIn(partial, lines)
                self.assertNotIn(line, lines)
                self.assertEqual({"idaes"}, named_skills(block) & set(PACKS["idaes"]["skills"]))

        excluded = render_protocol(*ARGUMENTS, packs=["core", "idaes"], exclude_skills=["idaes"])
        self.assertNotIn(line, excluded.splitlines())
        self.assertNotIn(partial, excluded.splitlines())
        individual = [row for row in excluded.splitlines() if "pse:idaes" in row]
        self.assertCountEqual(
            [named_skills(row) for row in individual],
            [{skill} for skill in PACKS["idaes"]["skills"] if skill != "idaes"],
        )
        everything = render_protocol(*ARGUMENTS, packs=list(PACKS))
        self.assertEqual(undeclared, everything.replace(f"\n{line}", ""))

    def test_every_pack_subset_names_exactly_its_enabled_skills(self):
        for size in range(len(OPTIONAL) + 1):
            for subset in combinations(OPTIONAL, size):
                packs = ["core", *subset]
                with self.subTest(packs=packs):
                    block = render_protocol(*ARGUMENTS, packs=packs)
                    self.assertEqual(resolve_pack_skills(packs), named_skills(block))
                    self.assertNotIn("\n\n\n", block)
                    self.assertIn("Companion plugins (`pse-visualize` and `pse-sources`)", block)
                    self.assertEqual("study" in packs, "retrospective.md" in block)

    def test_core_is_always_on_and_unknown_packs_are_rejected(self):
        self.assertEqual(set(PACKS["core"]["skills"]), resolve_pack_skills([]))
        with self.assertRaisesRegex(ValueError, "unknown PSE pack: figure"):
            render_protocol(*ARGUMENTS, packs=["figure"])

    def test_legacy_companion_packs_and_skills_are_ignored_with_one_advisory(self):
        self.assertEqual(
            resolve_pack_skills(["core"]),
            resolve_pack_skills(["core", "writing", "figures", "sources"], include=["plot", "zotero"]),
        )
        advisory = legacy_pack_advisory(["core", "writing", "figures"], include=["plot"])
        self.assertIsNotNone(advisory)
        self.assertIn("writing, figures", advisory)
        self.assertIn("pse-visualize", advisory)
        self.assertIsNone(legacy_pack_advisory(["core", "study"], include=["idaes"]))

    def test_undeclared_repositories_leave_auto_packs_off(self):
        import pse_hook_common

        manifest = load_packs()
        manifest["packs"]["idaes"] = {"label": "IDAES", "description": "", "default": "auto", "skills": ["idaes"]}
        with mock.patch.object(pse_hook_common, "load_packs", return_value=manifest):
            self.assertNotIn("idaes", resolve_pack_skills(None))
            self.assertIn("idaes", resolve_pack_skills(["core", "idaes"]))
            routes = "pse:idaes — upstream ecosystem\npse:setup — set up"
            self.assertEqual("pse:setup — set up", pse_hook_common.scope_lines(routes, None))
            self.assertEqual(routes, pse_hook_common.scope_lines(routes, ["core", "idaes"]))

    def test_skill_overrides_route_an_individually_enabled_skill(self):
        block = render_protocol("analysis", None, packs=["core"], include_skills=["data"], exclude_skills=["research"])
        self.assertEqual(resolve_pack_skills(["core"], ["data"], ["research"]), named_skills(block))
        with self.assertRaisesRegex(ValueError, "unknown PSE skill: plots"):
            resolve_pack_skills(["core"], ["plots"])

    def test_repository_text_naming_a_disabled_skill_is_kept(self):
        block = render_protocol("analysis", "scientist", "Run pse:data by hand.", packs=["core"])
        self.assertIn("Run pse:data by hand.", block)

    def test_installed_hook_runtime_scopes_packs_without_the_plugin(self):
        with tempfile.TemporaryDirectory() as home:
            subprocess.run(
                [
                    sys.executable,
                    str(PLUGIN / "scripts/workflow/install_pse_hooks.py"),
                    "--home",
                    home,
                    "--agent",
                    "claude",
                    "--user",
                ],
                check=True,
                capture_output=True,
            )
            runtime = Path(home) / ".local/share/pse/hooks"
            code = (
                "import json, sys; sys.path.insert(0, sys.argv[1]); import pse_hook_common as c; "
                "print(json.dumps(c.render_protocol('analysis', 'scientist', packs=['core', 'study'])))"
            )
            result = subprocess.run(
                [sys.executable, "-c", code, str(runtime)],
                check=True,
                capture_output=True,
                text=True,
                cwd=home,
            )
            self.assertEqual(
                render_protocol("analysis", "scientist", packs=["core", "study"]),
                json.loads(result.stdout),
            )

    def test_flat_core_only_setup_refresh_emits_only_installed_flat_skill_names(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            home = base / "home"
            home.mkdir()
            skills_target = base / "skills"
            env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
            installed = subprocess.run(
                [sys.executable, str(ROOT / "install.py"), "--layout", "flat", "--packs", "core", "--target", str(skills_target)],
                cwd=ROOT, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, installed.returncode, installed.stderr)

            repo = base / "project"
            (repo / "docs/pse").mkdir(parents=True)
            (repo / "docs/pse/README.md").write_text("# Scientific project records\n", encoding="utf-8")
            (repo / "docs/pse/CONTEXT.md").write_text(
                "# Scientific context\n\n"
                "repository role: analysis\n\n"
                "## Agent role\n\n"
                "agent role: chemical engineer\n\n"
                "Own the mass balance.\n\n"
                "## PSE settings\n\n"
                "pse packs: core,writing,figures\n",
                encoding="utf-8",
            )
            (repo / "AGENTS.md").write_text("# Project\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "add", "-A"], cwd=repo, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "init"], cwd=repo, check=True)

            setup_script = skills_target / "pse-shared/scripts/workflow/setup_scientific_project.py"
            refreshed = subprocess.run(
                [sys.executable, str(setup_script), "--repo", str(repo), "--refresh", "--approve"],
                cwd=repo, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, refreshed.returncode, refreshed.stdout + refreshed.stderr)

            agents_text = (repo / "AGENTS.md").read_text(encoding="utf-8")
            self.assertNotRegex(agents_text, r"(?<![\w.-])pse:[a-z<]")
            self.assertIn("`pse-<skill>`", agents_text)
            expected_flat = {f"pse-{skill}" for skill in PACKS["core"]["skills"]}
            for flat_skill in expected_flat:
                self.assertIn(f"- {flat_skill} — ", agents_text)
            all_core_skills = {skill for pack in PACKS.values() for skill in pack["skills"]}
            for uninstalled in sorted(all_core_skills - set(PACKS["core"]["skills"])):
                self.assertNotIn(f"pse-{uninstalled}", agents_text)
                self.assertNotIn(f"pse:{uninstalled}", agents_text)

            subprocess.run(["git", "add", "AGENTS.md"], cwd=repo, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "refresh"], cwd=repo, check=True)

            # Installing and invoking the Stop hook from the flat install must preserve flat routes without drift.
            hook_installer = skills_target / "pse-shared/scripts/workflow/install_pse_hooks.py"
            hook_install = subprocess.run(
                [sys.executable, str(hook_installer), "--agent", "codex", "--repo", str(repo)],
                cwd=repo, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, hook_install.returncode, hook_install.stdout + hook_install.stderr)
            stop_gate = home / ".local/share/pse/hooks/pse-test-gate.py"
            stop_run = subprocess.run(
                [sys.executable, str(stop_gate), "Stop"],
                input=json.dumps({"cwd": str(repo)}),
                cwd=repo, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, stop_run.returncode, stop_run.stdout + stop_run.stderr)
            self.assertEqual(agents_text, (repo / "AGENTS.md").read_text(encoding="utf-8"))

            recheck = subprocess.run(
                [sys.executable, str(setup_script), "--repo", str(repo), "--refresh", "--json"],
                cwd=repo, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, recheck.returncode, recheck.stderr)
            report = json.loads(recheck.stdout)
            self.assertEqual("current", report["agents_protocol"]["block"])
            self.assertFalse(report["agents_protocol"]["drift"])


if __name__ == "__main__":
    unittest.main()
