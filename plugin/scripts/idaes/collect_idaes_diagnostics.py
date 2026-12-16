"""Inspect active equations and variables in a trusted model or sub-block."""

import argparse
import io
import os
import sys
import traceback
from contextlib import redirect_stdout
from math import isfinite
from pathlib import Path

if __package__:
    from . import idaes_common as common
else:
    import idaes_common as common

TOOL = "collect_idaes_diagnostics"


def _toolbox(block, findings, summary):
    tools = common.optional_import("idaes.core.util.diagnostics_tools") if block is not None else None
    if not getattr(tools, "DiagnosticsToolbox", None):
        findings.append(common.finding("TOOLBOX_UNAVAILABLE", "info",
                                       "DiagnosticsToolbox requires IDAES and a Pyomo block"))
        return

    # A missing numerical backend must not erase structural results.
    def unavailable(operation, exc):
        findings.append(common.finding("TOOLBOX_UNAVAILABLE", "info", str(exc),
                                       operation=operation))

    try:
        diagnostics = tools.DiagnosticsToolbox(block)
    except Exception as exc:
        unavailable("DiagnosticsToolbox", exc)
        return

    report = io.StringIO()
    for method in ("report_structural_issues", "report_numerical_issues"):
        try:
            getattr(diagnostics, method)(stream=report)
        except Exception as exc:
            unavailable(method, exc)
    summary["toolbox_report"] = report.getvalue()

    for category, severity in (("structural_warnings", "warning"),
                               ("numerical_warnings", "warning"),
                               ("numerical_cautions", "info")):
        method = "_collect_" + category
        collector = getattr(diagnostics, method, None)
        if not callable(collector):
            continue
        summary["private_api_used"] = True
        try:
            messages = collector()
            if isinstance(messages, tuple):  # Warnings also return suggested next steps.
                messages = messages[0]
            for message in messages:
                findings.append(common.finding(category[:-1].upper(), severity, str(message)))
        except Exception as exc:
            unavailable(method, exc)

    if getattr(tools, "SVDToolbox", None) and common.optional_import("scipy") is not None:
        try:
            svd = tools.SVDToolbox(block)
            svd.run_svd_analysis()
            summary["smallest_singular_values"] = sorted(map(float, svd.s))
        except Exception as exc:
            unavailable("SVDToolbox", exc)


def _number(expr):
    number = common.value(expr)
    if expr is not None and (number is None or not isfinite(number)):
        raise ValueError("Expression has no finite numeric value")
    return number


def collect(model_or_block, *, block_path=None, toolbox=True, residual_tol=1e-6, bound_tol=1e-8):
    try:
        block = common.resolve_block(model_or_block, block_path)
    except (AttributeError, LookupError, TypeError, ValueError):
        block = None
    if block is None:
        issue = common.finding("BLOCK_NOT_FOUND", "error", "Cannot resolve block", block_path)
        return common.envelope(TOOL, [issue], {}, status="error")

    blocks = common.optional_import("pyomo.core.base.block")
    real = blocks is not None and isinstance(block, (blocks.Block, blocks.BlockData))
    variables = list(common.iter_components(block, "Var"))
    constraints = list(common.iter_components(block, "Constraint"))
    findings = []
    summary = {"scaling": {
        "total_vars": len(variables),
        "unscaled_vars": sum(common.scaling_factor(v) is None for v in variables),
        "total_constraints": len(constraints),
        "unscaled_constraints": sum(common.scaling_factor(c) is None for c in constraints),
    }}
    for var in variables:
        name = getattr(var, "name", None)
        try:
            val = _number(var) if getattr(var, "value", None) is not None else None
            lb = _number(getattr(var, "lb", None))
            ub = _number(getattr(var, "ub", None))
            if val is not None and ((lb is not None and val < lb - bound_tol)
                                    or (ub is not None and val > ub + bound_tol)):
                findings.append(common.finding("BOUND_VIOLATION", "error", "Value outside bounds",
                                               name, value=val, lb=lb, ub=ub))
        except Exception as exc:
            findings.append(common.finding("EVAL_ERROR", "error", "Cannot evaluate variable",
                                           name, exception=repr(exc)))

    visitor = common.optional_import("pyomo.core.expr.visitor") if real else None
    free = set()
    n_equalities = 0
    for con in constraints:
        name = getattr(con, "name", None)
        try:
            lower = _number(getattr(con, "lower", None))
            upper = _number(getattr(con, "upper", None))
            equality = getattr(con, "equality", False) or (lower is not None and lower == upper)
            if equality:
                n_equalities += 1
                members = (visitor.identify_variables(con.body) if visitor
                           else getattr(con, "variables", variables))
                free.update(id(v) for v in members if not getattr(v, "fixed", False))
            body = _number(con.body)
            if body is None:
                raise ValueError("Constraint body is missing")
            if equality:
                target = lower if lower is not None else upper
                if target is None:
                    raise ValueError("Equality target is missing")
                residual = abs(body - target)
            else:
                residual = max(0, lower - body if lower is not None else 0,
                               body - upper if upper is not None else 0)
            if residual > residual_tol:
                findings.append(common.finding("LARGE_RESIDUAL", "error",
                                               "Constraint residual exceeds tolerance", name,
                                               residual=residual, tolerance=residual_tol))
        except Exception as exc:
            findings.append(common.finding("EVAL_ERROR", "error", "Cannot evaluate constraint",
                                           name, exception=repr(exc)))

    stats = common.optional_import("idaes.core.util.model_statistics") if real else None
    dof = stats.degrees_of_freedom(block) if stats else len(free) - n_equalities
    summary.update(dof=dof, n_free_vars=len(free), n_equalities=n_equalities)
    if dof:
        findings.append(common.finding("DOF_NONZERO", "error", "Nonzero degrees of freedom",
                                       dof=dof, n_free_vars=len(free), n_equalities=n_equalities))
    if toolbox:
        _toolbox(block if real else None, findings, summary)
    return common.envelope(TOOL, findings, summary)


def _live(args):
    try:
        if args.cwd:
            os.chdir(args.cwd)
        sys.path.insert(0, os.getcwd())
        model = common.load_target(args.module, args.file, args.builder)
    except Exception as exc:
        if isinstance(exc, ModuleNotFoundError) and (
            (exc.name or "").split(".")[0] in {"pyomo", "idaes", "watertap", "prommis", "pareto"}
            or (args.module and common.optional_import("pyomo") is None)
        ):
            issue = common.finding("TOOLBOX_UNAVAILABLE", "info", str(exc))
            return common.envelope(TOOL, [issue], {}, status="unavailable")
        issue = common.finding("BUILD_FAILED", "error", str(exc),
                               traceback_tail=traceback.format_exc()[-2000:])
        return common.envelope(TOOL, [issue], {}, status="error")
    return collect(model, block_path=args.block, toolbox=not args.no_toolbox,
                   residual_tol=args.residual_tol, bound_tol=args.bound_tol)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    common.add_common_cli_args(parser)
    parser.add_argument("--in-process", action="store_true")
    parser.add_argument("--block")
    parser.add_argument("--residual-tol", type=float, default=1e-6)
    parser.add_argument("--bound-tol", type=float, default=1e-8)
    parser.add_argument("--no-toolbox", action="store_true")
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    if not (args.module or args.file):
        issue = common.finding("BUILD_FAILED", "error", "Specify --module or --file")
        result = common.envelope(TOOL, [issue], {}, status="error")
    elif args.in_process:
        with redirect_stdout(sys.stderr):
            result = _live(args)
    else:
        result = common.run_fresh(Path(__file__).resolve(), [*argv, "--in-process", "--json"],
                                  timeout=args.timeout)
    return common.emit(result, args.json)


if __name__ == "__main__":
    sys.exit(main())
