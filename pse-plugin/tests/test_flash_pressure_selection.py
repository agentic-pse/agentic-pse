"""Verify the complete flash replay against the binary tie line and lever rule."""

import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/flash-pressure-selection"
ANALYSIS = EXAMPLE / "analyses/flash-pressure-selection"
# Half a reporting increment (0.1 mol/h or 0.1 percentage point).
FLOW_TOL = 0.05
PERCENT_TOL = 0.05


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


class FlashPressureSelectionTest(unittest.TestCase):
    def test_binary_flash_and_mass_basis_decision(self):
        with tempfile.TemporaryDirectory() as temporary:
            subprocess.run(
                [sys.executable, str(ANALYSIS / "scripts/run.py"), temporary],
                check=True, capture_output=True, text=True,
            )
            streams = read_csv(Path(temporary) / "results/streams.csv")
            decisions = read_csv(Path(temporary) / "results/decision.csv")

        # Willingham et al., Table 3, p. 240. The oracle uses the source rows,
        # with no imports from the runner or constants read from its input.
        benzene_psat = 0.001333224 * 10 ** (6.89324 - 1203.835 / (76.85 + 219.924))
        toluene_psat = 0.001333224 * 10 ** (6.95337 - 1343.943 / (76.85 + 219.377))
        pressures = (0.52, 0.56)
        self.assertEqual([float(row["pressure_bar"]) for row in decisions], list(pressures))
        self.assertCountEqual(
            [(float(row["pressure_bar"]), row["component"]) for row in streams],
            [(p, name) for p in pressures for name in ("benzene", "toluene")],
        )

        expected = {}
        for p in pressures:
            x = (p - toluene_psat) / (benzene_psat - toluene_psat)
            y = x * benzene_psat / p
            vapor = 100 * (0.5 - x) / (y - x)
            expected[p] = (y, 100 * vapor * y / 50)
            phase_fractions = {"benzene": (x, y), "toluene": (1 - x, 1 - y)}
            for row in streams:
                if float(row["pressure_bar"]) != p:
                    continue
                name = row["component"]
                with self.subTest(pressure_bar=p, component=name):
                    liquid_fraction, vapor_fraction = phase_fractions[name]
                    feed = float(row["feed_mol_h"])
                    liquid_flow = float(row["liquid_mol_h"])
                    vapor_flow = float(row["vapor_mol_h"])
                    closure = feed - (liquid_flow + vapor_flow)
                    self.assertEqual(feed, 50)
                    self.assertAlmostEqual(liquid_flow, (100 - vapor) * liquid_fraction, delta=FLOW_TOL)
                    self.assertAlmostEqual(vapor_flow, vapor * vapor_fraction, delta=FLOW_TOL)
                    self.assertAlmostEqual(closure, 0, delta=FLOW_TOL)
                    self.assertAlmostEqual(float(row["closure_mol_h"]), closure, delta=FLOW_TOL)

        for row, p in zip(decisions, pressures):
            y, recovery_pct = expected[p]
            # NIST WebBook molar masses, g/mol.
            wt_pct = 100 * y * 78.1118 / (y * 78.1118 + (1 - y) * 92.1384)
            with self.subTest(pressure_bar=p, check="purity and recovery"):
                self.assertAlmostEqual(float(row["benzene_recovery_pct"]), recovery_pct, delta=PERCENT_TOL)
                self.assertAlmostEqual(float(row["vapor_benzene_mol_pct"]), 100 * y, delta=PERCENT_TOL)
                self.assertAlmostEqual(
                    float(row["vapor_benzene_wt_pct"]), wt_pct, delta=PERCENT_TOL,
                    msg="Audited purity must be the benzene mass percentage",
                )
                self.assertEqual(float(row["minimum_benzene_wt_pct"]), 52.0)
                self.assertAlmostEqual(
                    float(row["preliminary_wrong_basis_margin_pp"]), 100 * y - 52, delta=PERCENT_TOL,
                )
                self.assertAlmostEqual(
                    float(row["audited_mass_basis_margin_pp"]), wt_pct - 52, delta=PERCENT_TOL,
                )

        self.assertEqual([row["preliminary_wrong_basis_pass"] for row in decisions], ["True", "True"])
        self.assertEqual([row["audited_mass_basis_pass"] for row in decisions], ["False", "True"])
        self.assertEqual([row["preliminary_wrong_basis_selected"] for row in decisions], ["True", "False"])
        self.assertEqual([row["audited_mass_basis_selected"] for row in decisions], ["False", "True"])


if __name__ == "__main__":
    unittest.main()
