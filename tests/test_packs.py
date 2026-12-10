from __future__ import annotations

from itertools import combinations
import json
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
from pse_hook_common import load_packs, render_protocol, resolve_pack_skills  # noqa: E402

PACKS = load_packs()["packs"]
OPTIONAL = [name for name, pack in PACKS.items() if pack["default"] != "always"]
ARGUMENTS = ("analysis", "numerical scientist", "Own the evidence.", "zotero")


def named_skills(text: str) -> set[str]:
    return set(re.findall(r"pse:([a-z][a-z-]*)", text))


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
        # A deliberate protocol or routing edit updates this fixture; pack work must not.
        golden = (ROOT / "tests/fixtures/packs/full-protocol.md").read_bytes()
        for packs in (None, [name for name in OPTIONAL if PACKS[name]["default"] != "auto"]):
            with self.subTest(packs=packs):
                self.assertEqual(golden, render_protocol(*ARGUMENTS, packs=packs).encode())

    def test_enabled_auto_packs_add_only_their_routing_line(self):
        line = f"- {PACKS['idaes']['routing_line']}"
        undeclared = render_protocol(*ARGUMENTS, packs=None)
        self.assertNotIn(line, undeclared)
        for kwargs in ({"packs": ["core", "idaes"]}, {"packs": ["core"], "include_skills": ["idaes"]},
                       {"include_skills": ["idaes"]}):
            with self.subTest(**kwargs):
                self.assertIn(line, render_protocol(*ARGUMENTS, **kwargs).splitlines())
        self.assertNotIn(line, render_protocol(*ARGUMENTS, packs=["core", "idaes"], exclude_skills=["idaes"]))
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
                    self.assertEqual("writing" in packs, "PowerPoint" in block)
                    self.assertEqual(bool({"writing", "study"} & set(packs)), "retrospective.md" in block)

    def test_core_is_always_on_and_unknown_packs_are_rejected(self):
        self.assertEqual(set(PACKS["core"]["skills"]), resolve_pack_skills([]))
        with self.assertRaisesRegex(ValueError, "unknown PSE pack: figure"):
            render_protocol(*ARGUMENTS, packs=["figure"])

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
        block = render_protocol("analysis", None, packs=["core"], include_skills=["plot"], exclude_skills=["research"])
        self.assertEqual(resolve_pack_skills(["core"], ["plot"], ["research"]), named_skills(block))
        with self.assertRaisesRegex(ValueError, "unknown PSE skill: plots"):
            resolve_pack_skills(["core"], ["plots"])

    def test_touying_membership_and_overrides_preserve_powerpoint_route(self):
        self.assertIn("touying", PACKS["writing"]["skills"])
        self.assertNotIn("touying", resolve_pack_skills(["core"]))
        writing = render_protocol(*ARGUMENTS, packs=["core", "writing"])
        self.assertIn("pse:touying", writing)
        self.assertIn("PowerPoint", writing)
        without_touying = render_protocol(*ARGUMENTS, packs=["core", "writing"], exclude_skills=["touying"])
        self.assertNotIn("pse:touying", without_touying)
        self.assertIn("PowerPoint", without_touying)
        core_plus_touying = render_protocol(*ARGUMENTS, packs=["core"], include_skills=["touying"])
        self.assertIn("pse:touying", core_plus_touying)
        self.assertEqual(resolve_pack_skills(["core"], ["touying"]), named_skills(core_plus_touying))

    def test_repository_text_naming_a_disabled_skill_is_kept(self):
        block = render_protocol("analysis", "scientist", "Run pse:plot by hand.", packs=["core"])
        self.assertIn("Run pse:plot by hand.", block)

    def test_installed_hook_runtime_scopes_packs_without_the_plugin(self):
        with tempfile.TemporaryDirectory() as home:
            subprocess.run([sys.executable, str(PLUGIN / "scripts/workflow/install_pse_hooks.py"),
                            "--home", home, "--agent", "claude", "--user"], check=True, capture_output=True)
            runtime = Path(home) / ".local/share/pse/hooks"
            code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import pse_hook_common as c; "
                    "print(json.dumps(c.render_protocol('analysis', 'scientist', packs=['core', 'figures'])))")
            result = subprocess.run([sys.executable, "-c", code, str(runtime)], check=True,
                                    capture_output=True, text=True, cwd=home)
            self.assertEqual(render_protocol("analysis", "scientist", packs=["core", "figures"]),
                             json.loads(result.stdout))


if __name__ == "__main__":
    unittest.main()
