"""Shared output, model loading and traversal for IDAES diagnostics."""

import ast
import importlib
import importlib.metadata
import importlib.util
import json
import platform
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

SCHEMA_VERSION = 1
EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2
EXIT_UNAVAILABLE = 3

_EXIT_CODES = {
    "ok": EXIT_OK,
    "findings": EXIT_FINDINGS,
    "error": EXIT_USAGE,
    "unavailable": EXIT_UNAVAILABLE,
}


def finding(id: str, severity: str, message: str, location: str | None = None, **evidence) -> dict:
    if severity not in {"error", "warning", "info"}:
        raise ValueError(f"Invalid severity: {severity}")
    return {"id": id, "severity": severity, "message": message,
            "location": location, "evidence": evidence}


def environment() -> dict:
    versions = {"python": platform.python_version()}
    for name in ("pyomo", "idaes", "watertap", "prommis", "project-pareto"):
        try:
            versions[name] = importlib.metadata.version("idaes-pse" if name == "idaes" else name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


# The public envelope keyword shadows environment() inside the function.
_default_environment = environment


def envelope(tool: str, findings: list[dict], summary: dict, *,
             status: str | None = None, environment: dict | None = None) -> dict:
    findings = list(findings)
    if status is None:
        status = "findings" if any(f["severity"] == "error" for f in findings) else "ok"
    if status not in _EXIT_CODES:
        raise ValueError(f"Invalid status: {status}")
    return {
        "tool": tool, "schema_version": SCHEMA_VERSION, "status": status,
        "environment": _default_environment() if environment is None else environment,
        "findings": findings, "summary": dict(summary),
    }


def exit_code(result: dict) -> int:
    return _EXIT_CODES[result["status"]]


def emit(result: dict, as_json: bool) -> int:
    if as_json:
        print(json.dumps(result, sort_keys=True, indent=2))
    else:
        for item in result["findings"]:
            where = "" if item["location"] is None else f" {item['location']}"
            print(f"{item['severity'].upper()} {item['id']}{where}: {item['message']}")
        print(f"status={result['status']}", *(f"{k}={v}" for k, v in result["summary"].items()))
    return exit_code(result)


def optional_import(name: str):
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


def load_target(module: str | None = None, file: str | None = None,
                builder: str = "build_model", kwargs: dict | None = None):
    """Execute a trusted model builder from exactly one source."""
    if bool(module) == bool(file):
        raise ValueError("Specify exactly one of module or file")
    if module:
        target = importlib.import_module(module)
    else:
        name = f"_idaes_target_{uuid4().hex}"
        spec = importlib.util.spec_from_file_location(name, file)
        if spec is None or spec.loader is None:
            raise ValueError(f"Cannot load Python file: {file}")
        target = importlib.util.module_from_spec(spec)
        # Dataclasses and other decorators look up the defining module.
        sys.modules[name] = target
        try:
            spec.loader.exec_module(target)
        except BaseException:
            del sys.modules[name]
            raise
    for attr in builder.split("."):
        target = getattr(target, attr)
    if not callable(target):
        raise ValueError(f"Builder {builder!r} is not callable")
    return target(**(kwargs or {}))


def _tail(output):
    if isinstance(output, bytes):  # TimeoutExpired can carry bytes even in text mode.
        output = output.decode(errors="replace")
    return (output or "")[-2000:]


def run_fresh(script: str | Path, args: list[str], cwd: str | Path | None = None,
              timeout: float = 600.0) -> dict:
    """Keep child findings even when its exit code is nonzero."""
    try:
        child = subprocess.run([sys.executable, str(script), *args], cwd=cwd,
                               capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        issue = finding("SUBPROCESS_TIMEOUT", "error", "Diagnostic timed out",
                        timeout=timeout, stdout_tail=_tail(exc.stdout), stderr_tail=_tail(exc.stderr))
    else:
        # A builder may log before the final, potentially multi-line JSON object.
        output = child.stdout.strip()
        start = output.find("{")
        decoder = json.JSONDecoder()
        while start != -1:
            try:
                result, end = decoder.raw_decode(output, start)
            except json.JSONDecodeError:
                pass
            else:
                if end == len(output):
                    return result
            start = output.find("{", start + 1)
        issue = finding("SUBPROCESS_INVALID_OUTPUT", "error", "Expected a JSON object on stdout",
                        returncode=child.returncode, stdout_tail=_tail(child.stdout),
                        stderr_tail=_tail(child.stderr))
    return envelope(Path(script).stem, [issue], {}, status="error")


def resolve_block(root, path: str | None):
    if not path:
        return root
    if hasattr(root, "find_component"):
        return root.find_component(path)
    for part in path.split("."):
        attr, *indices = part.split("[")
        root = getattr(root, attr)
        for index in indices:
            key = index.removesuffix("]")
            try:
                key = ast.literal_eval(key)
            except (ValueError, SyntaxError):
                pass  # Unquoted component labels are strings.
            root = root[key]
    return root


def value(x) -> float | None:
    if x is None:
        return None
    pyo = optional_import("pyomo.environ")
    try:
        if pyo is not None and hasattr(x, "is_numeric_type"):
            x = pyo.value(x, exception=False)
        else:
            x = getattr(x, "value", x)
            if callable(x):
                x = x()
        return float(x) if x is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def iter_components(block, kind: str, active: bool = True):
    names = {
        "Var": ("vars", "variables", "Var", "var"),
        "Constraint": ("constraints", "Constraint", "constraint"),
        "Expression": ("expressions", "Expression", "expression"),
    }
    if kind not in names:
        raise ValueError(f"Unknown component kind: {kind}")
    if hasattr(block, "component_data_objects"):
        pyo = optional_import("pyomo.environ")
        blocks = optional_import("pyomo.core.base.block")
        is_block = blocks and isinstance(block, (blocks.Block, blocks.BlockData))
        ctype = getattr(pyo, kind) if pyo and is_block else kind
        yield from block.component_data_objects(ctype, active=active, descend_into=True)
        return
    for name in names[kind]:
        items = getattr(block, name, None)
        if items is not None:
            for item in items.values() if isinstance(items, dict) else items:
                if not active or getattr(item, "active", True):
                    yield item
            return


def scaling_factor(component) -> float | None:
    base = optional_import("pyomo.core.base.component")
    if base and isinstance(component, (base.Component, base.ComponentData)):
        scaling = optional_import("idaes.core.util.scaling")
        if scaling and hasattr(scaling, "get_scaling_factor"):
            factor = scaling.get_scaling_factor(component)
            if factor is not None:
                return float(factor)
    owner = component
    while owner is not None:
        mapping = getattr(owner, "scaling_factor", None)
        if mapping is not None:
            for key in (component, getattr(component, "name", None)):
                if key is None:
                    continue
                try:
                    factor = mapping[key]
                except (KeyError, TypeError):
                    continue
                if factor is not None:
                    return value(factor)
        factor = getattr(owner, "_scaling_factor", None)
        if factor is not None:
            return value(factor)
        owner = getattr(owner, "parent_block", lambda: None)()
    return None


def add_common_cli_args(parser):
    parser.add_argument("--json", action="store_true")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--module")
    source.add_argument("--file")
    parser.add_argument("--builder", default="build_model")
    parser.add_argument("--cwd")
    parser.add_argument("--timeout", type=float, default=600.0)
