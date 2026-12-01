import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("check_installed", ROOT / "scripts/check-installed.py")
check_installed = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_installed)


class ClaudeConfigDirsTests(unittest.TestCase):
    def test_default_profile_is_kept_when_a_t3_session_sets_claude_config_dir(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            default, t3 = home / ".claude", home / ".t3/provider-homes/claude"
            default.mkdir()
            t3.mkdir(parents=True)
            environ = {key: value for key, value in os.environ.items()
                       if key not in ("PSE_CLAUDE_CONFIG_DIRS", "CSE_CLAUDE_CONFIG_DIRS")}
            environ["CLAUDE_CONFIG_DIR"] = str(t3)
            with mock.patch.dict(os.environ, environ, clear=True), mock.patch.object(Path, "home", return_value=home):
                self.assertEqual([t3.resolve(), default.resolve()], check_installed.claude_config_dirs())


if __name__ == "__main__":
    unittest.main()
