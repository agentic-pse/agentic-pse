"""Trace costing setup in Python source or inspect a trusted model builder."""

import argparse
import ast
import sys
import tokenize
from pathlib import Path

from idaes_common import (
    add_common_cli_args, emit, envelope, finding, load_target, optional_import,
    resolve_block, run_fresh,
)

TOOL = "verify_costing_order"
BASE = {"base_currency", "base_period"}
AGGREGATES = {"add_LCOW", "add_annual_water_production", "add_specific_energy_consumption"}
RANGES = {
    "cepci": (50, 1500, "CEPCI_OUT_OF_RANGE"),
    "exponent": (0.2, 1.0, "SCALING_EXPONENT_OUT_OF_RANGE"),
}


def name(node):
    return getattr(node, "attr", getattr(node, "id", ""))


def number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = number(node.operand)
        if value is not None:
            return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    return None


def unit_receiver(node, fallback):
    key = "flowsheet_costing_block"
    for kw in node.keywords:
        if kw.arg == key:
            return ast.unparse(kw.value)
    for config in [*node.args, *(kw.value for kw in node.keywords)]:
        if isinstance(config, ast.Dict):
            for field, value in zip(config.keys, config.values):
                if isinstance(field, ast.Constant) and field.value == key:
                    return ast.unparse(value)
        elif isinstance(config, ast.Call) and name(config.func) == "dict":
            for kw in config.keywords:
                if kw.arg == key:
                    return ast.unparse(kw.value)
    if node.args and not isinstance(node.args[0], ast.Dict):
        return ast.unparse(node.args[0])
    return fallback


class Trace(ast.NodeVisitor):
    """Approximate execution order, visiting each reachable helper body once."""

    def __init__(self, path, tree):
        self.path = path
        self.functions = {f.name: f for f in tree.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
        self.visited = set()
        self.events = []
        self.last_package = None
        self.findings = []
        self.targets = {}

    def record(self, receiver, event, loc):
        self.events.append((receiver, event, loc))

    def location(self, node):
        return f"{self.path}:{node.lineno}"

    def visit_FunctionDef(self, node):
        pass  # Bodies run only at entry points or calls.

    visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = visit_FunctionDef

    def inline(self, func):
        if func in self.functions and func not in self.visited:
            self.visited.add(func)
            for statement in self.functions[func].body:
                self.visit(statement)

    def check_range(self, key, node):
        for token, (low, high, code) in RANGES.items():
            if token in key.lower():
                value = number(node)
                if value is not None and not low <= value <= high:
                    self.findings.append(finding(code, "warning",
                        f"{key} = {value} is outside [{low}, {high}]", self.location(node)))

    def visit_Assign(self, node):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if node.value is None:
            return
        if isinstance(node.value, ast.Call):
            self.targets[node.value] = targets[0]
        self.visit(node.value)
        for target in targets:
            self.check_range(name(target), node.value)
            if isinstance(target, ast.Attribute) and target.attr in BASE:
                self.record(ast.unparse(target.value), "base_config", self.location(target))

    visit_AnnAssign = visit_Assign

    def visit_Call(self, node):
        self.generic_visit(node)
        func = name(node.func)
        loc = self.location(node)
        if isinstance(node.func, ast.Name) and func in self.functions:
            self.inline(func)
        elif func in {"FlowsheetCostingBlock", "WaterTAPCosting", "QGESSCosting"} or (
            name(self.targets.get(node)).endswith("costing") and func.endswith("Costing")
        ):
            self.last_package = ast.unparse(self.targets[node]) if node in self.targets else None
            self.record(self.last_package, "flowsheet_costing", loc)
            if any(k.arg in BASE for k in node.keywords):
                self.record(self.last_package, "base_config", loc)
        elif func == "UnitModelCostingBlock":
            self.record(unit_receiver(node, self.last_package), "unit_costing", loc)
        elif isinstance(node.func, ast.Attribute) and func == "cost_process":
            self.record(ast.unparse(node.func.value), "cost_process", loc)
        elif isinstance(node.func, ast.Attribute) and func in AGGREGATES:
            self.record(ast.unparse(node.func.value), "aggregate", loc)
            if func == "add_LCOW":
                flow = node.args[0] if node.args else next(
                    (k.value for k in node.keywords if k.arg == "flow"), None)
                if number(flow) is not None or (isinstance(flow, ast.Call) and name(flow.func) == "Param"):
                    self.findings.append(finding("LCOW_FLOW_UNLINKED", "warning",
                        "LCOW flow is a literal or parameter", loc))
        for kw in node.keywords:
            self.check_range(kw.arg or "", kw.value)

    def check_order(self):
        packages = {}
        for receiver, event, loc in self.events:
            first = packages.setdefault(receiver, {})
            first.setdefault(event, loc)
            if event == "unit_costing":
                if "flowsheet_costing" not in first:
                    self.findings.append(finding("COSTING_UNIT_BEFORE_FLOWSHEET", "error",
                        "Create flowsheet costing before unit costing", loc))
                if "cost_process" in first:
                    self.findings.append(finding("COSTING_UNIT_AFTER_PROCESS", "error",
                        "Register units before cost_process()", loc))
            elif event == "base_config" and "unit_costing" in first:
                self.findings.append(finding("COSTING_BASE_AFTER_UNITS", "error",
                    "Set base currency and period before unit costing", loc))
            elif event == "aggregate" and "cost_process" not in first:
                self.findings.append(finding("COSTING_AGGREGATE_BEFORE_PROCESS", "error",
                    "Call cost_process() before adding aggregate metrics", loc))
        for first in packages.values():
            loc = first.get("unit_costing") or first.get("aggregate")
            if loc and "cost_process" not in first:
                self.findings.append(finding("COSTING_PROCESS_MISSING", "error",
                    "No cost_process() call found in this trace", loc))


class DirectCalls(ast.NodeVisitor):
    """Collect calls in the same lexical scope that Trace visits."""

    def __init__(self):
        self.names = set()

    def visit_FunctionDef(self, node):
        pass

    visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = visit_FunctionDef

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name):
            self.names.add(node.func.id)
        self.generic_visit(node)


def in_cycle(func, calls):
    pending = list(calls[func])
    seen = set()
    while pending:
        target = pending.pop()
        if target == func:
            return True
        if target not in seen:
            seen.add(target)
            pending.extend(calls[target])
    return False


def discover(tree, module):
    calls = {}
    for func, definition in module.functions.items():
        collector = DirectCalls()
        for statement in definition.body:
            collector.visit(statement)
        calls[func] = collector.names & module.functions.keys()
    called_names = set().union(*calls.values())
    covered = module.visited.copy()
    # Visit roots first, then disconnected cycles. Each root owns its ordering
    # state and recursion guard, even when two builders share a helper.
    for cycles in (False, True):
        for func in calls:
            if func in covered or (func in called_names) != cycles:
                continue
            if cycles and not in_cycle(func, calls):
                continue
            trace = Trace(module.path, tree)
            trace.inline(func)
            covered.update(trace.visited)
            if trace.events:
                trace.check_order()
                yield from trace.findings


def static(paths, entry):
    files = set()
    for path in paths:
        files.update(path.rglob("*.py") if path.is_dir() else [path])
    findings = []
    matched = False
    for path in sorted(files):
        with tokenize.open(path) as source:
            tree = ast.parse(source.read(), filename=str(path))
        trace = Trace(path, tree)
        trace.visit(tree)
        if entry:
            if entry in trace.functions:
                matched = True
                trace.inline(entry)
                if not trace.events:
                    other = Trace(path, tree)
                    for func in trace.functions:
                        other.inline(func)
                        if other.events:
                            findings.append(finding("COSTING_UNTRACED_CALLS", "warning",
                                f"Entry {entry!r} misses costing calls in {func!r}",
                                trace.location(trace.functions[func])))
                            break
        trace.check_order()
        findings.extend(trace.findings)
        if not entry:
            findings.extend(discover(tree, trace))
    if entry and not matched:
        findings.append(finding("COSTING_ENTRY_NOT_FOUND", "error",
                                f"No top-level function named {entry!r} found"))
    elif not files:
        raise ValueError(f"No matching Python source for entry {entry!r}")
    return envelope(TOOL, findings, {"files": len(files)})


def blocks(root, pyo):
    if pyo and isinstance(root, pyo.Block):
        yield root
        yield from root.component_data_objects(pyo.Block, descend_into=True)
        return
    pending = [root]
    seen = set()
    while pending:
        obj = pending.pop()
        if id(obj) in seen:
            continue
        seen.add(id(obj))
        if isinstance(obj, dict):
            pending.extend(obj.values())
        elif isinstance(obj, (list, tuple, set)):
            pending.extend(obj)
        elif hasattr(obj, "__dict__") and not callable(obj):
            yield obj
            pending.extend(v for k, v in vars(obj).items() if not k.startswith("_"))


def mismatch(cost, currency, pyo):
    if cost is None or currency is None:
        return False
    if pyo and hasattr(cost, "is_numeric_type"):
        from pyomo.core.base.units_container import UnitsError
        try:
            pyo.units.convert(cost, to_units=currency)
        except UnitsError:
            return True
        return False
    units = getattr(cost, "units", getattr(cost, "currency", None))
    return units is not None and str(units) != str(currency)


def unlinked(flow):
    if isinstance(flow, (int, float)):
        return True
    if hasattr(flow, "is_numeric_type"):
        visitor = optional_import("pyomo.core.expr.visitor")
        if visitor:
            return not any(True for _ in visitor.identify_variables(flow, include_fixed=False))
    return getattr(flow, "fixed", False)


def live(root):
    pyo = optional_import("pyomo.environ")
    candidates = list(blocks(root, pyo))
    packages = [b for b in candidates if hasattr(b, "_registered_unit_costing")
                or callable(getattr(b, "cost_process", None))]
    if not packages:
        owner = getattr(root, "fs", root)
        package = getattr(owner, "costing", None)
        if package is not None and hasattr(package, "base_currency"):
            packages.append(package)
    if not packages:
        raise ValueError("No flowsheet costing block found")
    findings = []
    units = 0
    for unit in candidates:
        package = getattr(unit, "costing_package", None)
        if package is None:
            package = getattr(getattr(unit, "config", None), "flowsheet_costing_block", None)
        if package is None and not getattr(unit, "is_unit_costing", False) and not any(
            cls.__name__ in {"UnitModelCostingBlock", "UnitModelCostingBlockData"}
            for cls in type(unit).__mro__
        ):
            continue
        units += 1
        if package is None:
            package = packages[0]
        loc = getattr(unit, "name", None)
        if not any(u is unit for u in getattr(package, "_registered_unit_costing", ())):
            findings.append(finding("COSTING_UNIT_NOT_REGISTERED", "error",
                "Unit costing block is absent from the flowsheet registry", loc))
        currency = getattr(package, "base_currency", None)
        if mismatch(getattr(unit, "capital_cost", None), currency, pyo):
            findings.append(finding("COSTING_CURRENCY_MISMATCH", "error",
                f"Capital cost cannot be converted to {currency}", loc))
    for package in packages:
        for attr in ("lcow_flow", "LCOW_flow", "_lcow_flow", "LCOW", "lcow"):
            flow = getattr(package, attr, None)
            if flow is not None:
                # A free cost numerator says nothing about the product flow.
                if attr in {"LCOW", "lcow"}:
                    expr = getattr(flow, "expr", flow)
                    numeric = optional_import("pyomo.core.expr.numeric_expr")
                    if numeric and isinstance(expr, numeric.DivisionExpression):
                        flow = expr.args[1]
                if unlinked(flow):
                    findings.append(finding("LCOW_FLOW_UNLINKED", "warning",
                        "LCOW flow has no free variable", getattr(package, "name", None)))
                break
    return envelope(TOOL, findings, {"unit_costing_blocks": units})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_cli_args(parser)
    parser.add_argument("--static", nargs="+", type=Path)
    parser.add_argument("--entry")
    parser.add_argument("--block")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if sum(bool(x) for x in (args.static, args.file, args.module)) != 1:
            message = "Choose one of --static, --module or --file"
            if not args.json:
                parser.error(message)
            raise ValueError(message)
        if not args.child:
            result = run_fresh(Path(__file__).resolve(), ["--child", "--json", *sys.argv[1:]],
                               cwd=args.cwd, timeout=args.timeout)
        elif args.static:
            result = static(args.static, args.entry)
        else:
            sys.path.insert(0, str(Path.cwd()))
            root = load_target(args.module, args.file, args.builder)
            result = live(resolve_block(root, args.block))
    except Exception as exc:
        unavailable = isinstance(exc, ImportError) and (
            (exc.name or "").split(".")[0] in {
                "pyomo", "idaes", "watertap", "prommis", "pareto", "reaktoro_pse"
            } or optional_import("pyomo") is None
        )
        result = envelope(TOOL, [finding("COSTING_UNAVAILABLE" if unavailable else "COSTING_ERROR",
            "error", str(exc))], {}, status="unavailable" if unavailable else "error")
    return emit(result, args.json)


if __name__ == "__main__":
    sys.exit(main())
