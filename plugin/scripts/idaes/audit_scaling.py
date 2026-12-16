"""Audit IDAES scaling conventions in source or a trusted model builder."""

import argparse
import ast
import math
import sys
import tokenize
from pathlib import Path

if __package__:
    from . import idaes_common as common
else:
    import idaes_common as common

TOOL = "audit_scaling"
BAND = (1e-4, 1e4)
LEGACY = "idaes.core.util.scaling"
MODERN = "idaes.core.scaling"
LEGACY_CALLS = {"set_scaling_factor", "calculate_scaling_factors",
                "constraint_scaling_transform", "set_scaling_factors_from_dict"}


class _Mechanisms(ast.NodeVisitor):
    def __init__(self):
        self.aliases = {}
        self.scopes = []
        self.uses = {}
        self.scalers = set()

    def name(self, node):
        if isinstance(node, ast.Name):
            return self.aliases.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            return self.name(node.value) + "." + node.attr
        return ""

    def mark(self, node, kind):
        self.uses.setdefault(None, {}).setdefault(kind, node.lineno)
        for scope in self.scopes:
            self.uses.setdefault(scope, {}).setdefault(kind, node.lineno)

    def visit_Import(self, node):
        for alias in node.names:
            root = alias.name.split(".")[0]
            self.aliases[alias.asname or root] = alias.name if alias.asname else root
            if alias.name == MODERN or alias.name.startswith(MODERN + "."):
                self.mark(node, "modern")

    def visit_ImportFrom(self, node):
        for alias in node.names:
            name = f"{node.module}.{alias.name}"
            self.aliases[alias.asname or alias.name] = name
            if name == MODERN or name.startswith(MODERN + "."):
                self.mark(node, "modern")

    def visit_FunctionDef(self, node):
        outer = self.aliases
        self.aliases = outer.copy()
        self.aliases.update((arg.arg, arg.arg) for arg in
                            (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs))
        self.scopes.append(node)
        self.generic_visit(node)
        self.scopes.pop()
        self.aliases = outer

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        if any(self.name(base).split(".")[-1] == "CustomScalerBase"
               or self.name(base) in self.scalers for base in node.bases):
            self.scalers.add(node.name)
            self.mark(node, "modern")
            self.uses[node] = {"modern": node.lineno}
        outer = self.aliases
        self.aliases = outer.copy()
        self.scopes.append(node)
        self.generic_visit(node)
        self.scopes.pop()
        self.aliases = outer

    def visit_Call(self, node):
        name = self.name(node.func)
        prefix, _, method = name.rpartition(".")
        if method in LEGACY_CALLS and (prefix == LEGACY or not prefix
                                       or method == "calculate_scaling_factors"):
            self.mark(node, "legacy")
        if method == "scale_model" or name in self.scalers or name.startswith(MODERN + "."):
            self.mark(node, "modern")
        self.generic_visit(node)


def audit_source(text: str, path: str = "<string>") -> list[dict]:
    visitor = _Mechanisms()
    visitor.visit(ast.parse(text, filename=str(path)))
    uses = visitor.uses.get(None, {})
    if "legacy" not in uses:
        return []
    if "modern" not in uses:
        return [common.finding("SCALING_LEGACY_ONLY", "info", "Only legacy scaling detected",
                               f"{path}:{uses['legacy']}")]
    # Prefer the innermost scope so a method and its class do not report twice.
    mixed = [(scope, lines) for scope, lines in visitor.uses.items()
             if scope is not None and len(lines) == 2]
    return [common.finding("SCALING_MIXED_MECHANISM", "error" if scope else "warning",
                           "Legacy and modern scaling in " + (scope.name if scope else "one file"),
                           f"{path}:{lines['legacy']}", legacy_line=lines["legacy"],
                           modern_line=lines["modern"])
            for scope, lines in mixed or [(None, uses)]
            if not scope or not any(scope.lineno < child.lineno <= scope.end_lineno
                                    for child, _ in mixed)]


def _matrix(block):
    blocks = common.optional_import("pyomo.core.base.block")
    reason = "No Jacobian supplied"
    if blocks and isinstance(block, (blocks.Block, blocks.BlockData)):
        scaling = common.optional_import(LEGACY)
        if scaling and hasattr(scaling, "get_jacobian"):
            try:
                matrix, nlp = scaling.get_jacobian(block)
                return matrix, nlp.get_pyomo_constraints(), None
            except Exception as exc:  # Optional PyNumero backends may fail at runtime.
                reason = str(exc)
    matrix = getattr(block, "jacobian", None)
    return matrix() if callable(matrix) else matrix, None, reason


def _check_matrix(block, matrix, band, findings, summary):
    np = common.optional_import("numpy")
    rows = None
    reason = "NumPy is unavailable"
    if np is not None and matrix is None:
        matrix, rows, reason = _matrix(block)
    if np is None or matrix is None:
        findings.append(common.finding("JACOBIAN_UNAVAILABLE", "info", reason))
        return
    if hasattr(matrix, "toarray"):
        matrix = matrix.toarray()
    matrix = np.asarray(matrix, dtype=float)
    if matrix.ndim != 2 or not matrix.size or not np.isfinite(matrix).all():
        raise ValueError("Expected a nonempty finite Jacobian matrix")
    cond = float(np.linalg.cond(matrix))
    summary["condition_number"] = cond if math.isfinite(cond) else "Infinity"
    if cond > 1e8:
        severe = cond > 1e12
        findings.append(common.finding(
            "JACOBIAN_ILL_CONDITIONED" if severe else "JACOBIAN_MARGINAL",
            "error" if severe else "warning", "Large Jacobian condition number",
            condition_number=summary["condition_number"]))
    if rows is None:
        rows = list(common.iter_components(block, "Constraint"))
    for index, norm in enumerate(np.linalg.norm(matrix, axis=1)):
        if norm and not band[0] <= norm <= band[1]:
            label = f"row[{index}]"
            if len(rows) == len(matrix):
                label = getattr(rows[index], "name", label)
            findings.append(common.finding("CONSTRAINT_BADLY_SCALED", "error",
                                           "Jacobian row norm outside band", label,
                                           row_norm=float(norm), band=list(band)))


def audit_model(model, *, jacobian=None, var_band=BAND, block_path=None) -> dict:
    low, high = var_band
    if not 0 < low <= high < math.inf:
        raise ValueError("Expected a positive finite scaling band LOW,HIGH")
    block = common.resolve_block(model, block_path)
    if block is None:
        raise ValueError(f"Unknown block {block_path}")
    findings = []
    summary = {"variables": 0}
    for var in common.iter_components(block, "Var"):
        summary["variables"] += 1
        name = getattr(var, "name", None)
        sf = common.scaling_factor(var)
        if sf is None:
            findings.append(common.finding("VAR_UNSCALED", "warning", "No scaling factor", name))
            continue
        val = common.value(var)
        if val and not low <= abs(sf * val) <= high:
            findings.append(common.finding("VAR_BADLY_SCALED", "error",
                                           "Scaled magnitude outside band", name, value=val,
                                           scaling_factor=sf, scaled_value=sf * val,
                                           band=list(var_band)))
    _check_matrix(block, jacobian, var_band, findings, summary)
    return common.envelope(TOOL, findings, summary)


def _run(args):
    if args.static:
        files = set()
        for item in map(Path, args.static):
            if item.is_dir():
                files.update(item.rglob("*.py"))
            elif item.is_file() and item.suffix == ".py":
                files.add(item)
            else:
                raise ValueError(f"Expected a Python file or directory: {item}")
        findings = []
        for path in sorted(files):
            with tokenize.open(path) as source:
                findings.extend(audit_source(source.read(), str(path)))
        return common.envelope(TOOL, findings, {"files": len(files)})

    sys.path.insert(0, str(Path.cwd()))
    try:
        model = common.load_target(args.module, args.file, args.builder)
    except ImportError as exc:
        if (exc.name or "").split(".")[0] in {"idaes", "pyomo"} or (
                args.module and common.optional_import("pyomo") is None):
            return common.envelope(TOOL, [common.finding("MODEL_UNAVAILABLE", "info", str(exc))],
                                   {}, status="unavailable")
        raise
    matrix = None
    if args.jacobian_npy:
        np = common.optional_import("numpy")
        if np is not None:
            matrix = np.load(args.jacobian_npy, allow_pickle=False)
    return audit_model(model, jacobian=matrix, block_path=args.block,
                       var_band=tuple(map(float, args.var_band.split(","))))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    common.add_common_cli_args(parser)
    parser.add_argument("--static", nargs="+")
    parser.add_argument("--block")
    parser.add_argument("--jacobian-npy")
    parser.add_argument("--var-band", default="1e-4,1e4")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    try:
        if bool(args.static) == bool(args.module or args.file):
            message = "Specify exactly one of --static, --module or --file"
            if not args.json:
                parser.error(message)
            raise ValueError(message)
        if args.child:
            result = _run(args)
        else:
            result = common.run_fresh(Path(__file__).resolve(), [*argv, "--child", "--json"],
                                      args.cwd, args.timeout)
    except Exception as exc:
        result = common.envelope(TOOL, [common.finding("AUDIT_ERROR", "error", str(exc))],
                                 {}, status="error")
    return common.emit(result, args.json)


if __name__ == "__main__":
    sys.exit(main())
