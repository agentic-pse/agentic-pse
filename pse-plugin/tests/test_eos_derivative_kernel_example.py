"""Run the self-contained tool-role eos-derivative-kernel example suite."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import unittest


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/eos-derivative-kernel"


class EosDerivativeKernelExampleTest(unittest.TestCase):
    def test_tool_role_context_and_example_falsifiers_pass(self) -> None:
        context = (EXAMPLE / "docs/scientific/CONTEXT.md").read_text(encoding="utf-8")
        self.assertIn("repository role: tool", context)
        self.assertIn("## Package scope and public interface", context)
        self.assertIn("## Verification tiers and work-count gates", context)

        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
            cwd=EXAMPLE,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("OK", result.stderr)


if __name__ == "__main__":
    unittest.main()
