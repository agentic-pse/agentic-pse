"""Code and solution verification for the heat-equation example's FTCS and Crank-Nicolson solvers."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
import unittest

import numpy as np


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/heat-equation"
ANALYSIS = EXAMPLE / "analyses/heat_verification"
sys.path.insert(0, str(EXAMPLE / "src"))

from heat_verification import (  # noqa: E402
    amplification_factor,
    field_errors,
    observed_orders,
    reference_solution,
    richardson_error_bound,
    semidiscrete_reference,
    solve_crank_nicolson,
    solve_ftcs,
)


SOLVERS = {"ftcs": solve_ftcs, "crank-nicolson": solve_crank_nicolson}
EPS = np.finfo(np.float64).eps
CONDITIONS = json.loads((ANALYSIS / "inputs/case.json").read_text(encoding="utf-8"))["conditions"]


def retained_rows(study: str, method: str) -> list[dict[str, str]]:
    with (ANALYSIS / "figures/refinement/output/refinement.csv").open(encoding="utf-8") as stream:
        return [row for row in csv.DictReader(stream) if row["study"] == study and row["method"] == method]


class HeatEquationExampleTest(unittest.TestCase):
    def test_solvers_reproduce_the_independent_single_mode_amplification(self):
        # Code verification: on the first sine mode each scheme must equal g(mu, r)**steps
        # from the Fourier-mode oracle written out here, not the solver's own helper.
        intervals, steps = 16, 64
        sine_squared = np.sin(np.pi / intervals / 2.0) ** 2
        for method, solver in SOLVERS.items():
            with self.subTest(method=method):
                result = solver(intervals, 0.1, steps)
                r = result.diffusion_number
                if method == "ftcs":
                    factor = 1.0 - 4.0 * r * sine_squared
                else:
                    factor = (1.0 - 2.0 * r * sine_squared) / (1.0 + 2.0 * r * sine_squared)
                expected = factor**steps * np.sin(np.pi * result.xi)
                expected[[0, -1]] = 0.0
                roundoff = 64.0 * EPS * steps
                np.testing.assert_allclose(result.theta, expected, atol=roundoff, rtol=64.0 * EPS)
                self.assertEqual(result.theta[0], 0.0)
                self.assertEqual(result.theta[-1], 0.0)
                self.assertLessEqual(result.max_linear_residual, roundoff)

    def test_ftcs_rejects_linearly_unstable_steps(self):
        with self.assertRaisesRegex(ValueError, r"diffusion_number <= 0.5"):
            solve_ftcs(intervals=10, final_fo=0.1, steps=10)  # r = 1.0

    def test_crank_nicolson_stability_does_not_imply_monotonicity(self):
        worst_mode_cn = float(amplification_factor("crank-nicolson", np.pi, 4.0))
        self.assertTrue(-1.0 < worst_mode_cn < 0.0, worst_mode_cn)
        self.assertLess(float(amplification_factor("ftcs", np.pi, 0.51)), -1.0)

    def test_refinement_orders_and_retained_table_agree_with_a_fresh_calculation(self):
        # Combined refinement at fixed r is second order for both schemes. Isolated
        # time refinement against the semidiscrete reference separates FTCS (first
        # order) from Crank-Nicolson (second order).
        final_fo = CONDITIONS["final_fo"]
        r = CONDITIONS["combined_diffusion_number"]
        n_time = CONDITIONS["temporal_intervals"]
        studies = {
            "combined": [
                (n, round(final_fo * n**2 / r), reference_solution(np.linspace(0, 1, n + 1), final_fo))
                for n in CONDITIONS["combined_intervals"]
            ],
            "temporal": [
                (n_time, steps, semidiscrete_reference(n_time, final_fo))
                for steps in CONDITIONS["temporal_steps"]
            ],
        }
        targets = {("combined", "ftcs"): 2.0, ("combined", "crank-nicolson"): 2.0,
                   ("temporal", "ftcs"): 1.0, ("temporal", "crank-nicolson"): 2.0}
        for (study, method), target in targets.items():
            with self.subTest(study=study, method=method):
                results = [SOLVERS[method](n, final_fo, steps) for n, steps, _ in studies[study]]
                errors = [field_errors(result.theta, reference).linf
                          for result, (_, _, reference) in zip(results, studies[study])]

                self.assertTrue(np.all(np.diff(errors) < 0.0), errors)
                orders = observed_orders(errors)
                # Same derived tolerance as the retained study: order drift plus floating allowance.
                tolerance = 2.0 * abs(orders[-1] - orders[-2]) + 64.0 * EPS / errors[-1]
                self.assertLessEqual(abs(orders[-1] - target), tolerance, orders)
                bound = richardson_error_bound(results[-2].theta, results[-1].theta, target)
                self.assertLessEqual(errors[-1], bound)

                retained = retained_rows(study, method)
                self.assertEqual([int(row["steps"]) for row in retained], [result.steps for result in results])
                # Stale-table check; the allowance is the accumulated roundoff on the unit-scale field.
                np.testing.assert_allclose([float(row["linf_error"]) for row in retained], errors,
                                           rtol=0.0, atol=64.0 * EPS * results[-1].steps)
                self.assertTrue(all(row["value_accepted"] == "True" for row in retained[1:]))
                self.assertEqual(retained[-1]["order_accepted"], "True")


if __name__ == "__main__":
    unittest.main()
