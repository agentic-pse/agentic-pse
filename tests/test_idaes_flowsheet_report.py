"""Front-door convergence checks without a solver installation."""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugin/scripts/idaes/flowsheet_report.py"


class FlowsheetReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = {
            "termination": "Optimal",
            "streams": [
                dict(name=name, role=role, flow_mass_comp={"B": 2, "A": 1}, enthalpy_flow=100)
                for name, role in (("feed", "inlet"), ("product", "outlet"))
            ],
            "solutions": {case: {"conversion": 0.8, "yield": 0.5}
                          for case in ("base", "cold_start", "tight_tol")},
        }

    def cli(self, expected, *args):
        if not any(flag in args for flag in ("--file", "--module")):
            source = self.root / "input.json"
            source.write_text(json.dumps(self.data))
            args = ("--input", source, *args)
        run = subprocess.run([sys.executable, "-S", SCRIPT, "--json", *args],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["tool"], "flowsheet_report")
        self.assertEqual(result["status"], {0: "ok", 1: "findings", 2: "error", 3: "unavailable"}[expected])
        return result

    def failure(self, code, *args):
        result = self.cli(1, *args)
        self.assertEqual(result["summary"]["verdict"], "failed")
        errors = {f["id"]: f["evidence"] for f in result["findings"] if f["severity"] == "error"}
        self.assertIn(code, errors)
        return errors[code]

    def test_component_imbalance(self):
        self.data["streams"][1]["flow_mass_comp"]["A"] = 0.99
        evidence = self.failure("BALANCE_NOT_CLOSED")
        self.assertEqual(evidence["component"], "A")
        self.assertAlmostEqual(evidence["relative_residual"], 0.01)

    def test_incomplete_exits_nonzero(self):
        self.data["solutions"].update(cold_start=None, tight_tol=None)
        result = self.cli(1)
        self.assertEqual(result["summary"]["verdict"], "incomplete")
        self.assertEqual([f["evidence"]["check"] for f in result["findings"]
                          if f["severity"] == "warning" and f["id"] == "CHECK_NOT_RUN"],
                         ["cold_start", "tight_tolerance"])

    def test_converged_and_csv(self):
        result = self.cli(0, "--out-dir", self.root)
        self.assertEqual(result["summary"]["verdict"], "converged")
        self.assertEqual(result["summary"]["checklist"], dict(
            physical_exit="pass", cold_start="pass", tight_tolerance="pass", balance_closure="pass"))
        with (self.root / "stream_table.csv").open(newline="") as table:
            header, feed, product = csv.reader(table)
        self.assertEqual(header, ["name", "role", "T", "P", "enthalpy_flow", "total_flow",
                                  "flow_mass_comp[A]", "flow_mass_comp[B]"])
        self.assertEqual(feed, ["feed", "inlet", "", "", "100.0", "3.0", "1.0", "2.0"])
        self.assertEqual(product[:2], ["product", "outlet"])

    def test_no_streams(self):
        self.data["streams"] = []
        summary = self.cli(1)["summary"]
        self.assertEqual(summary["checklist"]["balance_closure"], "not_run")
        self.assertEqual(summary["verdict"], "incomplete")

    def test_nonoptimal(self):
        self.data["termination"] = "maxIterations"
        self.failure("CHECK_PHYSICAL_EXIT_FAILED")

    def test_tight_tolerance(self):
        self.data["solutions"]["tight_tol"]["yield"] = 0.495
        self.failure("CHECK_TIGHT_TOL_FAILED")

    def test_missing_cold_key(self):
        del self.data["solutions"]["cold_start"]["yield"]
        self.failure("CHECK_COLD_START_FAILED")

    def test_negative_component(self):
        self.data["streams"][0]["flow_mass_comp"]["A"] = -0.1
        self.failure("NONPHYSICAL_STREAM")

    def test_internal_fraction(self):
        self.data["streams"].append(dict(name="loop", role="internal", flow_mass_comp={"A": 90},
                                         mole_frac={"A": 1.1}))
        self.failure("NONPHYSICAL_STREAM")

    def test_generation_heat_and_work(self):
        self.data.update(generation={"A": 2}, heat_in=12, work_in=-2)
        self.data["streams"][1].update(flow_mass_comp={"A": 3, "B": 2}, enthalpy_flow=110)
        self.cli(0)
        self.data["work_in"] = 2
        evidence = self.failure("BALANCE_NOT_CLOSED")
        self.assertEqual(evidence["component"], "energy")
        self.assertAlmostEqual(evidence["relative_residual"], 4 / 110)

    def test_missing_dependency(self):
        (self.root / "pyomo.py").write_text("raise ModuleNotFoundError('pyomo unavailable')\n")
        package = self.root / "fake/idaes"
        package.mkdir(parents=True)
        (package / "fs.py").write_text("import pyomo.environ\n")
        result = self.cli(3, "--module", "fake.idaes.fs", "--cwd", self.root)
        self.assertIn("pyomo unavailable", result["findings"][0]["message"])

    def test_live_rebuild_and_resolve(self):
        (self.root / "model.py").write_text("""
from types import SimpleNamespace as NS
from pathlib import Path
import os

def build_model():
    print("building")
    with Path("pids").open("a") as log:
        print(os.getpid(), file=log)
    stream = NS(flow_mass_comp={"A": 1})
    return NS(feed=stream, product=stream, termination="optimal", x=2)

def tighten(model):
    model.x = 3
""")
        args = ("--cwd", self.root, "--file", "model.py", "--inlet", "feed",
                "--outlet", "product", "--key", "x", "--resolve", "model:tighten")
        self.failure("CHECK_TIGHT_TOL_FAILED", *args)
        self.assertEqual(len(set((self.root / "pids").read_text().splitlines())), 2)

    def test_missing_enthalpy(self):
        feed, product = self.data["streams"]
        feed["T"] = 300
        product.update(T=900, enthalpy_flow=None)
        result = self.cli(1)
        self.assertEqual(result["summary"]["verdict"], "incomplete")
        self.assertEqual(result["summary"]["checklist"]["balance_closure"], "not_run")
        (issue,) = result["findings"]
        self.assertEqual((issue["id"], issue["severity"], issue["location"]),
                         ("CHECK_NOT_RUN", "warning", "energy_balance"))
        product["flow_mass_comp"]["A"] = 2
        self.assertEqual(self.failure("BALANCE_NOT_CLOSED")["component"], "A")

    def test_live_phase_terms(self):
        (self.root / "model.py").write_text("""
from types import SimpleNamespace as NS

class State:
    params = NS(phase_list=["L", "V"], component_list=["A", "B"])
    phase_component_set = [("L", "A"), ("V", "A"), ("L", "B")]

    def __init__(self, heat):
        self.heat = heat

    def get_material_flow_terms(self, p, j):
        return {("L", "A"): 2, ("V", "A"): 3, ("L", "B"): 1}[p, j]

    def get_enthalpy_flow_terms(self, p):
        return {"L": 50, "V": self.heat}[p]

def build_model():
    return NS(feed=State(50), product=State(50), termination="optimal", x=2)

def mismatch():
    model = build_model()
    model.product.heat = 25
    return model

def tighten(model):
    pass
""")
        args = ("--cwd", self.root, "--module", "model", "--inlet", "feed",
                "--outlet", "product", "--key", "x", "--resolve", "model:tighten")
        result = self.cli(0, *args, "--out-dir", self.root)
        self.assertEqual(result["summary"]["verdict"], "converged")
        with (self.root / "stream_table.csv").open() as table:
            self.assertEqual(next(csv.DictReader(table))["flow_mass_comp[A]"], "5.0")
        issue = self.failure("BALANCE_NOT_CLOSED", *args, "--builder", "mismatch")
        self.assertEqual(issue["component"], "energy")
        self.assertAlmostEqual(issue["relative_residual"], 0.25)

    def test_mistyped_module_with_pyomo(self):
        (self.root / "pyomo.py").touch()
        self.cli(2, "--module", "wt_typo", "--cwd", self.root)

    def test_molar_fallbacks(self):
        (self.root / "model.py").write_text("""
from types import SimpleNamespace as NS

def build_model():
    feed = NS(flow_mol_comp={"A": 3}, flow_mol=3, enth_mol=10)
    product = NS(flow_mol_phase_comp={("L", "A"): 1, ("V", "A"): 2}, enthalpy_flow=30)
    return NS(feed=feed, product=product, termination="optimal", x=2)

def tighten(model):
    pass
""")
        self.cli(0, "--cwd", self.root, "--module", "model", "--inlet", "feed",
                 "--outlet", "product", "--key", "x", "--resolve", "model:tighten",
                 "--out-dir", self.root)
        with (self.root / "stream_table.csv").open() as table:
            feed, product = csv.DictReader(table)
        self.assertEqual(feed["enthalpy_flow"], "30.0")
        self.assertEqual(product["flow_mol_comp[A]"], "3.0")
