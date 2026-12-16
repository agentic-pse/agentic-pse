"""Run the five attempts and retain portable evidence, never solver logs."""

import argparse
from collections import Counter
from contextlib import redirect_stdout
import csv
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from types import SimpleNamespace

import numpy as np
import pyomo.environ as pyo
from idaes.core.scaling.util import get_jacobian, jacobian_cond, get_scaling_factor
from idaes.core.util.model_statistics import degrees_of_freedom
import rescue_model as model
import seeded_defects

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4] / "plugin/scripts/idaes"))
import audit_scaling
import collect_idaes_diagnostics as diagnostics
import flowsheet_report as report
import idaes_common as common

CASE = model.CASE
ARGS = SimpleNamespace(
    out_dir=None, balance_rtol=CASE["balance_rtol"], compare_rtol=CASE["compare_rtol"]
)


def save(path, data):
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if k != "traceback"}
        if isinstance(x, list):
            return [clean(v) for v in x]
        if isinstance(x, str):
            return re.sub(
                r"(?<!\w)/(?:[^/\s]+/)+[^\s]*",
                "[path]",
                x.split("Traceback (most recent call last)")[0],
            )
        return x

    path.write_text(json.dumps(clean(data), indent=2, allow_nan=False) + "\n")


def table(path, rows):
    with path.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def keys(m):
    return dict(
        heat_W=m.heat_in,
        vapor_mol_s=m.fs.vap.flow_mol[0].value,
        liquid_K=m.fs.liq.properties[0].temperature.value,
    )


def trace(stage, log):
    for match in re.finditer(
        r"^\s*(\d+)(r?)\s+[-+.\deE]+\s+([-+.\deE]+)\s+([-+.\deE]+)\s+", log, re.M
    ):
        i, r, p, d = match.groups()
        yield dict(
            stage=stage,
            iteration=int(i),
            restoration=int(bool(r)),
            inf_pr=float(p),
            inf_du=float(d),
        )


def compare(base, trial):
    return max(
        abs(a - trial[k]) / max(abs(a), abs(trial[k]), 1e-12) for k, a in base.items()
    )


def swaps(m):
    def metrics(block):
        jac, _ = get_jacobian(block)
        s = np.linalg.svd(jac.toarray(), compute_uv=False)
        return {"condition_number": s[0] / s[-1], "sigma_min": s[-1]}

    base = metrics(m)
    pressure = m.clone()
    seeded_defects.close_pressure_loop(pressure.fs, CASE["flash_Pa"])
    rows = [
        (
            "a1",
            "dof",
            degrees_of_freedom(model.assemble(0)),
            degrees_of_freedom(pressure),
        )
    ]
    partial = model.assemble(1)
    for v in m.component_data_objects(pyo.Var):
        partial.find_component(v.name).set_value(v.value, skip_validation=True)
    seeded_defects.scale_seeded(partial.fs)
    for defect, block in [("a2", pressure), ("b", partial)]:
        for name, val in metrics(block).items():
            rows.append((defect, name, val, base[name]))
    return rows


def largest_residual(m):
    # Use exported row factors, with unity for the unscaled seeded equations.
    residuals = []
    for c in m.component_data_objects(pyo.Constraint, active=True):
        value = pyo.value(c.body, exception=False)
        if value is not None:
            factor = get_scaling_factor(c) or 1
            residuals.append((abs(value - pyo.value(c.lower)) * factor, c.name))
    return max(residuals)


def sensitivity(m):
    trial = m.clone()
    state = trial.fs.liq.properties[0]
    state.eps_1_Vap_Liq.set_value(pyo.value(state.eps_1_Vap_Liq) / 2)
    with redirect_stdout(io.StringIO()):
        model.solve(trial)
    return dict(
        termination=trial.termination,
        eps_K=pyo.value(state.eps_1_Vap_Liq),
        delta_K=state.temperature.value
        - trial.fs.flash.control_volume.properties_out[0].temperature.value,
        heat_W=trial.heat_in,
        vapor_mol_s=trial.fs.vap.flow_mol[0].value,
    )


def measure(m, stage, log, cold, out, findings):
    records = list(trace(stage, log))
    static = "seeded_defects.py" if m.stage < 2 else "rescue_model.py"
    audit = audit_scaling.audit_model(m)
    source = audit_scaling.audit_source((HERE / static).read_text(), static)
    diag = diagnostics.collect(m)
    streams = [
        report.live_stream(m, f"fs.{name}.properties[0]", role)
        for name, role in [("feed", "inlet"), ("vap", "outlet"), ("liq", "outlet")]
    ]
    rows = [dict(stage=stage, **report.stream_row(s, [])) for s in streams]
    base = keys(m)
    data = dict(
        termination=m.termination,
        streams=streams,
        heat_in=m.heat_in,
        work_in=m.work_in,
        solutions=dict(base=base),
    )
    row = dict(
        stage=stage,
        dof=diag["summary"]["dof"],
        termination=m.termination,
        exit_message=re.search("EXIT: (.*)", log)[1],
        iterations=records[-1]["iteration"] if records else 0,
        restoration_iters=sum(x["restoration"] for x in records),
        condition_number=audit["summary"].get("condition_number"),
        idaes_condition=jacobian_cond(m) if m.stage else None,
        flash_K=m.fs.flash.control_volume.properties_out[0].temperature.value,
        liquid_vapor_mol_s=m.fs.liq.properties[0].flow_mol_phase["Vap"].value,
        **base,
    )
    row["split_inlet_vapor_mol_s"] = (
        m.fs.split.mixed_state[0].flow_mol_phase["Vap"].value
    )
    row["eps_K"] = pyo.value(m.fs.liq.properties[0].eps_1_Vap_Liq)
    row["max_scaled_residual"], row["worst_equation"] = largest_residual(m)
    if m.stage >= 3:
        data["cold_exit"], data["solutions"]["cold_start"] = cold[stage]
        with redirect_stdout(io.StringIO()):
            model.tighten(m)
        data["tight_exit"] = m.termination
        data["solutions"]["tight_tol"] = keys(m)
    for label, trial in [("cold", "cold_start"), ("tight", "tight_tol")]:
        values = data["solutions"].get(trial)
        row[label + "_exit"] = data.get(label + "_exit")
        row[label + "_rtol"] = compare(base, values) if values else None
        for k in base:
            row[label + "_" + k] = values[k] if values else None
    flow = report.report(data, ARGS)
    for name, result in [
        ("audit_scaling", audit),
        ("static", common.envelope("audit_scaling", source, {})),
        ("collect_idaes_diagnostics", diag),
        ("flowsheet_report", flow),
    ]:
        save(out / "diagnostics" / f"{stage}_{name}.json", result)
        counts = Counter(
            (f["id"], f["severity"], f["location"]) for f in result["findings"]
        )
        for (code, level, loc), n in counts.items():
            findings.append(
                dict(
                    stage=stage,
                    tool=name,
                    finding_id=code,
                    severity=level,
                    location=loc,
                    count=n,
                )
            )
    for name in ["benzene", "toluene", "energy"]:
        field = "enthalpy_flow" if name == "energy" else f"flow_mol_comp[{name}]"
        a, b, c = [r[field] for r in rows]
        duty = base["heat_W"] if name == "energy" else 0
        row[name + "_residual"] = abs(a + duty - (b + c)) / max(
            abs(a), abs(b + c), 1e-12 * max(abs(duty), 1)
        )
    row.update(flow["summary"]["checklist"], verdict=flow["summary"]["verdict"])
    return row, rows, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "out_dir", type=Path, nargs="?", default=HERE.parent / "results"
    )
    parser.add_argument("--ftpx-control", action="store_true")
    parser.add_argument("--cold", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    stages = {f"S{i}": (i, False) for i in range(5)}
    if args.ftpx_control:
        stages["FTPx"] = (4, True)
    if args.cold:
        repeats = {}
        for stage, (i, ftpx) in stages.items():
            if i >= 3 and ftpx == args.ftpx_control:
                with redirect_stdout(io.StringIO()):
                    m = model.build(i, ftpx)
                repeats[stage] = (m.termination, keys(m))
        print(json.dumps(repeats))
        return
    start = time.perf_counter()
    out = args.out_dir
    (out / "diagnostics").mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, __file__, "--cold"]
    cold = json.loads(subprocess.check_output(cmd, text=True).splitlines()[-1])
    summary, streams, history, findings = [], [], [], []
    record = dict(
        versions=common.environment(),
        OMP_NUM_THREADS=os.getenv("OMP_NUM_THREADS"),
        solver_options=dict(
            nlp_scaling_method="user-scaling",
            max_iter=100,
            loose=CASE["loose"],
            strict=CASE["strict"],
        ),
        tear_history={},
        wall_time_s={},
        ftpx_control="not requested",
    )
    for stage, (i, ftpx) in stages.items():
        if ftpx:
            cold = json.loads(
                subprocess.check_output(
                    cmd + ["--ftpx-control"], text=True
                ).splitlines()[-1]
            )
        tick = time.perf_counter()
        with redirect_stdout(io.StringIO()) as log:
            m = model.build(i, ftpx)
        if stage == "S4":
            ablations = swaps(m)
            record["half_eps_liquid_product"] = sensitivity(m)
        record["tear_history"][stage] = getattr(m, "tear_history", [])
        text = log.getvalue()
        record["solver"] = re.search("This is Ipopt version .*", text)[0]
        row, rows, steps = measure(m, stage, text, cold, out, findings)
        record["wall_time_s"][stage] = row["wall_time_s"] = time.perf_counter() - tick
        print(
            stage,
            row["termination"],
            row["verdict"],
            row["energy_residual"],
            flush=True,
        )
        if ftpx:
            record["ftpx_control"] = dict(summary=row, streams=rows, trace=steps)
        else:
            summary.append(row)
            streams.extend(rows)
            history.extend(steps)
            record["core_wall_time_s"] = time.perf_counter() - start
    for defect, i in [("c", 2), ("d", 3)]:
        for metric in ["restoration_iters", "energy_residual"]:
            ablations.append(
                (defect, metric, summary[i][metric], summary[i + 1][metric])
            )
    table(
        out / "ablations.csv",
        [
            dict(
                zip(["defect", "measurement", "value_with_defect", "value_rescued"], r)
            )
            for r in ablations
        ],
    )
    for name, rows in [
        ("stage_summary", summary),
        ("streams", streams),
        ("ipopt_trace", history),
        ("tool_findings", findings),
    ]:
        table(out / f"{name}.csv", rows)
    save(out / "run_record.json", record)


if __name__ == "__main__":
    main()
