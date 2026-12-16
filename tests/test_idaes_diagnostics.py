"""Regression checks for model inspection and isolated builder execution."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj

from plugin.scripts.idaes import collect_idaes_diagnostics as diagnostics
from plugin.scripts.idaes import idaes_common as common


def equation(name, *variables, body=0):
    return Obj(name=name, lower=0, upper=0, body=body, variables=variables)


class DiagnosticsTests(unittest.TestCase):
    def test_degrees_of_freedom(self):
        x, y, z, unused = [Obj(value=0) for _ in range(4)]
        fixed = Obj(value=0, fixed=True)
        model = Obj(vars=[x, y, z, unused, fixed],
                    constraints=[equation("a", x, y), equation("b", y, z, fixed),
                                 Obj(active=False), Obj(lower=0, body=0, variables=[unused])])
        result = diagnostics.collect(model)
        self.assertEqual(common.exit_code(result), 1)
        issue, = [f for f in result["findings"] if f["id"] == "DOF_NONZERO"]
        self.assertEqual(issue["evidence"], {"dof": 1, "n_free_vars": 3, "n_equalities": 2})

    def test_evaluation_failure_preserves_other_findings(self):
        class Broken:
            name = "broken"
            upper = 1

            @property
            def body(self):
                return 1 / 0

        x = Obj(name="x", value=1.5, ub=1.0)
        result = diagnostics.collect(Obj(vars=[x], constraints=[
            Broken(), equation("later", x, body=-2), Obj(name="range", lower=1, upper=3, body=4)
        ]))
        by_location = {f["location"]: f for f in result["findings"]}
        self.assertEqual(by_location["broken"]["id"], "EVAL_ERROR")
        self.assertIn("ZeroDivisionError", by_location["broken"]["evidence"]["exception"])
        self.assertEqual(by_location["x"]["id"], "BOUND_VIOLATION")
        self.assertEqual(by_location["x"]["evidence"]["value"], 1.5)
        self.assertEqual(by_location["later"]["id"], "LARGE_RESIDUAL")
        self.assertEqual(by_location["later"]["evidence"]["residual"], 2)
        self.assertEqual(by_location["range"]["evidence"]["residual"], 1)

    def test_square_model_and_scaling(self):
        x = Obj(value=1, lb=0, ub=1, _scaling_factor=2)
        model = Obj(vars=[x], constraints=[equation("balance", x)])
        result = diagnostics.collect(model)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(common.exit_code(result), 0)
        self.assertEqual(result["summary"]["scaling"], {
            "total_vars": 1, "total_constraints": 1, "unscaled_vars": 0, "unscaled_constraints": 1})
        self.assertEqual([f["id"] for f in result["findings"]], ["TOOLBOX_UNAVAILABLE"])
        missing = diagnostics.collect(model, block_path="fs.missing")
        self.assertEqual(missing["status"], "error")
        self.assertEqual(missing["findings"][0]["id"], "BLOCK_NOT_FOUND")

    def cli(self, *args, expected, source=None):
        with tempfile.TemporaryDirectory() as directory:
            if source:
                Path(directory, "fixture.py").write_text(source)
            child = subprocess.run([sys.executable, "-S", diagnostics.__file__, "--json",
                                    "--cwd", directory, *args], capture_output=True, text=True)
        self.assertEqual(child.returncode, expected, child.stderr + child.stdout)
        result = json.loads(child.stdout)
        self.assertEqual(result["tool"], "collect_idaes_diagnostics")
        self.assertEqual(set(result), {"tool", "schema_version", "status", "environment",
                                       "findings", "summary"})
        return result

    def test_block_and_tolerances(self):
        source = """
from types import SimpleNamespace as Obj
def build():
    print("builder log")
    x = Obj(name="unit.x", value=1.001, ub=1)
    unit = Obj(vars=[x], constraints=[Obj(name="balance", lower=0, upper=0, body=.001)])
    other = Obj(vars=[Obj(name="other.y", value=4, ub=0)])
    return Obj(fs=Obj(unit=unit, other=other), vars=unit.vars + other.vars)
"""
        args = ("--file", "fixture.py", "--builder", "build", "--block", "fs.unit", "--no-toolbox")
        result = self.cli(*args, "--bound-tol", ".01", "--residual-tol", ".01",
                          source=source, expected=0)
        self.assertEqual(result["summary"]["scaling"]["total_vars"], 1)
        self.assertEqual(result["findings"], [])
        strict = self.cli(*args, source=source, expected=1)
        self.assertEqual({f["location"] for f in strict["findings"]}, {"unit.x", "balance"})

    def test_fresh_builder_failure(self):
        result = self.cli("--file", "fixture.py", expected=2,
                          source="def build_model(): raise RuntimeError('boom')")
        self.assertEqual(result["status"], "error")
        issue, = result["findings"]
        self.assertEqual(issue["id"], "BUILD_FAILED")
        self.assertIn("RuntimeError: boom", issue["evidence"]["traceback_tail"])

    def test_missing_pyomo(self):
        result = self.cli("--module", "pyomo.missing_test_module", "--in-process", expected=3)
        self.assertEqual(result["status"], "unavailable")

    @unittest.skipUnless(importlib.util.find_spec("idaes"), "IDAES is optional")
    def test_live_pyomo(self):
        import pyomo.environ as pyo

        model = pyo.ConcreteModel()
        model.x = pyo.Var(initialize=3)
        model.balance = pyo.Constraint(expr=model.x == 1)
        result = diagnostics.collect(model)
        self.assertEqual(result["summary"]["dof"], 0)
        self.assertIn("toolbox_report", result["summary"])
        issue, = [f for f in result["findings"] if f["id"] == "LARGE_RESIDUAL"]
        self.assertEqual(issue["evidence"]["residual"], 2)
