"""Check flowsheet convergence from JSON or a trusted model builder.

Live builders return a solved model with termination, optional generation,
heat_in and work_in, and streams with the report schema's attributes.
The optional resolve(model) callback tightens and solves the model in place.
"""

import argparse
import csv
import importlib
import json
import math
import sys
from pathlib import Path

from idaes_common import (
    add_common_cli_args, emit, envelope, finding, load_target, optional_import,
    resolve_block, run_fresh, value,
)

TOOL = "flowsheet_report"
ROLES = ("inlet", "outlet", "internal")


def number(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError(f"Expected a finite number, got {x!r}")
    return float(x)


def stream_row(stream, findings):
    name, role = stream["name"], stream["role"]
    if role not in ROLES:
        raise ValueError(f"Unknown stream role {role!r}")
    basis = "flow_mol_comp" if "flow_mol_comp" in stream else "flow_mass_comp"
    flows = {k: number(v) for k, v in stream[basis].items()}
    total = number(stream.get("total_flow", sum(flows.values())))
    invalid = {k: v for k, v in flows.items() if v < -1e-12}
    for field in ("mole_frac", "mass_frac"):
        fractions = stream.get(field, {})
        if not isinstance(fractions, dict):
            fractions = {"": fractions}
        for key, fraction in fractions.items():
            if not 0 <= number(fraction) <= 1:
                invalid[f"{field}[{key}]"] = fraction
    if total < 0 or invalid:
        findings.append(finding("NONPHYSICAL_STREAM", "error", "Invalid flow or fraction",
                                name, total_flow=total, invalid=invalid))
    row = {"name": name, "role": role, "total_flow": total}
    for key in ("T", "P", "enthalpy_flow"):
        row[key] = number(stream[key]) if stream.get(key) is not None else None
    row.update({f"{basis}[{k}]": v for k, v in flows.items()})
    return row


def balances(rows, data, tolerance, findings):
    sides = [[r for r in rows if r["role"] == role] for role in ("inlet", "outlet")]
    missing = [r["name"] for side in sides for r in side if r["enthalpy_flow"] is None]
    if missing:
        findings.append(finding("CHECK_NOT_RUN", "warning", "Missing boundary enthalpy flow",
                                "energy_balance", streams=missing, check="energy_balance"))
    if not all(sides):
        return "not_run"
    generation = data.get("generation", {})
    components = set(generation)
    boundary = [s for s in data["streams"] if s["role"] != "internal"]
    basis = "flow_mol_comp" if "flow_mol_comp" in boundary[0] else "flow_mass_comp"
    for stream in boundary:
        if basis not in stream:
            raise ValueError("Mixed mass and molar flow bases")
        components.update(stream[basis])
    checks = [(k, f"{basis}[{k}]", number(generation.get(k, 0)))
              for k in sorted(components)]
    status = "pass" if checks and not missing else "not_run"
    if not missing:
        checks.append(("energy", "enthalpy_flow",
                       number(data.get("heat_in", 0)) + number(data.get("work_in", 0))))
    for component, field, gen in checks:
        incoming, outgoing = (number(sum(r.get(field, 0) for r in side)) for side in sides)
        scale = max(abs(incoming), abs(outgoing), abs(gen), 1.0)
        residual = abs(number(incoming + gen - outgoing)) / max(
            abs(incoming), abs(outgoing), 1e-12 * scale)
        if residual > tolerance:
            status = "fail"
            findings.append(finding(
                "BALANCE_NOT_CLOSED", "error", f"Unclosed {component} balance",
                component=component, generation=gen, relative_residual=residual,
                tolerance=tolerance, **{"in": incoming, "out": outgoing}))
    return status


def compare(base, trial, code, tolerance, findings, termination="optimal"):
    if termination.lower() != "optimal":
        findings.append(finding(code, "error", "Nonoptimal repeat solve", termination=termination))
        return "fail"
    if trial is None or not base:
        return "not_run"
    status = "pass"
    for key, a in base.items():
        a = number(a)
        b = trial.get(key)
        if b is not None:
            b = number(b)
            if abs(a - b) / max(abs(a), abs(b), 1e-12) <= tolerance:
                continue
        status = "fail"
        findings.append(finding(code, "error", "Missing or inconsistent solution value",
                                key, base=a, trial=b, tolerance=tolerance))
    return status


def report(data, args):
    findings = []
    rows = [stream_row(s, findings) for s in data["streams"]]
    physical = str(data.get("termination")).lower() == "optimal" and not findings
    if not physical:
        findings.append(finding("CHECK_PHYSICAL_EXIT_FAILED", "error",
                                "Expected optimal termination and physical streams",
                                termination=data.get("termination")))
    solutions = data.get("solutions", {})
    base = solutions.get("base")
    checklist = {
        "physical_exit": "pass" if physical else "fail",
        "cold_start": compare(base, solutions.get("cold_start"), "CHECK_COLD_START_FAILED",
                              args.compare_rtol, findings, data.get("cold_exit", "optimal")),
        "tight_tolerance": compare(base, solutions.get("tight_tol"), "CHECK_TIGHT_TOL_FAILED",
                                   args.compare_rtol, findings, data.get("tight_exit", "optimal")),
        "balance_closure": balances(rows, data, args.balance_rtol, findings),
    }
    for check, state in checklist.items():
        if check == "balance_closure" and any(f["location"] == "energy_balance" for f in findings):
            continue
        if state == "not_run":
            findings.append(finding("CHECK_NOT_RUN", "warning", f"No evidence for {check}",
                                    check=check))
    if "fail" in checklist.values() or any(f["severity"] == "error" for f in findings):
        verdict = "failed"
    elif "not_run" in checklist.values():
        verdict = "incomplete"
    else:
        verdict = "converged"
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        fields = ["name", "role", "T", "P", "enthalpy_flow", "total_flow"]
        fields += sorted({k for row in rows for k in row if k not in fields})
        with (args.out_dir / "stream_table.csv").open("w", newline="", encoding="utf-8") as table:
            writer = csv.DictWriter(table, fields)
            writer.writeheader()
            writer.writerows(rows)
    summary = dict(verdict=verdict, checklist=checklist, units=data.get("units", {}))
    return envelope(TOOL, findings, summary, status="ok" if verdict == "converged" else "findings")


def live_stream(model, path, role):
    stream = resolve_block(model, path)
    row = dict(name=path, role=role)
    material = getattr(stream, "get_material_flow_terms", None)
    enthalpy = getattr(stream, "get_enthalpy_flow_terms", None)
    if material or enthalpy:
        params = getattr(stream, "params", None)
        if params is None:
            params = getattr(getattr(stream, "config", None), "parameters", stream)
        phases = list(params.phase_list)
    if material:
        pairs = getattr(stream, "phase_component_set", None)
        if pairs is None:
            pairs = ((p, j) for p in phases for j in params.component_list)
        basis = getattr(stream, "get_material_flow_basis", lambda: None)()
        field = "flow_mol_comp" if getattr(basis, "name", basis) == "molar" else "flow_mass_comp"
        flows = row[field] = {}
        for p, j in pairs:
            flows[str(j)] = flows.get(str(j), 0) + number(value(material(p, j)))
    elif getattr(stream, "flow_mass_comp", None) is not None:
        row["flow_mass_comp"] = {str(j): number(value(v)) for j, v in stream.flow_mass_comp.items()}
    elif getattr(stream, "flow_mol_comp", None) is not None:
        row["flow_mol_comp"] = {str(j): number(value(v)) for j, v in stream.flow_mol_comp.items()}
    else:
        flows = row["flow_mol_comp"] = {}
        for (_, j), v in stream.flow_mol_phase_comp.items():
            flows[str(j)] = flows.get(str(j), 0) + number(value(v))
    if enthalpy:
        try:
            terms = [value(enthalpy(p)) for p in phases]
            if terms and None not in terms:
                row["enthalpy_flow"] = sum(terms)
        except NotImplementedError:
            pass
    elif getattr(stream, "enthalpy_flow", None) is not None:
        row["enthalpy_flow"] = value(stream.enthalpy_flow)
    elif getattr(stream, "enth_mol", None) is not None and hasattr(stream, "flow_mol"):
        row["enthalpy_flow"] = number(value(stream.enth_mol)) * number(value(stream.flow_mol))
    for field in ("mole_frac", "mass_frac"):
        obj = getattr(stream, field, None)
        if hasattr(obj, "items") and getattr(obj, "is_indexed", lambda: True)():
            row[field] = {str(k): number(value(v)) for k, v in obj.items()}
        elif obj is not None:
            row[field] = number(value(obj))
    total = "flow_mol" if "flow_mol_comp" in row else "flow_mass"
    for field, attr in (("T", "temperature"), ("P", "pressure"), ("total_flow", total)):
        obj = getattr(stream, field, None)
        if obj is None:
            obj = getattr(stream, attr, None)
        if obj is not None:
            row[field] = number(value(obj))
    return row


def snapshot(args):
    sys.path.insert(0, str(Path.cwd()))
    model = load_target(args.module, args.file, args.builder)

    def keys():
        return {key: number(value(resolve_block(model, key))) for key in args.key}

    solutions = {"base": keys()}
    data = dict(termination=str(getattr(model, "termination", "")), solutions=solutions)
    if args.snapshot == "base":
        data["streams"] = [live_stream(model, path, role)
                           for role in ROLES for path in getattr(args, role)]
        data["generation"] = {str(k): number(value(v))
                              for k, v in getattr(model, "generation", {}).items()}
        for field in ("heat_in", "work_in"):
            data[field] = number(value(getattr(model, field, 0)))
        if args.resolve:
            module, callback = args.resolve.split(":", 1)
            target = importlib.import_module(module)
            getattr(target, callback)(model)
            data["tight_exit"] = str(getattr(model, "termination", ""))
            solutions["tight_tol"] = keys()
    return envelope(TOOL, [], data)


def live(args, argv):
    def rebuild(mode):
        return run_fresh(Path(__file__).resolve(), [*argv, "--snapshot", mode, "--json"],
                         cwd=args.cwd, timeout=args.timeout)

    result = rebuild("base")
    if result["status"] != "ok":
        return result
    data = result["summary"]
    if args.key:
        cold = rebuild("cold")
        if cold["status"] != "ok":
            return cold
        trial = cold["summary"]
        data["cold_exit"] = trial["termination"]
        data["solutions"]["cold_start"] = trial["solutions"]["base"]
    return report(data, args)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_cli_args(parser)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--out-dir", type=Path)
    for flag in (*ROLES, "key"):
        parser.add_argument("--" + flag, action="append", default=[])
    parser.add_argument("--resolve", metavar="MOD:FUNC")
    parser.add_argument("--balance-rtol", type=float, default=1e-6)
    parser.add_argument("--compare-rtol", type=float, default=1e-4)
    parser.add_argument("--snapshot", choices=("base", "cold"), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if bool(args.input) == bool(args.module or args.file):
            raise ValueError("Specify exactly one of --input, --module or --file")
        if min(number(args.balance_rtol), number(args.compare_rtol)) < 0:
            raise ValueError("Tolerances must be nonnegative")
        if args.input:
            result = report(json.loads(args.input.read_text(encoding="utf-8")), args)
        elif args.snapshot:
            result = snapshot(args)
        else:
            result = live(args, argv)
    except ImportError as exc:
        ecosystem = {"pyomo", "idaes", "watertap", "prommis", "pareto", "reaktoro_pse"}
        unavailable = (exc.name or "").split(".")[0] in ecosystem or optional_import("pyomo") is None
        result = envelope(TOOL, [finding("IMPORT_FAILED", "error", str(exc))], {},
                          status="unavailable" if unavailable else "error")
    except (ValueError, KeyError, AttributeError, TypeError, OSError, OverflowError) as exc:
        result = envelope(TOOL, [finding("INVALID_REPORT", "error", str(exc))], {}, status="error")
    return emit(result, args.json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
