"""Scaling audits operate on source and duck models without an IDAES installation."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

from plugin.scripts.idaes import audit_scaling as audit
from plugin.scripts.idaes import idaes_common as common

np = common.optional_import("numpy")
IMPORTS = """import idaes.core.util.scaling as iscale
from idaes.core.scaling import CustomScalerBase as Base
class UnitScaler(Base):
    pass
"""


class ScalingTests(unittest.TestCase):
    def cli(self, *args, code=0, env=None):
        proc = subprocess.run([sys.executable, audit.__file__, *args, "--json"],
                              text=True, capture_output=True, env=env)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["tool"], "audit_scaling")
        return result

    def test_missing_input_returns_json_error(self):
        self.assertEqual(self.cli(code=2)["status"], "error")

    def test_static(self):
        cases = [
            (IMPORTS + """def configure(m):
    iscale.set_scaling_factor(m.x, 1)
    UnitScaler().scale_model(m)
""", "SCALING_MIXED_MECHANISM", "error", 1),
            (IMPORTS + """def legacy(m):
    iscale.set_scaling_factor(m.x, 1)
def modern(m):
    UnitScaler().scale_model(m)
""", "SCALING_MIXED_MECHANISM", "warning", 0),
            ("""from idaes.core.util.scaling import constraint_scaling_transform as transform
transform(m.c, 2)
""", "SCALING_LEGACY_ONLY", "info", 0),
        ]
        for source, rule, severity, code in cases:
            with self.subTest(severity=severity), tempfile.TemporaryDirectory() as tmp:
                Path(tmp, "model.py").write_text(source + "raise RuntimeError('never execute')")
                result = self.cli("--cwd", tmp, "--static", ".", code=code)
                self.assertEqual([(f["id"], f["severity"]) for f in result["findings"]],
                                 [(rule, severity)])

    def test_class_scope_and_alias_isolation(self):
        source = """from idaes.core.scaling import CustomScalerBase as Base
class Scaler(Base):
    def apply(self, m):
        m.calculate_scaling_factors()
"""
        self.assertEqual(audit.audit_source(source)[0]["severity"], "error")
        self.assertEqual(audit.audit_source("""def first():
    import idaes.core.util.scaling as util
def second(util):
    util.set_scaling_factor(x, 2)
"""), [])

    def test_variables(self):
        block = Obj(vars=[Obj(name="x", value=1e5, _scaling_factor=100),
                          Obj(name="y", value=2), Obj(name="z", value=0, _scaling_factor=1),
                          Obj(name="inactive", active=False)])
        result = audit.audit_model(Obj(fs=block), block_path="fs")
        self.assertEqual(common.exit_code(result), 1)
        bad, missing, unavailable = result["findings"]
        self.assertEqual((bad["id"], bad["severity"], bad["location"]),
                         ("VAR_BADLY_SCALED", "error", "x"))
        self.assertEqual(bad["evidence"], dict(value=1e5, scaling_factor=100,
                                               scaled_value=1e7, band=[1e-4, 1e4]))
        self.assertEqual((missing["id"], missing["severity"]), ("VAR_UNSCALED", "warning"))
        self.assertEqual(unavailable["id"], "JACOBIAN_UNAVAILABLE")

    def test_duck_module_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "duck_model.py").write_text("""from types import SimpleNamespace as Obj
def build_model():
    return Obj(vars=[Obj(name="x", value=-1e5, _scaling_factor=100)])
""")
            result = self.cli("--cwd", tmp, "--module", "duck_model", code=1)
            self.assertEqual(result["findings"][0]["id"], "VAR_BADLY_SCALED")

    def test_sparse_singular(self):
        sparse = common.optional_import("scipy.sparse")
        if sparse is None:
            self.skipTest("requires SciPy")
        result = audit.audit_model(Obj(), jacobian=sparse.diags([1.0, 0.0]))
        json.dumps(result, allow_nan=False)
        self.assertEqual([f["id"] for f in result["findings"]], ["JACOBIAN_ILL_CONDITIONED"])

    def test_no_numpy(self):
        with patch.object(common, "optional_import", return_value=None):
            result = audit.audit_model(Obj(), jacobian=[[1]])
        self.assertEqual(result["findings"][0]["id"], "JACOBIAN_UNAVAILABLE")
        self.assertEqual(common.exit_code(result), 0)

    @unittest.skipIf(np is None, "requires NumPy")
    def test_condition_and_rows(self):
        for small, expected in [(1e-13, [("JACOBIAN_ILL_CONDITIONED", "error")]),
                                (1e-10, [("JACOBIAN_MARGINAL", "warning")]), (1e-3, [])]:
            with self.subTest(small=small):
                model = Obj(jacobian=np.diag([1, small]), constraints=[Obj(name="a"), Obj(name="b")])
                result = audit.audit_model(model)
                self.assertEqual([(f["id"], f["severity"]) for f in result["findings"]],
                                 expected + ([("CONSTRAINT_BADLY_SCALED", "error")] if expected else []))
                if expected:
                    self.assertAlmostEqual(result["findings"][0]["evidence"]["condition_number"]
                                           * small, 1)
                    self.assertEqual(result["findings"][1]["location"], "b")

    @unittest.skipIf(np is None, "requires NumPy")
    def test_explicit_matrix_and_builder(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "target.py").write_text("""from types import SimpleNamespace as Obj
def make():
    print("builder log")
    return Obj(fs=Obj(jacobian=[[1]]))
""")
            np.save(Path(tmp, "jac.npy"), np.diag([1, 1e-10]))
            result = self.cli("--cwd", tmp, "--file", "target.py", "--builder", "make",
                              "--block", "fs", "--jacobian-npy", "jac.npy",
                              "--var-band", "1e-11,10")
            self.assertEqual([f["id"] for f in result["findings"]], ["JACOBIAN_MARGINAL"])

    def test_missing_pyomo(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pyomo.py").write_text("raise ImportError('missing Pyomo')")
            result = self.cli("--module", "fake.idaes.mod", code=3,
                              env=dict(os.environ, PYTHONPATH=tmp))
            self.assertEqual(result["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
