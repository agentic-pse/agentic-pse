"""Check retained evidence with only the Python standard library."""

import csv
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("heat_W", "vapor_mol_s", "liquid_K")
FIELDS = ("benzene", "toluene", "energy")


def read(folder, name):
    with (folder / f"{name}.csv").open() as f:
        return list(csv.DictReader(f))


def number(x):
    v = float(x)
    if not math.isfinite(v):
        raise ValueError("Nonfinite evidence")
    return v


def evaluate(row, streams):
    if sorted(s["role"] for s in streams) != ["inlet", "outlet", "outlet"]:
        raise ValueError("Expected one feed and two products")
    result = {}
    physical = row["termination"] == "optimal"
    for name in FIELDS:
        key = "enthalpy_flow" if name == "energy" else f"flow_mol_comp[{name}]"
        incoming = next(number(s[key]) for s in streams if s["role"] == "inlet")
        outgoing = sum(number(s[key]) for s in streams if s["role"] == "outlet")
        supply = number(row["heat_W"]) if name == "energy" else 0
        result[name + "_residual"] = abs((incoming + supply) - outgoing) / max(
            abs(incoming), abs(outgoing), 1e-12 * max(1, abs(supply))
        )
        if name != "energy":
            physical &= all(
                number(s[key]) >= -1e-12 and number(s["total_flow"]) >= 0
                for s in streams
            )
    checks = {
        "physical_exit": "pass" if physical else "fail",
        "balance_closure": "pass" if max(result.values()) <= 1e-6 else "fail",
    }
    for prefix, label in [("cold", "cold_start"), ("tight", "tight_tolerance")]:
        status = row[prefix + "_exit"]
        if not status:
            checks[label] = "not_run"
            continue
        pairs = [(number(row[k]), number(row[prefix + "_" + k])) for k in KEYS]
        error = max(abs(a - b) / max(abs(a), abs(b), 1e-12) for a, b in pairs)
        result[prefix + "_rtol"] = error
        checks[label] = "pass" if status == "optimal" and error <= 1e-4 else "fail"
    verdict = (
        "failed"
        if "fail" in checks.values()
        else "incomplete"
        if "not_run" in checks.values()
        else "converged"
    )
    return dict(**result, **checks, verdict=verdict)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(folder):
    rows = read(folder, "stage_summary")
    streams = read(folder, "streams")
    trace = read(folder, "ipopt_trace")
    require([r["stage"] for r in rows] == [f"S{i}" for i in range(5)], "stage order")
    require([int(r["dof"]) for r in rows] == [-1, 0, 0, 0, 0], "DOF ladder")
    results = {}
    for r in rows:
        stage = r["stage"]
        observed = evaluate(r, [s for s in streams if s["stage"] == stage])
        for k, v in observed.items():
            require(
                v == r[k]
                if isinstance(v, str)
                else math.isclose(v, number(r[k]), rel_tol=1e-9),
                f"{stage} {k}",
            )
        results[stage] = observed
        steps = [s for s in trace if s["stage"] == stage]
        require(
            [int(x["iteration"]) for x in steps]
            == ([] if stage == "S0" else list(range(int(r["iterations"]) + 1))),
            stage + " iteration sequence",
        )
        require(
            sum(int(x["restoration"]) for x in steps) == int(r["restoration_iters"]),
            stage + " restoration",
        )
    zero, one, two, three, four = rows
    require("too few degrees" in zero["exit_message"].lower(), "overspecification")
    require(
        one["termination"] != "optimal" and number(one["condition_number"]) > 1e8,
        "partial scaling",
    )
    require(
        int(two["restoration_iters"]) > 0 and two["balance_closure"] == "fail",
        "cold failure",
    )
    require(
        three["physical_exit"] == three["cold_start"] == "pass"
        and three["tight_tolerance"] == three["balance_closure"] == "fail",
        "false optimum",
    )
    require(
        [r["verdict"] for r in rows] == ["failed"] * 4 + ["converged"], "verdict ladder"
    )
    require(
        int(four["restoration_iters"]) == 0
        and all(
            0 < number(four[k]) < 1e8 for k in ("condition_number", "idaes_condition")
        ),
        "conditioning",
    )
    require(
        max(number(four[k + "_residual"]) for k in FIELDS) < 1e-6
        and max(number(four[k + "_rtol"]) for k in ("cold", "tight")) < 1e-4,
        "S4 limits",
    )
    return results


if __name__ == "__main__":
    try:
        print(
            json.dumps(
                verify(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results"),
                indent=2,
            )
        )
    except (ValueError, KeyError, OSError) as exc:
        print(json.dumps({"error": str(exc)}))
        sys.exit(1)
