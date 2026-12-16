"""Check trusted property callbacks, state blocks, or Python source files."""

import argparse
import ast
import importlib
import importlib.util
import inspect
import json
import math
import sys
from functools import cache
from pathlib import Path

if __package__:
    from . import idaes_common as common
else:
    import idaes_common as common

TOOL = "verify_property_block"
STEP = 1e-6
PHASE_TOL = 1e-6


@cache
def callback_module(source):
    if source.endswith(".py"):
        loader = importlib.util.spec_from_file_location("_properties_" + Path(source).stem, source)
        module = importlib.util.module_from_spec(loader)
        sys.modules[loader.name] = module
        loader.loader.exec_module(module)
        return module
    return importlib.import_module(source)


def callback(spec):
    source, name = spec.rsplit(":", 1)
    return getattr(callback_module(source), name)


def number(x):
    result = float(x)
    if not math.isfinite(result):
        raise ValueError("Expected finite property data")
    return result


def vector(data):
    if isinstance(data, dict):
        data = data.values()
    elif isinstance(data, (int, float)):
        data = [data]
    return [number(v) for v in data]


def jacobian(func, derivative, state, rtol):
    keys = list(state) if isinstance(state, dict) else list(range(len(state)))
    if not keys:
        raise ValueError("Empty state vector")
    for key in keys:
        state[key] = number(state[key])
    rows = derivative(state)
    if isinstance(rows, dict):
        rows = list(rows.values())
    if isinstance(rows, (int, float)) or (len(rows) and isinstance(rows[0], (int, float))):
        rows = [rows]
    analytic = [vector([row[k] for k in keys] if isinstance(row, dict) else row) for row in rows]
    if not analytic or any(len(row) != len(keys) for row in analytic):
        raise ValueError("Expected one Jacobian column per state variable")
    for col, key in enumerate(keys):
        h = STEP * max(1.0, abs(state[key]))
        plus, minus = state.copy(), state.copy()
        plus[key] += h
        minus[key] -= h
        for i, (row, hi, lo) in enumerate(
            zip(analytic, vector(func(plus)), vector(func(minus)), strict=True)
        ):
            a, n = row[col], number((hi - lo) / (2 * h))
            scale = max(abs(a), abs(n))
            floor = max(1e-12, 100 * sys.float_info.epsilon * max(1.0, abs(hi), abs(lo)) / h)
            if abs(a - n) > rtol * scale + floor:
                yield common.finding(
                    "PROPERTY_JACOBIAN_MISMATCH",
                    "error",
                    f"Derivative differs at [{i}, {col}]",
                    row=i,
                    col=col,
                    variable=key,
                    analytic=a,
                    numeric=n,
                    rel_error=abs(a - n) / scale,
                )


def gibbs_duhem(func, compositions, tolerance):
    h = 1e-5
    noise_floor = 100 * sys.float_info.epsilon / h
    tested = False
    if not compositions:
        raise ValueError("Expected a nonempty composition grid")
    for composition in compositions:
        x = vector(composition)
        if len(x) < 2 or min(x) < 0 or abs(sum(x) - 1) > PHASE_TOL:
            raise ValueError("Expected normalized nonnegative mole fractions")
        interior = [i for i, xi in enumerate(x) if xi >= h]
        for k in interior[:-1]:
            tested = True
            direction = [0] * len(x)
            direction[k], direction[interior[-1]] = 1, -1
            hi = vector(func([v + h * d for v, d in zip(x, direction)]))
            lo = vector(func([v - h * d for v, d in zip(x, direction)]))
            terms = [v * (p - m) / (2 * h) for v, p, m in zip(x, hi, lo, strict=True)]
            scale = max(sum(map(abs, terms)), 1e-12)
            absolute = number(abs(sum(terms)))
            if absolute > tolerance * scale + noise_floor:
                yield common.finding(
                    "GIBBS_DUHEM_VIOLATION",
                    "error",
                    "Activity coefficient derivatives violate Gibbs–Duhem",
                    composition=x,
                    direction=direction,
                    residual=absolute / scale,
                    tolerance=tolerance,
                )
    if not tested:
        raise ValueError("No feasible central difference on this grid")


def check_sum(x, phase):
    total = sum(x)
    if abs(total - 1) > PHASE_TOL:
        yield common.finding(
            "MOLE_FRACTION_SUM", "error", "Mole fractions do not sum to one", phase=phase, total=total
        )


def phase_checks(phases, x, density):
    fractions = {p: vector(x[p]) for p in phases}
    if not fractions:
        raise ValueError("Expected phase compositions")
    for p, values in fractions.items():
        yield from check_sum(values, p)
    if len(phases) == 2 and density is not None:
        p, q = phases
        dx = max(abs(a - b) for a, b in zip(fractions[p], fractions[q], strict=True))
        a, b = number(density[p]), number(density[q])
        drho = abs(a - b) / max(abs(a), abs(b), 1e-12)
        if dx < PHASE_TOL and drho < PHASE_TOL:
            yield common.finding(
                "TRIVIAL_ROOT",
                "error",
                "Two phases have indistinguishable compositions and densities",
                phases=list(phases),
                max_composition_difference=dx,
                relative_density_difference=drho,
            )


def static_checks(paths):
    requirements = {
        "StateBlockData": {"define_state_vars", "get_material_flow_terms", "get_enthalpy_flow_terms"},
        "PhysicalParameterBlock": {"define_metadata"},
    }
    for path in paths:
        tree = ast.parse(Path(path).read_bytes(), filename=path)
        aliases = {
            item.asname: item.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for item in node.names
            if item.asname
        }
        for cls in ast.walk(tree):
            if not isinstance(cls, ast.ClassDef):
                continue
            methods = {m.name for m in cls.body if isinstance(m, ast.FunctionDef)}
            for base in cls.bases:
                name = ast.unparse(base).split(".")[-1]
                missing = requirements.get(aliases.get(name, name), set()) - methods
                optional = missing & {"get_enthalpy_flow_terms"}
                for severity, absent in (("error", missing - optional), ("warning", optional)):
                    if not absent:
                        continue
                    yield common.finding(
                        "STATE_BLOCK_METHOD_MISSING",
                        severity,
                        f"{cls.name} lacks {', '.join(sorted(absent))}",
                        f"{path}:{cls.lineno}",
                        class_name=cls.name,
                        missing_methods=sorted(absent),
                    )


def live_checks(block):
    states = block.define_state_vars()
    if not states:
        yield common.finding("STATE_VARS_EMPTY", "error", "No state variables defined")
    pyo = common.optional_import("pyomo.environ")
    try:
        if pyo and getattr(block, "ctype", None) is pyo.Block:
            from pyomo.util.check_units import assert_units_consistent

            assert_units_consistent(block)
        elif hasattr(block, "assert_units_consistent"):
            block.assert_units_consistent()
        elif getattr(block, "units_consistent", True) is False:
            raise ValueError("State block reports inconsistent units")
    except Exception as exc:
        yield common.finding("UNITS_INCONSISTENT", "error", "Inconsistent state block units",
                             error=str(exc))
    for name, var in states.items():
        for item in var.values() if hasattr(var, "values") else [var]:
            if pyo and hasattr(item, "is_numeric_type"):
                units = pyo.units.get_units(item)
                # Pyomo treats undeclared units as dimensionless in expressions.
                if hasattr(item, "get_units") and item.get_units() is None:
                    units = None
            else:
                units = getattr(item, "units", None)
            if units is None:
                yield common.finding(
                    "STATE_VAR_UNITS_MISSING",
                    "error",
                    "State variable has no declared units",
                    getattr(item, "name", name),
                )
    overall = getattr(block, "mole_frac_comp", None)
    if overall is not None:
        yield from check_sum([number(common.value(overall[c])) for c in overall], None)
    by_phase = getattr(block, "mole_frac_phase_comp", None)
    if by_phase is not None:
        groups = {}
        for p, c in by_phase:
            groups.setdefault(p, {})[c] = number(common.value(by_phase[p, c]))
        components = sorted({c for group in groups.values() for c in group})
        x = {p: [group.get(c, 0.0) for c in components] for p, group in groups.items()}
        for attr in ("dens_mol_phase", "dens_mass_phase", "density"):
            densities = getattr(block, attr, None)
            if densities is not None:
                densities = {p: common.value(densities[p]) for p in groups}
                break
        yield from phase_checks(list(groups), x, densities)


def checks(args):
    if args.static:
        yield from static_checks(args.static)
    elif args.module or args.file:
        model = common.load_target(args.module, args.file, args.builder)
        yield from live_checks(common.resolve_block(model, args.state_block))
    elif args.ln_gamma:
        grid = (
            json.loads(Path(args.compositions).read_text())
            if args.compositions
            else [[i / 10, 1 - i / 10] for i in range(1, 10)]
        )
        yield from gibbs_duhem(callback(args.ln_gamma), grid, number(args.gd_tol))
    else:
        state = json.loads(Path(args.state).read_text()) if args.state else None
        if args.callback:
            if not args.derivative or state is None:
                raise ValueError("--callback requires --derivative and --state")
            yield from jacobian(
                callback(args.callback), callback(args.derivative), state, number(args.rtol)
            )
        else:
            func = callback(args.phase_split)
            if args.state:
                result = func(state)
            else:
                try:
                    inspect.signature(func).bind()
                except TypeError:
                    result = func(None)
                else:
                    result = func()
            yield from phase_checks(result["phases"], result["x"], result["density"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    common.add_common_cli_args(parser)
    parser.add_argument("--static", nargs="+")
    for flag in (
        "callback",
        "derivative",
        "state",
        "ln-gamma",
        "compositions",
        "phase-split",
        "state-block",
    ):
        parser.add_argument("--" + flag)
    parser.add_argument("--rtol", type=float, default=1e-5)
    parser.add_argument("--gd-tol", type=float, default=1e-6)
    parser.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args._worker:
        result = common.run_fresh(
            Path(__file__).resolve(), [*sys.argv[1:], "--_worker", "--json"], args.cwd, args.timeout
        )
        return common.emit(result, args.json)

    sys.path.insert(0, str(Path.cwd()))
    findings = []
    status = None
    try:
        if (
            sum(
                map(
                    bool,
                    (
                        args.module,
                        args.file,
                        args.static,
                        args.callback,
                        args.ln_gamma,
                        args.phase_split,
                    ),
                )
            )
            != 1
        ):
            raise ValueError("Select one property verification mode")
        if args.rtol < 0 or args.gd_tol < 0:
            raise ValueError("Tolerances must be nonnegative")
        findings.extend(checks(args))
    except Exception as exc:
        status = "error"
        if isinstance(exc, ImportError) and (
            (exc.name or "").split(".")[0] in {"idaes", "pyomo", "watertap", "prommis", "pareto", "reaktoro_pse"}
            or (args.module and common.optional_import("pyomo") is None)
        ):
            status = "unavailable"
        findings.append(common.finding("PROPERTY_CHECK_FAILED", "error", str(exc)))
    return common.emit(common.envelope(TOOL, findings, {"count": len(findings)}, status=status), True)


if __name__ == "__main__":
    sys.exit(main())
