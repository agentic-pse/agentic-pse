"""Front-door costing diagnostics with no modeling dependencies."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugin/scripts/idaes/verify_costing_order.py"
PACKAGE = "m.fs.costing = WaterTAPCosting()"
UNIT = "m.fs.unit.costing = UnitModelCostingBlock(flowsheet_costing_block=m.fs.costing)"
PROCESS = "m.fs.costing.cost_process()"
LCOW = "m.fs.costing.add_LCOW(m.fs.product.flow)"


class CostingTests(unittest.TestCase):
    def diagnose(self, code, *args, source=""):
        with tempfile.TemporaryDirectory() as cwd:
            Path(cwd, "model.py").write_text(source, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--json", "--cwd", cwd, *args],
                text=True, capture_output=True, timeout=30,
            )
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["tool"], "verify_costing_order")
        self.assertEqual(result["status"], {0: "ok", 1: "findings", 2: "error", 3: "unavailable"}[code])
        return [(item["id"], item["severity"]) for item in result["findings"]]

    def trace(self, code, *lines):
        return self.diagnose(code, "--static", "model.py", source="\n".join(lines))

    def test_missing_input_returns_json_error(self):
        self.assertEqual(self.diagnose(2), [("COSTING_ERROR", "error")])

    def test_lcow_order(self):
        self.assertEqual(self.trace(1, PACKAGE, UNIT, LCOW, PROCESS),
                         [("COSTING_AGGREGATE_BEFORE_PROCESS", "error")])
        self.assertEqual(self.trace(0, PACKAGE, UNIT, PROCESS, LCOW), [])

    def test_recursive_helper_and_explicit_entry(self):
        source = f"""
def helper(m):
    {LCOW}
    helper(m)

def setup(m):
    {PACKAGE}
    {UNIT}
    helper(m)
    {PROCESS}

def main():
    {UNIT}
"""
        self.assertEqual(self.diagnose(1, "--static", ".", "--entry", "setup", source=source),
                         [("COSTING_AGGREGATE_BEFORE_PROCESS", "error")])

    def test_base_and_unit_order(self):
        self.assertEqual(self.trace(1, PACKAGE, UNIT, "m.fs.costing.base_currency = USD", PROCESS),
                         [("COSTING_BASE_AFTER_UNITS", "error")])
        self.assertEqual(self.trace(1, PACKAGE, PROCESS, UNIT),
                         [("COSTING_UNIT_AFTER_PROCESS", "error")])
        self.assertCountEqual(self.trace(1, UNIT, PACKAGE), [
            ("COSTING_UNIT_BEFORE_FLOWSHEET", "error"), ("COSTING_PROCESS_MISSING", "error")])

    def test_warnings(self):
        self.assertCountEqual(self.trace(0, PACKAGE, "cepci = 5", "scaling_exponent = 1.5",
                                         PROCESS, "m.fs.costing.add_LCOW(1000.0)"), [
            ("CEPCI_OUT_OF_RANGE", "warning"), ("SCALING_EXPONENT_OUT_OF_RANGE", "warning"),
            ("LCOW_FLOW_UNLINKED", "warning")])
        self.assertEqual(self.trace(0, "def build_model():",
            "    m.fs.costing = CustomCosting(base_period=year, CEPCI=1500, exponent=0.2)",
            "    " + UNIT, "    " + PROCESS, "    m.fs.costing.add_LCOW(flow=pyo.Param())"),
            [("LCOW_FLOW_UNLINKED", "warning")])

    def test_live_registry_currency_and_flow(self):
        source = """
from types import SimpleNamespace as NS
def make():
    package = NS(base_currency="USD", lcow_flow=NS(fixed=True))
    good = NS(costing_package=package, capital_cost=NS(units="USD"))
    bad = NS(is_unit_costing=True, capital_cost=NS(currency="EUR"))
    package._registered_unit_costing = [good]
    return NS(fs=NS(costing=package, units=[good, bad]))
"""
        self.assertCountEqual(self.diagnose(1, "--file", "model.py", "--builder", "make",
                                            "--block", "fs", source=source), [
            ("COSTING_UNIT_NOT_REGISTERED", "error"), ("COSTING_CURRENCY_MISMATCH", "error"),
            ("LCOW_FLOW_UNLINKED", "warning")])
        fixed = source.replace("[good]", "[good, bad]").replace("EUR", "USD").replace("True)", "False)")
        self.assertEqual(self.diagnose(0, "--module", "model", "--builder", "make", source=fixed), [])

    def test_unavailable(self):
        self.diagnose(3, "--module", "fake.idaes.cost")


if __name__ == "__main__":
    unittest.main()
