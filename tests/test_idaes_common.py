"""Public contracts of the shared IDAES diagnostic helpers."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from plugin.scripts.idaes import idaes_common as common


class CommonTests(unittest.TestCase):
    def test_import_without_optional_dependencies(self):
        code = """
import sys
class RejectOptional:
    def find_spec(self, fullname, path, target=None):
        if fullname.split('.')[0] in {'pyomo', 'idaes', 'numpy', 'scipy', 'yaml'}:
            raise AssertionError(fullname)
sys.meta_path.insert(0, RejectOptional())
import idaes_common
"""
        subprocess.run([sys.executable, "-S", "-c", code],
                       cwd=Path(common.__file__).parent, check=True)

    def test_report_contract(self):
        warning = common.finding("W", "warning", "low", "fs.x", magnitude=3)
        info = common.finding("I", "info", "ready")
        error = common.finding("E", "error", "missing")
        self.assertEqual(warning["evidence"], {"magnitude": 3})
        for explicit, items, expected, code in [
            (None, [warning, info], "ok", 0),
            (None, [warning, error], "findings", 1),
            ("error", [], "error", 2),
            ("unavailable", [error], "unavailable", 3),
        ]:
            with self.subTest(status=expected):
                result = common.envelope("check", items, {"count": len(items)},
                                         environment={}, status=explicit)
                self.assertEqual(result["schema_version"], 1)
                self.assertEqual(result["environment"], {})
                self.assertEqual(result["status"], expected)
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(common.emit(result, True), code)
                self.assertEqual(out.getvalue(), json.dumps(result, sort_keys=True, indent=2) + "\n")
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(common.emit(result, False), code)
                self.assertEqual(out.getvalue().splitlines()[-1], f"status={expected} count={len(items)}")
                if code == 0:
                    self.assertEqual(out.getvalue().splitlines()[:-1],
                                     ["WARNING W fs.x: low", "INFO I: ready"])
        with self.assertRaises(ValueError):
            common.finding("X", "bad", "invalid")
        with self.assertRaises(ValueError):
            common.envelope("check", [], {}, status="bad")

    def test_versions(self):
        def version(name):
            if name == "idaes-pse":
                return "2.0"
            raise common.importlib.metadata.PackageNotFoundError(name)

        with patch("importlib.metadata.version", version):
            env = common.envelope("check", [], {})["environment"]
        self.assertEqual(env, {"python": common.platform.python_version(), "pyomo": None,
                               "idaes": "2.0", "watertap": None, "prommis": None,
                               "project-pareto": None})

    def test_duck_model(self):
        root = SimpleNamespace(scaling_factor={"fs.x": 0.01})
        unit = SimpleNamespace(parent_block=lambda: root)
        root.fs = SimpleNamespace(unit={1: unit})
        x = SimpleNamespace(name="fs.x", parent_block=lambda: unit, value=lambda: "42")
        unit.vars = {"x": x}
        unit.constraints = [SimpleNamespace(active=False)]
        self.assertIs(common.resolve_block(root, None), root)
        self.assertIs(common.resolve_block(root, "fs.unit[1]"), unit)
        self.assertEqual(list(common.iter_components(unit, "Var")), [x])
        self.assertEqual(list(common.iter_components(unit, "Constraint")), [])
        self.assertEqual(common.value(x), 42.0)
        self.assertEqual(common.value(lambda: 7), 7.0)
        self.assertIsNone(common.value(SimpleNamespace(value=None)))
        self.assertIsNone(common.value("invalid"))
        self.assertEqual(common.scaling_factor(x), 0.01)
        x._scaling_factor = 2
        self.assertEqual(common.scaling_factor(x), 2.0)
        block = SimpleNamespace(component_data_objects=Mock(return_value=[x]),
                                find_component=Mock(return_value=unit))
        self.assertIs(common.resolve_block(block, "fs.unit[1]"), unit)
        self.assertEqual(list(common.iter_components(block, "Expression")), [x])
        block.component_data_objects.assert_called_once_with("Expression", active=True, descend_into=True)

    def test_builders(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "model.py"
            file.write_text("class Factory:\n    def make(x): return x * 2\nnumber = 1\n")
            self.assertEqual(common.load_target(file=str(file), builder="Factory.make",
                                                kwargs={"x": 5}), 10)
            with self.assertRaisesRegex(AttributeError, "build_model"):
                common.load_target(file=str(file))
            with self.assertRaisesRegex(ValueError, "not callable"):
                common.load_target(file=str(file), builder="number")
            with self.assertRaises(ValueError):
                common.load_target(module="math", file=str(file))
        self.assertEqual(common.load_target(module="builtins", builder="dict", kwargs={"x": 2}),
                         {"x": 2})

    def test_child_output(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "child.py"
            file.write_text("""import json, sys
if len(sys.argv) > 1:
    print('solver {log}')
    print('{"old": true}')
print(json.dumps({"status": "findings", "summary": {"count": 2}}, indent=2))
sys.exit(1)
""")
            for args in ([], ["noise"]):
                self.assertEqual(common.run_fresh(file.name, args, cwd=directory),
                                 {"status": "findings", "summary": {"count": 2}})
            file.write_text("import sys\nprint('bad')\nprint('failed', file=sys.stderr)\nsys.exit(7)")
            result = common.run_fresh(file, [])
            self.assertEqual(result["status"], "error")
            item = result["findings"][0]
            self.assertEqual(item["id"], "SUBPROCESS_INVALID_OUTPUT")
            self.assertEqual(item["evidence"], {"returncode": 7, "stdout_tail": "bad\n",
                                               "stderr_tail": "failed\n"})

    def test_child_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "slow.py"
            file.write_text("import time\nprint('start', flush=True)\ntime.sleep(30)")
            result = common.run_fresh(file, [], timeout=0.5)
            self.assertEqual(result["status"], "error")
            item = result["findings"][0]
            self.assertEqual(item["id"], "SUBPROCESS_TIMEOUT")
            self.assertEqual(item["evidence"]["timeout"], 0.5)
            self.assertIn("start", item["evidence"]["stdout_tail"])
            json.dumps(result)


if __name__ == "__main__":
    unittest.main()
