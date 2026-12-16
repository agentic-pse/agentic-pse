"""Property verification through the public CLI without optional packages."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT.parent / "plugin/scripts/idaes/verify_property_block.py"
FIXTURES = ROOT / "fixtures/idaes/properties"


class PropertyTests(unittest.TestCase):
    def check_cli(self, expected, *args, cwd=FIXTURES, warnings=False):
        child = subprocess.run(
            [sys.executable, "-S", SCRIPT, "--cwd", cwd, "--json", *args],
            text=True,
            capture_output=True,
        )
        self.assertEqual(child.returncode, expected, child.stdout + child.stderr)
        result = json.loads(child.stdout)
        self.assertEqual(result["tool"], "verify_property_block")
        self.assertEqual(result["status"], ["ok", "findings", "error", "unavailable"][expected])
        if expected == 0 and not warnings:
            self.assertEqual(result["findings"], [])
        return result["findings"]

    def test_jacobian(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            for state in ([300, 2], {"T": 300, "P": 2}):
                path.write_text(json.dumps(state))
                args = ("--state", path, "--callback", "properties.py:properties", "--derivative")
                self.check_cli(0, *args, "properties.py:derivative")
                (issue,) = self.check_cli(1, *args, "properties.py:wrong")
                self.assertEqual(issue["id"], "PROPERTY_JACOBIAN_MISMATCH")
                evidence = issue["evidence"]
                self.assertEqual((evidence["row"], evidence["col"]), (1, 0))
                self.assertEqual(evidence["analytic"], 4)
                self.assertAlmostEqual(evidence["numeric"], 2)
                self.assertAlmostEqual(evidence["rel_error"], 0.5)

    def test_gibbs_duhem(self):
        self.check_cli(0, "--ln-gamma", "properties:margules")
        issues = self.check_cli(1, "--ln-gamma", "properties:inconsistent")
        self.assertEqual(len(issues), 9)
        for issue in issues:
            self.assertEqual(issue["id"], "GIBBS_DUHEM_VIOLATION")
            self.assertAlmostEqual(issue["evidence"]["residual"], 1 / 3)

    def test_phase_split(self):
        self.check_cli(0, "--phase-split", "properties:split")
        (issue,) = self.check_cli(1, "--phase-split", "properties:identical")
        self.assertEqual(issue["id"], "TRIVIAL_ROOT")

    def test_equal_compositions_with_distinct_densities(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text('{"density": 1}')
            self.check_cli(0, "--phase-split", "properties:azeotrope", "--state", path)

    def test_missing_units(self):
        (issue,) = self.check_cli(1, "--module", "properties", "--builder", "missing_units")
        self.assertEqual(issue["id"], "STATE_VAR_UNITS_MISSING")

    def test_static(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "package.py"
            source = """class State(StateBlockData):
    def define_state_vars(self): pass
    def get_material_flow_terms(self, p, j): pass
"""
            path.write_text(source)
            (issue,) = self.check_cli(0, "--static", path, warnings=True)
            self.assertEqual(issue["severity"], "warning")
            self.assertEqual(issue["id"], "STATE_BLOCK_METHOD_MISSING")
            self.assertEqual(issue["location"], f"{path}:1")
            self.assertEqual(issue["evidence"]["missing_methods"], ["get_enthalpy_flow_terms"])
            path.write_text(source + "    def get_enthalpy_flow_terms(self, p): pass\n")
            self.check_cli(0, "--static", path)
            path.write_text(source.replace("get_material_flow_terms", "get_enthalpy_flow_terms"))
            (issue,) = self.check_cli(1, "--static", path)
            self.assertEqual(issue["severity"], "error")
            self.assertEqual(issue["evidence"]["missing_methods"], ["get_material_flow_terms"])
            path.write_text("class Params(PhysicalParameterBlock): pass")
            (issue,) = self.check_cli(1, "--static", path)
            self.assertEqual(issue["evidence"]["missing_methods"], ["define_metadata"])

    def test_duck_state(self):
        issues = self.check_cli(
            1, "--file", "properties.py", "--builder", "build", "--state-block", "state"
        )
        self.assertCountEqual([i["id"] for i in issues], ["MOLE_FRACTION_SUM", "TRIVIAL_ROOT"])

    def test_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "pyomo.py"
            stub.write_text("raise ModuleNotFoundError('pyomo unavailable')")
            self.check_cli(3, "--module", "wt_typo", cwd=tmp)
            stub.write_text("")
            self.check_cli(2, "--module", "wt_typo", cwd=tmp)

    def test_small_pressure_derivative(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "state.json").write_text("[300, 100000]")
            (Path(tmp) / "gas.py").write_text("""
def volume(s):
    return 8.314 * s[0] / s[1]

def exact(s):
    return [8.314 / s[1], -volume(s) / s[1]]

def zero(s):
    return [8.314 / s[1], 0]

def opposite(s):
    return [8.314 / s[1], volume(s) / s[1]]
""")
            args = ("--state", "state.json", "--callback", "gas:volume", "--derivative")
            self.check_cli(0, *args, "gas:exact", cwd=tmp)
            for name in ("zero", "opposite"):
                (issue,) = self.check_cli(1, *args, "gas:" + name, cwd=tmp)
                self.assertEqual(issue["id"], "PROPERTY_JACOBIAN_MISMATCH")
                self.assertEqual(issue["evidence"]["col"], 1)
                self.assertAlmostEqual(issue["evidence"]["numeric"], -2.4942e-7, places=15)

    def test_wilson_and_inconsistent_margules(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "activity.py").write_text("""
from functools import partial
from math import log
def wilson(x, a, b):
    u, v = x[0] + a*x[1], b*x[0] + x[1]
    d = a/u - b/v
    return [-log(u) + x[1]*d, -log(v) - x[0]*d]

pairs = [(1, 1), (1.0001, 0.9999), (1.01, 0.99), (1.05, 0.97), (0.3, 0.9)]
case0, case1, case2, case3, case4 = [partial(wilson, a=a, b=b) for a, b in pairs]

def inconsistent(x):
    return [0.1*x[1]**2, 0.2*x[0]**2]
""")
            for i in range(5):
                self.check_cli(0, "--ln-gamma", f"activity:case{i}", cwd=tmp)
            issues = self.check_cli(1, "--ln-gamma", "activity:inconsistent", cwd=tmp)
            self.assertEqual([i["id"] for i in issues], ["GIBBS_DUHEM_VIOLATION"] * 9)

    def test_inconsistent_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "model.py").write_text("""
from types import SimpleNamespace as NS
def build_model():
    return NS(units_consistent=False, define_state_vars=lambda: {"T": NS(units="K")})
""")
            (issue,) = self.check_cli(1, "--module", "model", cwd=tmp)
            self.assertEqual((issue["id"], issue["severity"]), ("UNITS_INCONSISTENT", "error"))
            self.assertTrue(issue["evidence"]["error"])

    @unittest.skipUnless(importlib.util.find_spec("pyomo") and importlib.util.find_spec("pint"),
                         "Pyomo units unavailable")
    def test_pyomo_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "model.py").write_text("""
import pyomo.environ as p
def build_model():
    m = p.ConcreteModel()
    m.T = p.Var(units=p.units.K)
    m.P = p.Var(units=p.units.Pa)
    m.bad = p.Constraint(expr=m.T + m.P == 101695)
    m.define_state_vars = lambda: {"T": m.T, "P": m.P}
    return m
""")
            (issue,) = self.check_cli(1, "--module", "model", cwd=tmp)
            self.assertEqual(issue["id"], "UNITS_INCONSISTENT")
