"""Exercise the inventory CLI with only the standard library installed."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plugin.scripts.idaes import env_inventory as inventory


class InventoryTests(unittest.TestCase):
    def cli(self, *args, code=0):
        process = subprocess.run([sys.executable, inventory.__file__, "--json", *args],
                                 text=True, capture_output=True, timeout=30)
        self.assertEqual(process.returncode, code, process.stdout + process.stderr)
        result = json.loads(process.stdout)
        self.assertEqual(result["tool"], "env_inventory")
        self.assertEqual(result["status"], {0: "ok", 1: "findings", 2: "error"}[code])
        return result

    def test_default(self):
        result = self.cli()
        self.assertEqual(result["schema_version"], 1)
        self.assertIn("python", result["environment"])
        self.assertTrue({"pyomo", "idaes-pse", "numpy", "scipy", "watertap", "prommis",
                         "project-pareto", "reaktoro-pse"} <= result["summary"]["packages"].keys())
        self.assertTrue({"ipopt", "cbc", "glpsol", "highs", "couenne"}
                        <= result["summary"]["solvers"].keys())

    def test_require_packages(self):
        result = self.cli("--require", "missing-pse-one,missing-pse-two",
                          "--require", "missing-pse-three", code=1)
        errors = [f for f in result["findings"] if f["severity"] == "error"]
        self.assertEqual([f["id"] for f in errors],
                         ["ENV_PACKAGE_MISSING"] * 3)

    def test_require_solver(self):
        result = self.cli("--require-solver", "missing-pse-solver", code=1)
        issue = next(f for f in result["findings"] if f["id"] == "ENV_SOLVER_MISSING")
        self.assertEqual(issue["severity"], "error")
        self.assertEqual(issue["evidence"]["solver"], "missing-pse-solver")

    def test_idaes_alias_and_bin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            (root / "idaes.py").write_text(
                'import os\nbin_directory = os.path.join(os.path.dirname(__file__), "bin")\n')
            (root / "idaes_pse-1.2.dist-info").mkdir()
            (root / "idaes_pse-1.2.dist-info/METADATA").write_text("Name: idaes-pse\nVersion: 1.2\n")
            solver = bin_dir / ("example-solver.cmd" if os.name == "nt" else "example-solver")
            solver.touch()
            if os.name != "nt":
                solver.chmod(0o755)
            result = self.cli("--cwd", tmp, "--require", "idaes",
                              "--require-solver", "example-solver")
            self.assertEqual(result["summary"]["packages"]["idaes-pse"], "1.2")
            actual = Path(result["summary"]["solvers"]["example-solver"])
            self.assertTrue(actual.is_absolute())
            self.assertEqual(actual.resolve(), solver.resolve())
            self.assertEqual(os.path.normcase(str(actual.resolve())), os.path.normcase(str(solver.resolve())))

    def test_relative_solver_lookup(self):
        with patch.object(inventory.shutil, "which", return_value="example-solver.cmd"):
            summary, _ = inventory.collect_inventory(require_solver=["example-solver"])
        self.assertEqual(summary["solvers"]["example-solver"], str(Path("example-solver.cmd").resolve()))

    def test_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.py"
            path.write_text("import json as j\nfrom json import dumps\nraise RuntimeError()\n")
            self.cli("--cwd", tmp, "--check-imports", path.name)
            path.write_text("import json\nfrom json import not_a_symbol\n")
            result = self.cli("--cwd", tmp, "--check-imports", path.name, code=1)
            issue = next(f for f in result["findings"] if f["id"] == "IMPORT_UNRESOLVED")
            self.assertEqual(issue["location"], "model.py:2")
            self.assertEqual(issue["evidence"],
                             {"module": "json", "name": "not_a_symbol", "candidates": []})

    def test_candidates_without_executing_sibling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "example_pkg"
            package.mkdir()
            (package / "__init__.py").write_text("print('import log')\n")
            (package / "actual.py").write_text(
                "open('side_effect', 'w').close()\nclass Example: pass\n")
            (root / "model.py").write_text("from example_pkg import Example\n")
            result = self.cli("--cwd", tmp, "--check-imports", "model.py",
                              "--symbol", "example_pkg.Example", code=1)
            errors = [f for f in result["findings"] if f["severity"] == "error"]
            self.assertEqual(len(errors), 2)
            for issue in errors:
                self.assertEqual(issue["evidence"]["candidates"], ["example_pkg.actual.Example"])
            self.assertFalse((root / "side_effect").exists())

    def test_symbols(self):
        result = self.cli("--symbol", "json.dumps", "--symbol", "json.JSONDecoder.decode")
        self.assertEqual(result["summary"]["symbols"], ["json.dumps", "json.JSONDecoder.decode"])
        result = self.cli("--symbol", "json.definitely_missing", code=1)
        issue = next(f for f in result["findings"] if f["id"] == "SYMBOL_NOT_FOUND")
        self.assertEqual(issue["evidence"]["symbol"], "json.definitely_missing")

    def test_hsl_library_is_not_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "libcoinhsl.so").touch()
            with patch.object(inventory.common, "optional_import", return_value=None):
                results, issues = inventory.probe_hsl("ipopt", tmp)
            self.assertEqual(set(results), {"ma27", "ma57"})
            for probe in results.values():
                self.assertTrue(probe["library_found"])
                self.assertIs(probe["verified"], False)
            self.assertEqual([(f["id"], f["severity"]) for f in issues],
                             [("ENV_HSL_UNVERIFIED", "info")] * 2)

    def test_probe_cli_without_pyomo(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "pyomo.py").write_text("raise ImportError('unavailable')\n")
            result = self.cli("--cwd", tmp, "--probe-hsl")
            for name in ("ma27", "ma57"):
                self.assertIs(result["summary"]["hsl"][name]["verified"], False)
            self.assertIn("ENV_HSL_UNVERIFIED", [f["id"] for f in result["findings"]])


if __name__ == "__main__":
    unittest.main()
