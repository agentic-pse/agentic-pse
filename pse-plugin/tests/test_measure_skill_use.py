import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import measure_skill_use


class SkillUseTests(unittest.TestCase):
    def test_both_namespaces_count_toward_the_same_skill(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            claude = root / "claude/project"
            codex = root / "codex/2026/12/01"
            claude.mkdir(parents=True)
            codex.mkdir(parents=True)
            meta = {"cwd": "/work/example", "timestamp": "2026-12-01"}
            records = [{**meta, "message": {"content": [
                {"type": "tool_use", "name": "Skill", "input": {"skill": f"{name}:build"}}
            ]}} for name in ("cse", "pse")]
            records += [{"message": {"content": "<command-name>/cse:build</command-name>"}}]
            (claude / "transcript.jsonl").write_text("\n".join(json.dumps(record, separators=(",", ":")) for record in records))
            reads = ["cat /tmp/plugins/cache/cse/cse/local/skills/build/SKILL.md",
                     "sed -n '1,40p' /work/tree/pse-plugin/plugin/skills/build/SKILL.md"]
            (codex / "rollout-test.jsonl").write_text("\n".join(json.dumps({"payload": payload}) for payload in (
                meta, *({"type": "function_call", "call_id": "select-skill", "arguments": command} for command in reads)
            )))
            with patch.multiple(measure_skill_use, CLAUDE=claude.parent, CODEX=root / "codex"):
                totals = measure_skill_use.measure("/work/example", "2026-01-01")
            self.assertEqual({"build": 3}, totals["claude/parent"]["skills"])
            self.assertEqual({"build": 2}, totals["codex/parent"]["skills"])
