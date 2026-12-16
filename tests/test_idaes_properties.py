"""Property verification through the public CLI without optional packages."""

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
    def check_cli(self, expected, *args):
        child = subprocess.run(
            [sys.executable, "-S", SCRIPT, "--cwd", FIXTURES, "--json", *args],
            text=True,
            capture_output=True,
        )
        self.assertEqual(child.returncode, expected, child.stdout + child.stderr)
        result = json.loads(child.stdout)
        self.assertEqual(result["tool"], "verify_property_block")
        self.assertEqual(result["status"], ["ok", "findings", "error", "unavailable"][expected])
        if expected == 0:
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
            (issue,) = self.check_cli(1, "--static", path)
            self.assertEqual(issue["id"], "STATE_BLOCK_METHOD_MISSING")
            self.assertEqual(issue["location"], f"{path}:1")
            self.assertEqual(issue["evidence"]["missing_methods"], ["get_enthalpy_flow_terms"])
            path.write_text(source + "    def get_enthalpy_flow_terms(self, p): pass\n")
            self.check_cli(0, "--static", path)
            path.write_text("class Params(PhysicalParameterBlock): pass")
            (issue,) = self.check_cli(1, "--static", path)
            self.assertEqual(issue["evidence"]["missing_methods"], ["define_metadata"])

    def test_duck_state(self):
        issues = self.check_cli(
            1, "--file", "properties.py", "--builder", "build", "--state-block", "state"
        )
        self.assertCountEqual([i["id"] for i in issues], ["MOLE_FRACTION_SUM", "TRIVIAL_ROOT"])

    def test_unavailable(self):
        self.check_cli(3, "--module", "fake.idaes.props")
