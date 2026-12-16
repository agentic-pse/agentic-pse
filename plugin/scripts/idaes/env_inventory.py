"""Inventory packages and solvers and check trusted Python imports in a fresh process."""

import argparse
import ast
import importlib.metadata
import importlib.util
import os
import re
import shutil
import sys
import tokenize
from contextlib import redirect_stdout
from pathlib import Path

if __package__:
    from . import idaes_common as common
else:
    import idaes_common as common

TOOL = "env_inventory"
PACKAGES = ("pyomo", "idaes-pse", "watertap", "prommis", "project-pareto",
            "reaktoro-pse", "numpy", "scipy")
SOLVERS = ("ipopt", "cbc", "glpsol", "highs", "couenne")


def _names(groups):
    return [name.strip() for group in groups for name in group.split(",") if name.strip()]


def collect_inventory(require=(), require_solver=()):
    required = {re.sub(r"[-_.]+", "-", name.lower()) for name in _names(require)}
    if "idaes" in required:
        required.remove("idaes")
        required.add("idaes-pse")
    required_solvers = set(_names(require_solver))
    findings = []
    packages = {}
    for name in sorted(required.union(PACKAGES)):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
            if name in required:
                findings.append(common.finding("ENV_PACKAGE_MISSING", "error",
                                               f"Package {name} is missing", package=name))

    try:
        bin_dir = getattr(common.optional_import("idaes"), "bin_directory", None)
    except Exception as exc:
        bin_dir = None
        findings.append(common.finding("ENV_IDAES_IMPORT_FAILED", "info", str(exc)))
    solvers = {}
    for name in sorted(required_solvers.union(SOLVERS)):
        path = shutil.which(name)
        if not path and bin_dir:
            path = shutil.which(name, path=str(bin_dir))
        solvers[name] = str(Path(path).resolve()) if path else None
        if not path and name in required_solvers:
            findings.append(common.finding("ENV_SOLVER_MISSING", "error",
                                           f"Solver {name} is missing", solver=name))
    return {"packages": packages, "solvers": solvers,
            "idaes_bin": str(bin_dir) if bin_dir else None}, findings


def _candidates(module, name):
    """Look for definitions and re-exports without executing unrelated modules."""
    root = module.split(".")[0]
    package = sys.modules.get(root)
    matches = set()
    for directory in getattr(package, "__path__", ()):
        for file in Path(directory).rglob("*.py"):
            parts = file.relative_to(directory).with_suffix("").parts
            if parts[-1] == "__init__":
                parts = parts[:-1]
            dotted = ".".join((root, *parts))
            if dotted == module or not all(part.isidentifier() for part in parts):
                continue
            try:
                with tokenize.open(file) as stream:
                    source = stream.read()
                if name not in source:
                    continue
                nodes = ast.parse(source).body
            except (OSError, SyntaxError, UnicodeError):
                continue
            for node in nodes:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names = [node.name]
                elif isinstance(node, ast.ImportFrom):
                    names = [alias.asname or alias.name for alias in node.names]
                elif isinstance(node, ast.Assign):
                    names = [target.id for target in node.targets if isinstance(target, ast.Name)]
                else:
                    continue
                if name in names:
                    matches.add(f"{dotted}.{name}")
                    break
    return sorted(matches)


def resolve_symbol(symbol):
    """Resolve module prefixes, then walk attributes including class members."""
    root, *parts = symbol.split(".")
    obj = importlib.import_module(root)
    prefix = root
    for part in parts:
        prefix += "." + part
        try:
            obj = getattr(obj, part)
        except AttributeError:
            if not hasattr(obj, "__path__"):
                raise
            obj = importlib.import_module(prefix)
    return obj


def check_imports_file(file):
    """Inspect imports without executing the supplied script body."""
    path = Path(file)
    with tokenize.open(path) as stream:
        tree = ast.parse(stream.read(), filename=file)
    findings = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        for alias in node.names:
            module, name = alias.name, None
            try:
                if isinstance(node, ast.ImportFrom):
                    module, name = "." * node.level + (node.module or ""), alias.name
                    if node.level:
                        package = path.resolve().parent
                        parts = []
                        while (package / "__init__.py").is_file():
                            parts.insert(0, package.name)
                            package = package.parent
                        module = importlib.util.resolve_name(module, ".".join(parts))
                if importlib.util.find_spec(module) is None:
                    raise ModuleNotFoundError(module)
                obj = importlib.import_module(module)
                if name and name != "*" and not hasattr(obj, name):
                    # "from pkg import submodule" may load a previously unbound child.
                    importlib.import_module(f"{module}.{name}")
            except (Exception, SystemExit) as exc:
                candidates = _candidates(module, name) if name else []
                findings.append(common.finding(
                    "IMPORT_UNRESOLVED", "error", str(exc), f"{file}:{node.lineno}",
                    module=module, name=name, candidates=candidates))
    return findings


def _library_found(bin_dir):
    paths = ["/lib", "/usr/lib", "/usr/local/lib", str(Path(sys.prefix) / "lib")]
    if bin_dir:
        paths.append(bin_dir)
    for variable in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "PATH"):
        paths.extend(os.environ.get(variable, "").split(os.pathsep))
    return any(file.is_file() for directory in paths if directory
               for pattern in ("libhsl*", "libcoinhsl*", "*-linux-gnu/libhsl*",
                               "*-linux-gnu/libcoinhsl*")
               for file in Path(directory).glob(pattern))


def probe_hsl(ipopt, bin_dir=None):
    """Only a successful IPOPT solve verifies a linear solver."""
    results, findings = {}, []
    try:
        pyo = common.optional_import("pyomo.environ") if ipopt else None
        reason = "Pyomo unavailable" if ipopt else "IPOPT unavailable"
    except Exception as exc:
        pyo, reason = None, str(exc)
    if pyo is None:
        found = _library_found(bin_dir)
    for name in ("ma27", "ma57"):
        if pyo is None:
            result = {"verified": False, "library_found": found, "reason": reason}
        else:
            try:
                model = pyo.ConcreteModel()
                model.x = pyo.Var(initialize=0.0)
                model.objective = pyo.Objective(expr=(model.x - 1)**2)
                solver = pyo.SolverFactory("ipopt", executable=ipopt)
                solution = solver.solve(model, options={"linear_solver": name})
                result = {"verified": bool(pyo.check_optimal_termination(solution)),
                          "termination": str(solution.solver.termination_condition)}
            except Exception as exc:
                result = {"verified": False, "reason": str(exc)}
        results[name] = result
        if not result["verified"]:
            findings.append(common.finding("ENV_HSL_UNVERIFIED", "info",
                                           f"Could not verify {name}", solver=name, **result))
    return results, findings


def _inspect(args):
    summary, findings = collect_inventory(args.require, args.require_solver)
    status = None
    for symbol in args.symbol:
        try:
            resolve_symbol(symbol)
        except (Exception, SystemExit) as exc:
            module, _, name = symbol.rpartition(".")
            findings.append(common.finding("SYMBOL_NOT_FOUND", "error", str(exc),
                                           symbol=symbol, candidates=_candidates(module, name)))
        else:
            summary.setdefault("symbols", []).append(symbol)
    for file in args.check_imports:
        try:
            findings.extend(check_imports_file(file))
        except (OSError, SyntaxError, UnicodeError) as exc:
            status = "error"
            findings.append(common.finding("IMPORT_FILE_ERROR", "error", str(exc), file))
    if args.probe_hsl:
        summary["hsl"], issues = probe_hsl(summary["solvers"]["ipopt"], summary["idaes_bin"])
        findings.extend(issues)
    return common.envelope(TOOL, findings, summary, status=status)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("require", "require-solver", "symbol", "check-imports"):
        parser.add_argument("--" + flag, action="append", default=[])
    parser.add_argument("--probe-hsl", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--cwd")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    argv = sys.argv[1:] if argv is None else list(argv)
    args = parser.parse_args(argv)
    if args.worker:
        sys.path.insert(0, os.getcwd())
        with redirect_stdout(sys.stderr):
            result = _inspect(args)
        return common.emit(result, True)
    try:
        result = common.run_fresh(Path(__file__).resolve(), ["--worker", *argv],
                                  cwd=args.cwd, timeout=args.timeout)
    except OSError as exc:
        issue = common.finding("SUBPROCESS_ERROR", "error", str(exc))
        result = common.envelope(TOOL, [issue], {}, status="error")
    return common.emit(result, args.json)


if __name__ == "__main__":
    sys.exit(main())
