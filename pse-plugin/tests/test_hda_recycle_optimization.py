"""Verify the HDA recycle optimization, global bound, and PC-SAFT comparison."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/hda-recycle-optimization"
ANALYSIS = EXAMPLE / "analyses/hda-recycle-optimization"
RECOMPUTE = ANALYSIS / "scripts/recompute.py"
RUN_SCRIPT = ANALYSIS / "scripts/run.py"


def _ipopt_executable() -> str | None:
    env_bin = os.environ.get("IPOPT_EXECUTABLE")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    which_bin = shutil.which("ipopt")
    if which_bin:
        return which_bin
    idaes_bin = Path.home() / ".idaes" / "bin" / "ipopt"
    return str(idaes_bin) if idaes_bin.is_file() else None


def _live_solver_stack_available() -> bool:
    if _ipopt_executable() is None:
        return False
    try:
        import epcsaft  # noqa: F401
        import pyomo.environ  # noqa: F401
    except ImportError:
        return False
    return True


class HdaRecycleOptimizationTest(unittest.TestCase):
    def test_offline_recomputation_and_global_bound_certification(self):
        proc = subprocess.run(
            [sys.executable, str(RECOMPUTE)],
            check=True,
            capture_output=True,
            text=True,
        )
        report = json.loads(proc.stdout)
        self.assertTrue(report["all_checks_passed"])

        for key in ("local_cw_audit", "global_chilled_audit"):
            audit = report[key]
            self.assertLess(audit["mass_closure_kg_h"], 1e-2)
            self.assertLess(audit["carbon_closure_kmol_h"], 1e-4)
            self.assertLess(audit["hydrogen_closure_kmol_h"], 1e-4)
            self.assertLess(audit["max_unit_species_error_kmol_h"], 1e-4)
            self.assertLess(audit["profit_diff_MUSD_per_yr"], 5e-4)
            self.assertTrue(audit["kkt_strict_local_max"])
            self.assertTrue(all(ev < 0.0 for ev in audit["reduced_hessian_eigs"]))

        local_p = report["local_profit_MUSD_per_yr"]
        global_p = report["global_profit_MUSD_per_yr"]
        ub = report["certified_global_upper_bound_MUSD_per_yr"]
        gap = report["certified_gap_MUSD_per_yr"]

        # Opposing bound strictly overturns local optimum and certifies global incumbent
        self.assertGreater(ub, local_p + 0.15)
        self.assertGreater(global_p, local_p + 0.15)
        self.assertLessEqual(global_p, ub + 1e-12)
        self.assertLessEqual(gap, 0.002)
        self.assertLess(report["certified_gap_pct"], 0.015)

        # Ideal-vs-PC-SAFT discrepancy materially exceeds reporting increment (0.001 M$/yr)
        self.assertLess(report["vle_profit_shift_local_cw_MUSD_per_yr"], -0.40)
        self.assertLess(report["vle_profit_shift_global_chilled_MUSD_per_yr"], -0.10)

    def test_retained_input_hashes_and_no_private_paths(self):
        expected_hashes = {
            "hda_pc_saft_parameters.json": "c41ac486efe3f19ce455029796c6abbf937d4d27c3c51018f83f966d4d8d6822",
            "nasa9_hda_species.json": "d1341f0776cd4c5512bb09d4e51bbbee53b15c513caa996e743aac113faac39b",
        }
        for filename, expected in expected_hashes.items():
            digest = hashlib.sha256((ANALYSIS / "inputs" / filename).read_bytes()).hexdigest()
            self.assertEqual(digest, expected)

        forbidden = re.compile(r"/home/|agent-heavy|Zotero\s+[A-Z0-9]{8}")
        for path in EXAMPLE.rglob("*"):
            if (
                not path.is_file()
                or "__pycache__" in path.parts
                or path.suffix.lower() in {".pdf", ".png", ".pyc"}
            ):
                continue
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(forbidden.search(text), f"Forbidden private reference in {path}")

    def test_falsification_detects_broken_stream_balance_and_invalid_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp)
            shutil.copytree(ANALYSIS / "results", scratch / "results")

            # Perturb a single stream flow to break species/mass closure
            stream_path = scratch / "results/streams_global_chilled.csv"
            lines = stream_path.read_text(encoding="utf-8").splitlines()
            for idx, line in enumerate(lines):
                if line.startswith("benzene_product,"):
                    parts = line.split(",")
                    parts[3] = f"{float(parts[3]) + 1.0:.8f}"
                    lines[idx] = ",".join(parts)
                    break
            stream_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            bad = subprocess.run([sys.executable, str(RECOMPUTE), str(scratch)], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0, "recompute.py must reject a broken benzene balance")

        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp)
            shutil.copytree(ANALYSIS / "results", scratch / "results")
            bound_path = scratch / "results/bound_certification.json"
            data = json.loads(bound_path.read_text(encoding="utf-8"))
            data["certified_global_upper_bound_MUSD_per_yr"] = 20.50
            bound_path.write_text(json.dumps(data), encoding="utf-8")

            bad = subprocess.run([sys.executable, str(RECOMPUTE), str(scratch)], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0, "recompute.py must reject a tampered upper bound")

    @unittest.skipUnless(_live_solver_stack_available(), "requires pyomo, ipopt, and epcsaft")
    def test_live_pyomo_ipopt_and_epcsaft_replay(self):
        retained = json.loads((ANALYSIS / "results/optimization_summary.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp)
            subprocess.run(
                [sys.executable, str(RUN_SCRIPT), str(scratch)],
                check=True,
                capture_output=True,
                text=True,
            )
            recomp = subprocess.run(
                [sys.executable, str(RECOMPUTE), str(scratch)],
                check=True,
                capture_output=True,
                text=True,
            )
            report = json.loads(recomp.stdout)
            self.assertTrue(report["all_checks_passed"])

            live = json.loads((scratch / "results/optimization_summary.json").read_text(encoding="utf-8"))
            for key in ("local_cw_optimum", "global_chilled_optimum"):
                self.assertEqual(live[key]["termination_condition"], "optimal")
                self.assertLess(live[key]["max_constraint_residual"], 1e-8)
                self.assertAlmostEqual(
                    live[key]["economics_MUSD_per_yr"]["profit"],
                    retained[key]["economics_MUSD_per_yr"]["profit"],
                    delta=5e-4,
                )
                self.assertAlmostEqual(
                    live[key]["decisions"]["flash_temperature_T_F_K"],
                    retained[key]["decisions"]["flash_temperature_T_F_K"],
                    delta=5e-3,
                )
            for op in ("local_cw", "global_chilled"):
                self.assertAlmostEqual(
                    live["vle_comparison_headline"][op]["pcsaft_closed_loop_profit_MUSD_per_yr"],
                    retained["vle_comparison_headline"][op]["pcsaft_closed_loop_profit_MUSD_per_yr"],
                    delta=5e-4,
                )


if __name__ == "__main__":
    unittest.main()
