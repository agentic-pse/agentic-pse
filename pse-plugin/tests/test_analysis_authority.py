"""Front-door checks for the analysis authority contract (check_analysis_authority.py)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "plugin/scripts/workflow"
SCRIPT = SCRIPTS / "check_analysis_authority.py"
sys.path.insert(0, str(SCRIPTS))
import check_analysis_authority as authority  # noqa: E402

ROOT = "analyses/vapor-pressure"
FIT = f"{ROOT}/results/fit.csv"
FIGURE = f"{ROOT}/figures/fit.svg"
INPUT = f"{ROOT}/inputs/points.csv"
REPLAY = f"{ROOT}/results/replay.json"
# A reviewed table keeps its failed and excluded cases.
TABLE = "case,status,P_kPa\n1,passed,10.1\n2,failed,\n3,excluded,\n"


class Repo(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q", "-b", "main")

    def git(self, *arguments: str) -> str:
        environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        return subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments],
            capture_output=True, text=True, check=True, env=environment).stdout.strip()

    def write(self, files: dict[str, str]) -> None:
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode("utf-8"))

    def stage(self, files: dict[str, str] | None = None) -> None:
        self.write(files or {})
        self.git("add", "-A", "-f")

    def commit(self, files: dict[str, str] | None = None) -> None:
        self.stage(files)
        self.git("commit", "-q", "--allow-empty", "-m", "snapshot")

    def inventory(self, document: dict) -> None:
        self.stage({"analyses/authority.json": json.dumps(document, indent=2)})

    def enroll(self, edit=None, **top) -> dict:
        """Commit a valid greenfield study; `edit` changes the entry before it is fingerprinted."""
        self.write({FIT: TABLE, FIGURE: "<svg/>\n", INPUT: "T_K,P_kPa\n300,10\n", REPLAY: "{}\n",
                    f"{ROOT}/scripts/fit.py": "print('fit')\n"})
        entry = {"root": ROOT,
                 "current": {"intended_use": "Report fitted pressures", "review": "PR 12",
                             "artifacts": {"fit": FIT, "figure": {"path": FIGURE}},
                             "inputs": {"points": INPUT}, "fingerprint": "pending"},
                 "supporting": {"replay": {"path": REPLAY, "reader": "regression replay"}}}
        if edit:
            edit(entry)
        document = {"schema": 1, "studies": {"vapor": entry}, **top}
        self.inventory(document)
        if "current" in entry:
            self.review(document, "vapor")
        self.commit()
        return document

    def review(self, document: dict, study: str) -> None:
        document["studies"][study]["current"]["fingerprint"] = authority.compute_fingerprint(
            self.root, study, staged=True)
        self.inventory(document)

    def cli(self, *arguments: str) -> subprocess.CompletedProcess:
        # -S proves the checker needs no third-party packages.
        return subprocess.run([sys.executable, "-S", str(SCRIPT), *arguments, "--repo", str(self.root)],
                              capture_output=True, text=True, check=False)

    def messages(self, **options) -> str:
        report = authority.validate_repository(self.root, **options)
        self.assertEqual(report["ok"], not report["findings"])
        return "\n".join(f"{item['path']}: {item['message']}" for item in report["findings"])

    def assert_fails(self, path: str, reason: str, **options) -> None:
        text = self.messages(**options)
        self.assertRegex(text, f"(?m)^{path}: .*{reason}")


class Passing(Repo):
    def test_greenfield_validates_resolves_and_fingerprints_with_failed_rows_retained(self):
        self.enroll()
        for flags in ([], ["--staged"]):
            result = self.cli("validate", "--json", *flags)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual((True, True, []), (report["ok"], report["enrolled"], report["findings"]))

        # The documented digest, computed here from Git's own blob ids.
        rows = sorted([["artifact", "fit", self.git("rev-parse", f"HEAD:{FIT}")],
                       ["artifact", "figure", self.git("rev-parse", f"HEAD:{FIGURE}")],
                       ["input", "points", self.git("rev-parse", f"HEAD:{INPUT}")]])
        expected = hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(expected, self.cli("fingerprint", "--study", "vapor").stdout.strip())

        result = self.cli("resolve", "--study", "vapor", "--key", "fit")
        self.assertEqual((0, FIT), (result.returncode, result.stdout.strip()), result.stderr)
        record = json.loads(self.cli("resolve", "--study", "vapor", "--key", "replay", "--json").stdout)
        self.assertEqual(("supporting", REPLAY, "regression replay"), (record["tier"], record["path"], record["reader"]))
        # Resolved: Git names the long Windows path where the temporary directory may use a short one.
        self.assertEqual((self.root / REPLAY).resolve(), Path(record["absolute_path"]).resolve())
        self.assertEqual(str(self.root.resolve()), str(Path(record["repo_root"]).resolve()))
        result = self.cli("resolve", "--study", "vapor", "--key", "replay", "--tier", "current")
        self.assertEqual(1, result.returncode)
        self.assertIn("no current artifact", result.stderr)

    def test_promoted_result_resolves_from_a_fresh_checkout_but_scratch_does_not_travel(self):
        self.enroll()
        self.write({".pse-runs/vapor/2/cases.csv": TABLE})  # an unpromoted run stays in its worktree
        with tempfile.TemporaryDirectory() as directory:
            clone = Path(directory) / "clone"
            subprocess.run(["git", "clone", "-q", str(self.root), str(clone)], check=True, capture_output=True)
            self.assertFalse((clone / ".pse-runs").exists())
            result = subprocess.run([sys.executable, "-S", str(SCRIPT), "resolve", "--study", "vapor", "--key", "fit",
                                     "--tier", "current", "--json", "--repo", str(clone)],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(0, result.returncode, result.stderr)
            record = json.loads(result.stdout)
            self.assertEqual(("current", "Report fitted pressures", TABLE),
                             (record["tier"], record["intended_use"],
                              Path(record["absolute_path"]).read_text(encoding="utf-8")))

    def test_brownfield_root_passes_and_legacy_freeze_rejects_only_new_undeclared_files(self):
        self.write({"studies/old/output/run1.csv": "a\n1\n", "studies/old/output/run2.csv": "a\n2\n"})
        document = {"schema": 1, "legacy_output_roots": ["studies/old/output/"], "studies": {"old": {
            "root": "studies/old", "supporting": {"first": {"path": "studies/old/output/run1.csv",
                                                              "reader": "audit"}}}}}
        self.inventory(document)
        self.commit()
        self.assertEqual("", self.messages())
        self.assertEqual("", self.messages(staged=True))
        base = self.git("rev-parse", "HEAD")

        self.stage({"studies/old/output/run2.csv": "a\n3\n"})  # changing a legacy file is not adding one
        self.assertEqual("", self.messages(staged=True))
        self.stage({"studies/old/output/run3.csv": "a\n3\n"})
        self.assert_fails("studies/old/output/run3.csv", "legacy output root", staged=True)
        self.commit()
        self.assert_fails("studies/old/output/run3.csv", "legacy output root", base_ref=base)
        self.assertEqual(1, self.cli("validate", "--base-ref", base).returncode)
        self.assertNotIn("run2", self.messages(base_ref=base))

        document["studies"]["old"]["supporting"]["third"] = {"path": "studies/old/output/run3.csv",
                                                           "reader": "audit"}
        self.inventory(document)
        self.commit()
        self.assertEqual("", self.messages(base_ref=base))
        self.assertEqual(2, self.cli("validate", "--base-ref", "no-such-ref").returncode)

    def test_legacy_subtree_inside_enrolled_results_allows_existing_and_freezes_additions(self):
        legacy_dir = f"{ROOT}/results/old"
        self.write({f"{legacy_dir}/run1.csv": "a\n1\n", f"{legacy_dir}/plot.py": "print('old')\n"})
        self.enroll(legacy_output_roots=[legacy_dir])
        base = self.git("rev-parse", "HEAD")

        # Existing undeclared legacy files (including old scripts) pass until retired.
        for options in ({}, {"staged": True}, {"base_ref": base}):
            self.assertEqual("", self.messages(**options))

        # Unchecked freeze is surfaced when no base or --staged is given.
        plain = self.cli("validate")
        self.assertEqual(0, plain.returncode, plain.stdout)
        self.assertIn("legacy freeze unchecked", plain.stdout)
        report = json.loads(self.cli("validate", "--json").stdout)
        self.assertEqual((True, False), (report["has_legacy_roots"], report["legacy_freeze_checked"]))

        # Newly added files inside the legacy subtree fail staged and --base-ref checks.
        self.stage({f"{legacy_dir}/run2.csv": "a\n2\n", f"{legacy_dir}/new.py": "print('new')\n"})
        self.assert_fails(f"{legacy_dir}/run2.csv", "legacy output root", staged=True)
        self.assert_fails(f"{legacy_dir}/new.py", "legacy output root", staged=True)
        self.commit()
        self.assert_fails(f"{legacy_dir}/run2.csv", "legacy output root", base_ref=base)
        self.assert_fails(f"{legacy_dir}/new.py", "legacy output root", base_ref=base)

    def test_base_ref_compares_from_the_merge_base(self):
        self.write({"legacy/kept.csv": "1\n"})
        self.enroll(legacy_output_roots=["legacy"])
        self.git("checkout", "-q", "-b", "topic")
        self.git("checkout", "-q", "main")
        self.git("rm", "-q", "legacy/kept.csv")
        self.commit()
        self.git("checkout", "-q", "topic")
        # main removed the file after the branch point; the branch did not add it.
        self.assertEqual("", self.messages(base_ref="main"))

    def test_unenrolled_repository_passes(self):
        self.assertEqual("", self.messages())  # no commit yet
        self.commit({"results/anything.csv": "1\n", "src/a.py": "pass\n"})
        result = self.cli("validate", "--json")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(json.loads(result.stdout)["enrolled"])
        self.assertIsNone(authority.load_authority(self.root))
        self.write({"analyses/authority.json": "{not tracked"})
        self.assertEqual("", self.messages(staged=True))


class Failing(Repo):
    def test_force_added_scratch_and_generated_files_fail_enrolled_or_not(self):
        scratch = [".pse-runs/vapor/1/cases.csv", "sub/.pse-runs/x.txt", ".snakemake/log",
                   "analyses/_site/index.html"]
        for enrolled in (False, True):
            with self.subTest(enrolled=enrolled):
                if enrolled:
                    self.git("rm", "-q", "-r", "--cached", ".")
                    self.enroll()
                    self.git("rm", "-q", "-r", "--cached", *scratch)
                    self.git("commit", "-q", "-m", "clean")
                    self.assertEqual("", self.messages(staged=True))
                self.write({".gitignore": ".pse-runs/\n.snakemake/\nanalyses/_site/\n",
                            **{name: "x\n" for name in scratch}})
                self.git("add", "-f", *scratch)
                result = self.cli("validate", "--staged")
                self.assertEqual(1, result.returncode, result.stdout)
                for name in scratch:
                    self.assert_fails(name, "scratch or generated", staged=True)
                self.git("commit", "-q", "-m", "smuggled")
                self.assert_fails(scratch[0], "scratch or generated")

    def test_unlisted_siblings_and_misplaced_code_fail(self):
        self.enroll()
        extra = [f"{ROOT}/results/option_2.csv", f"{ROOT}/figures/deep/draft.png", f"{ROOT}/results/README.md",
                 f"{ROOT}/results/refit.py", f"{ROOT}/figures/draw.ipynb"]
        self.commit({name: "x\n" for name in extra})
        for name in extra:
            self.assert_fails(name, "no exact entry")
        self.assert_fails(f"{ROOT}/results/refit.py", "code does not belong")
        self.assert_fails(f"{ROOT}/figures/draw.ipynb", "code does not belong")

    def test_declaring_code_under_results_does_not_excuse_it(self):
        def edit(entry):
            self.write({f"{ROOT}/results/run.sh": "true\n"})
            entry["supporting"]["runner"] = {"path": f"{ROOT}/results/run.sh", "reader": "x"}
        self.enroll(edit)
        self.assert_fails(f"{ROOT}/results/run.sh", "code does not belong")

    def test_listing_output_only_as_input_does_not_satisfy_results_coverage(self):
        draft = f"{ROOT}/results/draft_v7.csv"

        def edit(entry):
            self.write({draft: "x" * 200})
            entry["current"]["inputs"]["draft"] = draft

        self.enroll(edit)
        self.assert_fails(draft, "no exact entry")

    def test_resolve_rejects_modified_or_missing_working_tree_file(self):
        self.enroll()
        self.write({FIT: TABLE.replace("10.1", "99.9")})
        result = self.cli("resolve", "--study", "vapor", "--key", "fit")
        self.assertEqual(1, result.returncode)
        self.assertIn("working-tree bytes differ", result.stderr)

        # Staging without committing still fails default (HEAD) resolve.
        self.git("add", FIT)
        result = self.cli("resolve", "--study", "vapor", "--key", "fit")
        self.assertEqual(1, result.returncode)
        self.assertIn("working-tree bytes differ", result.stderr)

        # Deleting the file on disk fails too.
        self.git("reset", "-q", "--hard")
        (self.root / FIT).unlink()
        result = self.cli("resolve", "--study", "vapor", "--key", "fit")
        self.assertEqual(1, result.returncode)
        self.assertIn("missing or not a regular file", result.stderr)

    def test_intent_to_add_file_fails_staged_validation(self):
        document = self.enroll()
        pending = f"{ROOT}/results/pending.csv"
        self.write({pending: "a\n1\n"})
        self.git("add", "-N", pending)
        document["studies"]["vapor"]["supporting"]["pending"] = {"path": pending, "reader": "audit"}
        self.write({"analyses/authority.json": json.dumps(document)})
        self.git("add", "analyses/authority.json")
        self.assert_fails(pending, "not tracked", staged=True)

    def test_stale_directory_symlink_and_mistyped_root_entries_fail(self):
        document = self.enroll()
        blob = self.git("rev-parse", f"HEAD:{FIT}")
        link = f"{ROOT}/results/link.csv"
        self.git("update-index", "--add", "--cacheinfo", f"120000,{blob},{link}")
        supporting = document["studies"]["vapor"]["supporting"]
        supporting["link"] = {"path": link, "reader": "x"}
        supporting["folder"] = {"path": f"{ROOT}/inputs", "reader": "x"}
        supporting["gone"] = {"path": f"{ROOT}/results/gone.csv", "reader": "x"}
        document["studies"]["typo"] = {"root": "analyses/vapour", "supporting": {
            "code": {"path": f"{ROOT}/scripts/fit.py", "reader": "x"}}}
        # Write only the inventory so the index-only symlink survives.
        self.write({"analyses/authority.json": json.dumps(document)})
        self.git("add", "analyses/authority.json")
        self.git("commit", "-q", "-m", "bad entries")
        self.assert_fails(link, "symlink")
        self.assert_fails(f"{ROOT}/inputs", "directory")
        self.assert_fails(f"{ROOT}/results/gone.csv", "not tracked")
        self.assert_fails("analyses/vapour", "root is not a directory")
        self.assertEqual(1, self.cli("resolve", "--study", "vapor", "--key", "gone").returncode)

    def test_removed_current_artifact_fails_validate_resolve_and_fingerprint(self):
        self.enroll()
        self.git("rm", "-q", FIGURE)
        self.git("commit", "-q", "-m", "drop figure")
        self.assert_fails(FIGURE, "not tracked")
        self.assertEqual(1, self.cli("resolve", "--study", "vapor", "--key", "fit").returncode)
        self.assertEqual(1, self.cli("fingerprint", "--study", "vapor").returncode)

    def test_globs_escapes_and_schema_violations_fail(self):
        document = self.enroll()
        good = json.dumps(document)

        def current(d):
            return d["studies"]["vapor"]["current"]

        bad = {"glob": ("is a glob", lambda d: current(d)["artifacts"].update(fit=f"{ROOT}/results/*.csv")),
               "class": ("is a glob", lambda d: current(d)["inputs"].update(points="data/p[0].csv")),
               "absolute": ("POSIX path", lambda d: d["studies"]["vapor"].update(root="/srv/analyses")),
               "escape": ("without", lambda d: current(d)["artifacts"].update(fit="../outside.csv")),
               "legacy": ("without", lambda d: d.update(legacy_output_roots=["a/../b"])),
               "top": ("unknown key 'extra'", lambda d: d.update(extra=1)),
               "study": ("unknown key 'notes'", lambda d: d["studies"]["vapor"].update(notes="x")),
               "current": ("unknown key 'status'", lambda d: current(d).update(status="final")),
               "artifact": ("unknown key 'reader'",
                            lambda d: current(d)["artifacts"]["figure"].update(reader="x")),
               "reader": ("reader must be", lambda d: d["studies"]["vapor"]["supporting"]["replay"].pop("reader")),
               "review": ("review must be", lambda d: current(d).update(review="  ")),
               "empty": ("is empty", lambda d: d["studies"]["vapor"].update(supporting={})),
               "neither": ("needs current or supporting",
                           lambda d: d["studies"].update(bare={"root": ROOT})),
               "schema": ("schema must be 1", lambda d: d.update(schema=True)),
               "limit": ("positive integer", lambda d: d.update(limits={"json_bytes": "1"}))}
        for name, (reason, edit) in bad.items():
            with self.subTest(name):
                broken = json.loads(good)
                edit(broken)
                self.inventory(broken)
                self.assert_fails("analyses/authority.json", reason, staged=True)
        for text in ("{", good.replace('"schema": 1', '"schema": 1, "schema": 1')):
            with self.subTest(text=text[:30]):
                self.stage({"analyses/authority.json": text})
                self.assert_fails("analyses/authority.json", "invalid JSON", staged=True)
                with self.assertRaises(authority.AuthorityError):
                    authority.load_authority(self.root, staged=True)

    def test_duplicate_artifact_ownership_fails_but_shared_inputs_pass(self):
        document = self.enroll()
        reuse = {"root": ROOT, "current": {"intended_use": "x", "review": "x", "fingerprint": "pending",
                                           "artifacts": {"code": f"{ROOT}/scripts/fit.py"},
                                           "inputs": {"points": INPUT, "upstream": FIT}}}
        document["studies"]["second"] = reuse
        self.inventory(document)
        self.review(document, "second")
        self.assertEqual("", self.messages(staged=True))

        for name, path in (("study", FIT), ("key", REPLAY), ("tier", FIGURE)):
            with self.subTest(name):
                broken = json.loads(json.dumps(document))
                target = "second" if name == "study" else "vapor"
                broken["studies"][target].setdefault("supporting", {})["again"] = {"path": path, "reader": "x"}
                self.inventory(broken)
                self.assert_fails(path, "duplicate artifact ownership", staged=True)

    def test_overwrite_and_key_swap_stale_the_review_but_a_move_keeps_it(self):
        document = self.enroll()
        reviewed = document["studies"]["vapor"]["current"]["fingerprint"]

        moved = f"{ROOT}/results/pressures.csv"
        self.git("mv", FIT, moved)
        document["studies"]["vapor"]["current"]["artifacts"]["fit"] = moved
        self.inventory(document)
        self.commit()
        self.assertEqual("", self.messages())
        self.assertEqual(reviewed, authority.compute_fingerprint(self.root, "vapor"))

        for name, content in ((moved, TABLE.replace("10.1", "10.2")), (INPUT, "T_K,P_kPa\n300,11\n")):
            with self.subTest(name):
                self.commit({name: content})
                self.assert_fails("analyses/authority.json", "fingerprint is stale")
                result = self.cli("resolve", "--study", "vapor", "--key", "fit", "--json")
                self.assertEqual(1, result.returncode)
                self.assertIn("stale", result.stdout)
                self.git("reset", "-q", "--hard", "HEAD~1")
                self.assertEqual("", self.messages())

        artifacts = document["studies"]["vapor"]["current"]["artifacts"]
        artifacts["fit"], artifacts["figure"] = artifacts["figure"]["path"], artifacts["fit"]
        self.inventory(document)
        self.assert_fails("analyses/authority.json", "fingerprint is stale", staged=True)

    def test_staged_mode_reads_the_index_not_the_working_tree(self):
        self.enroll()
        # Bad staged bytes hidden behind a restored working copy.
        self.stage({FIT: "case,status,P_kPa\n1,passed,99\n"})
        self.write({FIT: TABLE})
        self.assert_fails("analyses/authority.json", "fingerprint is stale.*fingerprint --staged", staged=True)
        self.assertEqual("", self.messages())  # the commit is still good
        self.git("reset", "-q", "--hard")

        # Bad staged inventory hidden the same way.
        good = (self.root / "analyses/authority.json").read_text()
        self.stage({"analyses/authority.json": good.replace('"schema": 1', '"schema": 2')})
        self.write({"analyses/authority.json": good})
        self.assert_fails("analyses/authority.json", "schema must be 1", staged=True)
        self.git("reset", "-q", "--hard")

        # Good staged state passes although the working copy is wrecked.
        self.write({FIT: "garbage\n", "analyses/authority.json": "{", f"{ROOT}/results/untracked.csv": "1\n"})
        result = self.cli("validate", "--staged")
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_unmerged_index_fails(self):
        self.enroll()
        blob = self.git("rev-parse", f"HEAD:{FIT}")
        subprocess.run(["git", "-C", str(self.root), "update-index", "--index-info"], check=True,
                       input=f"0 {'0' * len(blob)}\t{FIT}\n100644 {blob} 2\t{FIT}\n".encode())
        self.assert_fails(FIT, "unmerged", staged=True)

    def test_size_caps_apply_unless_allow_large(self):
        limits = {"json_bytes": 40, "json_lines": 3, "text_bytes": 100, "binary_bytes": 200}
        sizes = {"big.json": '{"a": "' + "x" * 40 + '"}', "long.json": "[\n1,\n2\n]\n",
                 "big.csv": "x" * 101, "big.bin": "\0" * 201, "ok.bin": "\0" * 150}
        paths = {name: f"{ROOT}/results/{name}" for name in sizes}

        def edit(entry):
            self.write({paths[name]: content for name, content in sizes.items()})
            for name, path in paths.items():
                entry["supporting"][name] = {"path": path, "reader": "x"}

        document = self.enroll(edit, limits=limits)
        text = self.messages()
        for name, cap in (("big.json", "json_bytes"), ("long.json", "json_lines"),
                          ("big.csv", "text_bytes"), ("big.bin", "binary_bytes")):
            self.assertRegex(text, f"(?m)^{paths[name]}: .*over {cap}")
        self.assertNotIn("ok.bin", text)

        for name in sizes:
            document["studies"]["vapor"]["supporting"][name]["allow_large"] = True
        self.inventory(document)
        self.assertEqual("", self.messages(staged=True))

    def test_default_caps_and_large_current_artifact_opt_in(self):
        def edit(entry):
            self.write({FIT: "x" * 1048577})
        document = self.enroll(edit)
        self.assert_fails(FIT, "over text_bytes 1048576")
        document["studies"]["vapor"]["current"]["artifacts"]["fit"] = {"path": FIT, "allow_large": True}
        self.inventory(document)
        self.assertEqual("", self.messages(staged=True))

    def test_not_a_repository_cannot_run(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, "-S", str(SCRIPT), "validate", "--repo", directory],
                                    capture_output=True, text=True, check=False,
                                    env={**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(directory).parent)})
        self.assertEqual(2, result.returncode, result.stdout)

    def test_nested_project_scopes_checks_without_leaking_siblings(self):
        nested = self.root / "nested"
        self.write({
            "other/.snakemake/log": "noise\n",
            "nested/analyses/fit/results/fit.csv": TABLE,
            "nested/analyses/fit/scripts/fit.py": "print('fit')\n",
        })
        self.git("add", "-A", "-f")
        document = {"schema": 1, "studies": {"fit": {
            "root": "analyses/fit",
            "current": {"intended_use": "Report fit", "review": "PR 9",
                        "artifacts": {"fit": "analyses/fit/results/fit.csv"}, "fingerprint": "pending"},
        }}}
        self.write({"nested/analyses/authority.json": json.dumps(document, indent=2)})
        self.git("add", "-A", "-f")
        document["studies"]["fit"]["current"]["fingerprint"] = authority.compute_fingerprint(
            nested, "fit", staged=True, project=nested)
        self.write({"nested/analyses/authority.json": json.dumps(document, indent=2)})
        self.commit()

        report = authority.validate_repository(nested, project=nested)
        self.assertEqual((True, True, []), (report["ok"], report["enrolled"], report["findings"]))
        resolved = authority.resolve_artifact(nested, "fit", "fit", project=nested)
        self.assertEqual((nested / "analyses/fit/results/fit.csv").resolve(),
                         Path(resolved["absolute_path"]).resolve())

        self.stage({"nested/analyses/fit/results/option_2.csv": "x\n"})
        staged = authority.validate_repository(nested, staged=True, project=nested)
        self.assertFalse(staged["ok"])
        self.assertEqual(["analyses/fit/results/option_2.csv"], [item["path"] for item in staged["findings"]])


if __name__ == "__main__":
    unittest.main()
