"""Front-door checks for the in-repo dataset convention (check_dataset.py)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "plugin/scripts/sources/check_dataset.py"

HEADER = """schema = 1
id = "amine-co2-vle"
basis = "mole"

[sources.lit-a]
kind = "literature"
citation = "First Author (2020), Table 3"
doi = "10.1000/example"

[sources.campaign-2]
kind = "pilot-plant"
citation = "Absorber campaign 2, steady-state runs 14-31"

[columns.T_K]
unit = "K"

[columns.P_CO2_kPa]
unit = "kPa"
uncertainty = "u_P_CO2_kPa"
censor = "P_CO2_flag"
"""

VLE = """source_key,source_locator,T_K,P_CO2_kPa,u_P_CO2_kPa,P_CO2_flag,phase
lit-a,Table 3 row 1,313.15,1.25,0.05,,liquid
campaign-2,run 14,323.15,0.01,0.002,<,liquid
"""


def run(*arguments: object) -> subprocess.CompletedProcess:
    # -S proves the checker needs no third-party packages.
    return subprocess.run([sys.executable, "-S", str(SCRIPT), *map(str, arguments)],
                          capture_output=True, text=True, check=False)


def write_dataset(root: Path, files: dict[str, str], header: str = HEADER, extra: str = "") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    entries = ""
    for name, content in files.items():
        (root / name).write_text(content, encoding="utf-8")
        digest = hashlib.sha256((root / name).read_bytes()).hexdigest()
        entries += f'\n[[files]]\npath = "{name}"\nsha256 = "{digest}"\n'
    manifest = root / "dataset.toml"
    manifest.write_text(header + entries + extra, encoding="utf-8")
    return manifest


def snapshot(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


class CheckDatasetTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)

    def assertFinding(self, result: subprocess.CompletedProcess, code: int, *fragments: str) -> None:
        self.assertEqual(code, result.returncode, result.stdout + result.stderr)
        for fragment in fragments:
            self.assertIn(fragment, result.stdout)

    def test_clean_manifest_passes_and_one_byte_edit_reports_actual_hash(self):
        # The pilot-plant source has no DOI or Zotero key and still passes.
        write_dataset(self.tmp / "vle", {"vle.csv": VLE})
        self.assertFinding(run(self.tmp), 0, "0 error(s), 0 warning(s) in 1 manifest(s)")

        data = self.tmp / "vle/vle.csv"
        data.write_bytes(data.read_bytes().replace(b"1.25", b"1.26"))
        actual = hashlib.sha256(data.read_bytes()).hexdigest()
        result = run(self.tmp / "vle/dataset.toml")
        self.assertFinding(result, 1, str(data), f'sha256 = "{actual}"')

    def test_manifest_errors(self):
        second = "T_K,P_kPa\n300,1.0\n"
        cases = {
            "undeclared numeric column": (
                {"vle.csv": VLE.replace(",phase\n", ",x_CO2\n").replace(",liquid\n", ",0.1\n")}, HEADER, "",
                "numeric column x_CO2 has no unit"),
            "second file header outside [columns]": (
                {"vle.csv": VLE, "more.csv": "source_key," + second.replace("\n300", "\nlit-a,300")}, HEADER, "",
                "numeric column P_kPa has no unit"),
            "unresolved source_key": (
                {"vle.csv": VLE.replace("campaign-2,run", "campaign-3,run")}, HEADER, "",
                "'campaign-3'"),
            "missing source_key column with two sources": (
                {"vle.csv": VLE.replace("source_key,", "label,")}, HEADER, "",
                "each row needs a source_key column"),
            "censored value in a numeric column": (
                {"vle.csv": VLE.replace("0.01,0.002,<", "<0.01,0.002,")}, HEADER, "",
                "non-numeric value '<0.01'"),
            "missing basis": (
                {"vle.csv": VLE}, HEADER.replace('basis = "mole"\n', ""), "", "missing basis"),
            "remaining placeholder": (
                {"vle.csv": VLE}, HEADER.replace("Table 3", "TODO"), "", "placeholder TODO remains at sources.lit-a.citation"),
            "unknown source kind": (
                {"vle.csv": VLE}, HEADER.replace('"pilot-plant"', '"lab"'), "", "sources.campaign-2.kind must be one of"),
            "declared column absent": (
                {"vle.csv": VLE}, HEADER + '\n[columns.x_CO2]\nunit = "1"\n', "", "declared column x_CO2 appears in no"),
            "dangling censor reference": (
                {"vle.csv": VLE}, HEADER.replace('censor = "P_CO2_flag"', 'censor = "flag"'), "",
                "columns.P_CO2_kPa.censor names 'flag'"),
            "bad censor mark": (
                {"vle.csv": VLE.replace("0.002,<", "0.002,below")}, HEADER, "", "censor column P_CO2_flag line 3"),
            "duplicate header": (
                {"vle.csv": VLE.replace(",phase\n", ",T_K\n")}, HEADER, "", "duplicate column header(s): T_K"),
            "empty header": (
                {"vle.csv": VLE.replace(",phase\n", ",\n")}, HEADER, "", "empty column header"),
            "ragged row": (
                {"vle.csv": VLE + "lit-a,x,1,2\n"}, HEADER, "", "do not match the 7-column header (first at line 4)"),
            "missing file": (
                {"vle.csv": VLE}, HEADER, '\n[[files]]\npath = "gone.csv"\nsha256 = "' + "0" * 64 + '"\n',
                "listed file is missing"),
        }
        for label, (files, header, extra, fragment) in cases.items():
            with self.subTest(label):
                manifest = write_dataset(self.tmp / label.replace(" ", "-"), files, header, extra)
                self.assertFinding(run(manifest), 1, fragment)

    def test_censored_value_passes_once_moved_to_its_censor_column(self):
        # VLE already carries 0.01 with "<" in P_CO2_flag; the hint above names that fix.
        self.assertFinding(run(write_dataset(self.tmp / "ok", {"vle.csv": VLE})), 0)

    def test_path_escaping_the_manifest_directory_is_rejected(self):
        (self.tmp / "outside.csv").write_text("T_K\n300\n")
        digest = hashlib.sha256((self.tmp / "outside.csv").read_bytes()).hexdigest()
        manifest = write_dataset(self.tmp / "inner", {}, extra=f'[[files]]\npath = "../outside.csv"\nsha256 = "{digest}"\n')
        self.assertFinding(run(manifest), 1, "must stay inside the manifest directory")

    def test_identical_copies_warn_without_origin_and_fail_under_strict(self):
        write_dataset(self.tmp / "repo-a/data", {"vle.csv": VLE})
        write_dataset(self.tmp / "repo-b/data", {"vle.csv": VLE})
        self.assertFinding(run(self.tmp), 0, "warning:", "without [origin]")
        self.assertFinding(run(self.tmp, "--strict"), 1, "without [origin]")

        origin = '\n[origin]\nrepository = "https://github.com/example/repo-a"\ncommit = "' + "a" * 40 + '"\npath = "data"\n'
        write_dataset(self.tmp / "repo-b/data", {"vle.csv": VLE}, extra=origin)
        self.assertFinding(run(self.tmp, "--strict"), 0, "0 warning(s)")

    def test_origin_root_flags_a_copy_whose_upstream_changed(self):
        write_dataset(self.tmp / "upstream/data", {"vle.csv": VLE})
        origin = '\n[origin]\nrepository = "https://github.com/example/upstream"\ncommit = "' + "b" * 40 + '"\npath = "data"\n'
        copy = write_dataset(self.tmp / "consumer/data", {"vle.csv": VLE}, extra=origin)
        self.assertFinding(run(copy, "--origin-root", self.tmp / "upstream", "--strict"), 0)

        upstream = self.tmp / "upstream/data/vle.csv"
        upstream.write_text(VLE.replace("1.25", "1.30"))
        result = run(copy, "--origin-root", self.tmp / "upstream", "--json")
        self.assertEqual(0, result.returncode, result.stderr)
        warnings = [item for item in json.loads(result.stdout)["findings"] if item["level"] == "warning"]
        self.assertEqual(1, len(warnings))
        self.assertIn("no longer matches upstream", warnings[0]["message"])
        self.assertEqual(1, run(copy, "--origin-root", self.tmp / "upstream", "--strict").returncode)

    def test_init_writes_nothing_and_filled_starter_passes(self):
        folder = self.tmp / "vle"
        folder.mkdir()
        (folder / "vle.csv").write_text(VLE)
        before = snapshot(folder)
        result = run("--init", folder)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(before, snapshot(folder))
        starter = result.stdout
        self.assertIn('[columns.T_K]\nunit = "K"', starter)
        self.assertNotIn("[columns.P_CO2_flag]", starter)
        self.assertNotIn("[columns.source_locator]", starter)

        manifest = folder / "dataset.toml"
        manifest.write_text(starter)
        self.assertFinding(run(manifest), 1, "placeholder TODO remains")
        filled = (starter.replace('title = "TODO"', 'title = "CO2 over amine"')
                  .replace('basis = "TODO"', 'basis = "mole"')
                  .replace('kind = "TODO"', 'kind = "literature"', 1)
                  .replace('kind = "TODO"', 'kind = "pilot-plant"', 1)
                  .replace('citation = "TODO"', 'citation = "Reference table"'))
        manifest.write_text(filled)
        self.assertFinding(run(manifest), 0, "0 error(s), 0 warning(s)")

    def test_init_handles_compound_units_and_does_not_mistake_species_for_units(self):
        folder = self.tmp / "amine"
        folder.mkdir()
        (folder / "data.csv").write_text(
            "w_MEA_kg_per_kg,x_CO2,T_K,m_kg,mu_mPa_s,Cp_J_per_mol_K,Cp3_J_per_mol_per_K,mol_per_L\n"
            "0.30,0.05,313.15,1.2,0.89,4180.0,4180.0,5.0\n"
        )
        result = run("--init", folder)
        self.assertEqual(0, result.returncode, result.stderr)
        starter = result.stdout
        self.assertIn('[columns.w_MEA_kg_per_kg]\nunit = "kg/kg"', starter)
        self.assertIn('[columns.T_K]\nunit = "K"', starter)
        self.assertIn('[columns.m_kg]\nunit = "kg"', starter)
        for col in ("x_CO2", "mu_mPa_s", "Cp_J_per_mol_K", "Cp3_J_per_mol_per_K", "mol_per_L"):
            self.assertIn(f'[columns.{col}]\nunit = "TODO"', starter, col)
        manifest = folder / "dataset.toml"
        manifest.write_text(
            starter.replace('title = "TODO"', 'title = "Amine VLE"')
            .replace('basis = "TODO"', 'basis = "mass"')
            .replace('kind = "TODO"', 'kind = "literature"')
            .replace('citation = "TODO"', 'citation = "Author (2025)"')
        )
        # Leaving unrecognized or multi-part unit columns as TODO must still fail until filled in.
        self.assertFinding(run(manifest), 1, "placeholder TODO remains")
        manifest.write_text(manifest.read_text().replace('unit = "TODO"', 'unit = "mol/mol"'))
        self.assertFinding(run(manifest), 0, "0 error(s), 0 warning(s)")

    def test_bare_csv_warnings_and_directory_scan_skips_bare_csvs(self):
        bare = self.tmp / "sweep.csv"
        bare.write_text("case,temperature,P_kPa\na,300,1.0\n")
        result = run(bare)
        self.assertFinding(result, 0, "numeric column temperature has no unit suffix", "no source_* provenance column")
        self.assertNotIn("column P_kPa", result.stdout)
        self.assertEqual(1, run(bare, "--strict").returncode)
        self.assertFinding(run(self.tmp, "--strict"), 0, "0 manifest(s)")

        tier0 = self.tmp / "tier0.csv"
        tier0.write_text("source_key,T_K,P_kPa\nlit-a,300,1.0\n")
        self.assertFinding(run(tier0, "--strict"), 0, "0 warning(s)")

    def test_unreadable_path_and_bad_usage_exit_2(self):
        self.assertEqual(2, run(self.tmp / "missing").returncode)
        self.assertEqual(2, run("--init", self.tmp, "--strict").returncode)


if __name__ == "__main__":
    unittest.main()
