"""Evidence checks run without site packages. Live checks need IDAES and Ipopt."""

import importlib.util
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

EXAMPLE = Path(__file__).resolve().parents[1]
ROOT = EXAMPLE / "analyses" / EXAMPLE.name
RESULTS = ROOT / "results"
SCRIPTS = ROOT / "scripts"
TOOLS = EXAMPLE.parents[1] / "plugin/scripts/idaes"
sys.path.insert(0, str(SCRIPTS))
import recompute as check


def live_available():
    if not importlib.util.find_spec("idaes"):
        return False
    import idaes
    import pyomo.environ as pyo

    return idaes and pyo.SolverFactory("ipopt").available(False)


class Offline(unittest.TestCase):
    def setUp(self):
        self.rows = check.read(RESULTS, "stage_summary")
        self.streams = check.read(RESULTS, "streams")

    def stage(self, i):
        return self.rows[i], [s for s in self.streams if s["stage"] == f"S{i}"]

    def test_all_checks(self):
        result = check.verify(RESULTS)
        for stage, values in result.items():
            for tool in [
                "static",
                "collect_idaes_diagnostics",
                "audit_scaling",
                "flowsheet_report",
            ]:
                data = json.loads(
                    (RESULTS / f"diagnostics/{stage}_{tool}.json").read_text()
                )
                self.assertIsInstance(data["findings"], list)
                if tool == "flowsheet_report":
                    self.assertEqual(data["summary"]["verdict"], values["verdict"])
                    for key, state in data["summary"]["checklist"].items():
                        self.assertEqual(values[key], state)
        self.assertEqual(len(self.streams), 15)

    def test_evidence(self):
        record = json.loads((RESULTS / "run_record.json").read_text())
        self.assertEqual(record["OMP_NUM_THREADS"], "1")
        self.assertIn("idaes", record["versions"])
        self.assertTrue({f"S{i}" for i in range(5)} <= record["wall_time_s"].keys())
        self.assertTrue((ROOT / "inputs/provenance.md").is_file())
        self.assertEqual(
            json.loads((ROOT / "inputs/case.json").read_text())["balance_rtol"], 1e-6
        )
        for file, fields in {
            "ipopt_trace": "stage iteration restoration inf_pr inf_du",
            "tool_findings": "stage tool finding_id severity location count",
            "ablations": "defect measurement value_with_defect value_rescued",
            "streams": "stage role name total_flow T P enthalpy_flow flow_mol_comp[benzene] flow_mol_comp[toluene]",
            "stage_summary": "stage dof iterations restoration_iters condition_number termination wall_time_s max_scaled_residual worst_equation verdict",
        }.items():
            self.assertTrue(set(fields.split()) <= check.read(RESULTS, file)[0].keys())
        swaps = check.read(RESULTS, "ablations")
        self.assertEqual({s["defect"] for s in swaps}, {"a1", "a2", "b", "c", "d"})
        for s in swaps:
            if s["measurement"] == "condition_number":
                self.assertGreater(float(s["value_with_defect"]), 1e12)
                self.assertLess(float(s["value_rescued"]), 1e8)
        self.assertEqual(
            [
                r["stage"]
                for r in check.read(RESULTS, "tool_findings")
                if r["finding_id"] == "SCALING_MIXED_MECHANISM"
            ],
            ["S0", "S1"],
        )
        for path in EXAMPLE.rglob("*"):
            if path.suffix in {".json", ".csv", ".md", ".py"}:
                self.assertNotRegex(
                    path.read_text(),
                    r"/(?:home|Users|tmp|var/tmp|root)/|[A-Z]:\\\\|Traceback \(most recent call last\):",
                    str(path),
                )

    def test_vapor_bias(self):
        row, streams = self.stage(4)
        vapor = next(s for s in streams if ".vap." in s["name"])
        k = "flow_mol_comp[benzene]"
        vapor[k] = float(vapor[k]) * (1 + 1e-5)
        self.assertGreater(check.evaluate(row, streams)["benzene_residual"], 1e-6)

    def test_duty_bias(self):
        row, streams = self.stage(4)
        row["heat_W"] = float(row["heat_W"]) * (1 + 1e-5)
        self.assertGreater(check.evaluate(row, streams)["energy_residual"], 1e-6)

    def test_matching_repeat_is_insufficient(self):
        row, streams = self.stage(3)
        for k in check.KEYS:
            row[k] = row["tight_" + k]
        result = check.evaluate(row, streams)
        self.assertEqual(result["tight_tolerance"], "pass")
        self.assertEqual(result["balance_closure"], "fail")

    def test_false_dof(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for name in ["stage_summary", "streams", "ipopt_trace"]:
                shutil.copy(RESULTS / f"{name}.csv", folder)
            path = folder / "stage_summary.csv"
            path.write_text(path.read_text().replace("S0,-1,", "S0,0,"))
            with self.assertRaisesRegex(ValueError, "DOF"):
                check.verify(folder)


@unittest.skipUnless(live_available(), "requires IDAES and Ipopt")
class Live(unittest.TestCase):
    def test_rebuild(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            subprocess.run(
                [sys.executable, "run.py", temp, "--ftpx-control"],
                cwd=SCRIPTS,
                check=True,
            )
            check.verify(folder)
            record = json.loads((folder / "run_record.json").read_text())
            print("Core seconds", record["core_wall_time_s"])
            if record["core_wall_time_s"] > 30:
                print("Core runtime exceeded the 30 s target")
            control = record["ftpx_control"]
            summary = control["summary"]
            self.assertEqual(summary["verdict"], "failed")
            self.assertAlmostEqual(
                summary["split_inlet_vapor_mol_s"], 0.087, delta=0.001
            )
            self.assertAlmostEqual(
                check.evaluate(summary, control["streams"])["energy_residual"],
                0.000763,
                delta=1e-6,
            )
            for k in ["physical_exit", "cold_start", "tight_tolerance"]:
                self.assertEqual(summary[k], "pass")
            base = check.read(RESULTS, "stage_summary")[-1]
            live = check.read(folder, "stage_summary")[-1]
            for key, value in base.items():
                if key == "wall_time_s":
                    continue
                if key in {
                    "dof",
                    "iterations",
                    "restoration_iters",
                    "stage",
                    "termination",
                    "exit_message",
                    "worst_equation",
                    "cold_exit",
                    "tight_exit",
                    "physical_exit",
                    "cold_start",
                    "tight_tolerance",
                    "balance_closure",
                    "verdict",
                }:
                    self.assertEqual(live[key], value, key)
                else:
                    self.assertTrue(
                        math.isclose(
                            float(live[key]), float(value), rel_tol=1e-6, abs_tol=1e-6
                        ),
                        key,
                    )

    def cli(self, tool, *args):
        child = subprocess.run(
            [sys.executable, TOOLS / (tool + ".py"), "--json", *args],
            cwd=SCRIPTS,
            text=True,
            capture_output=True,
        )
        self.assertIn(child.returncode, [0, 1], child.stderr + child.stdout[-500:])
        return json.loads(child.stdout)

    def test_replays(self):
        diag = self.cli(
            "collect_idaes_diagnostics",
            "--file",
            "rescue_model.py",
            "--builder",
            "build_stage0",
        )
        self.assertEqual(diag["summary"]["dof"], -1)
        for name, expected in [
            ("seeded_defects.py", ["SCALING_MIXED_MECHANISM"]),
            ("rescue_model.py", []),
        ]:
            audit = self.cli("audit_scaling", "--static", name)
            self.assertEqual([f["id"] for f in audit["findings"]], expected)
        flow = self.cli(
            "flowsheet_report",
            "--module",
            "rescue_model",
            "--inlet",
            "fs.feed.properties[0]",
            "--outlet",
            "fs.vap.properties[0]",
            "--outlet",
            "fs.liq.properties[0]",
            "--key",
            "fs.vap.flow_mol[0]",
            "--key",
            "heat_in",
            "--key",
            "fs.liq.properties[0].temperature",
            "--resolve",
            "rescue_model:tighten",
        )
        self.assertEqual(flow["summary"]["verdict"], "converged", flow)


if __name__ == "__main__":
    unittest.main()
