import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "plugin/kit/check_prose.py"
# The fixture keeps the legacy docs/scientific/ records directory, so these tests also cover that fallback.
FIXTURE = ROOT / "tests/fixtures/prose"

DEFECTS = [
    ("main.tex:7", "abstract length: 47 words (limit 35)"),
    ("main.tex:8", "certainty words: verified, all"),
    ("main.tex:9", "abstract roundoff: '2e-8'"),
    ("fragments/results.tex:12", "paragraph density: 7 values in 22 words"),
    ("fragments/results.tex:16", "paragraph length: 158 words (limit 150)"),
    ("fragments/results.tex:16", "long sentence: 62 words (limit 60)"),
    ("fragments/results.tex:29", "table cell length: 16 words (limit 12)"),
    ("fragments/results.tex:34", "table note length: 62 words (limit 60)"),
    ("fragments/results.tex:41", "caption length: 64 words (limit 60)"),
    ("fragments/results.tex:44", "caveat ending"),
    ("fragments/results.tex:44", "repeated clause in 3 files"),
    ("fragments/results.tex:47", "non-result wording 'did not converge'"),
    ("fragments/conclusions.tex:2", "repeated clause in 3 files"),
    ("fragments/conclusions.tex:3", "caveat ending"),
    ("extra.tex:3", "caveat ending"),
    ("extra.tex:3", "repeated clause in 3 files"),
]


class ManuscriptProseTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory) / "paper"
        shutil.copytree(FIXTURE, self.root)

    def run_checker(self, *options, paths=("extra.tex", "main.tex"), status=0):
        result = subprocess.run(
            [sys.executable, str(CHECKER), "--root", str(self.root), *options, *paths],
            cwd=self.root, text=True, capture_output=True,
        )
        self.assertEqual(status, result.returncode, result.stdout + result.stderr)
        return result.stdout

    def test_defective_and_corrected_manuscript(self):
        original = self.run_checker()
        warnings = [line for line in original.splitlines() if ": warning:" in line]
        self.assertEqual(len(DEFECTS), len(warnings), original)
        for line, (location, message) in zip(warnings, DEFECTS):
            self.assertIn(f"{location}: warning: {message}", line)
        self.assertEqual(1, original.count("external editorial approval requires inspection"))
        self.assertIn("Summary: 16 advisories (main 14, supplement 2), 0 terminology violations, 1 scan notice.", original)
        self.assertIn("Files: main.tex 3, fragments/results.tex 9, fragments/conclusions.tex 2, extra.tex 2.", original)
        for hidden in ("A1", "F2", "A3", "F4", "F6", "F7", "F8", "F9", "schema", "contract", "5e-8", "Li/Na/TBAC"):
            self.assertNotIn(hidden, original)
        self.assertNotIn("fragments/values.tex:", original)

        main = self.root / "main.tex"
        text = main.read_text()
        start, end = text.index(r"\begin{abstract}"), text.index(r"\end{abstract}")
        main.write_text(text[:start] + "\\begin{abstract}\nDoes coating a membrane increase water uptake at steady flow?\n"
                        "Tests with treated and untreated membranes showed higher uptake after coating.\n" + text[end:])
        results = self.root / "fragments/results.tex"
        preface = results.read_text().split(r"\end{tikzpicture}", 1)[0] + "\\end{tikzpicture}\n"
        results.write_text(preface + r"""
The coating increased uptake after the membrane reached steady flow.
\begin{table}
\begin{tabular}{ll}
Sample & Uptake \\
Coated & Higher than the reference \\
\end{tabular}
\begin{tablenotes}
\item[a] Both samples used the same inlet conditions.
\end{tablenotes}
\end{table}
\captionof{figure}{Uptake increased on the coated membrane at steady flow.}
""")
        (self.root / "fragments/conclusions.tex").write_text("Coating increased membrane uptake at steady flow.\n")
        (self.root / "extra.tex").write_text("\\section{Additional conditions}\nThe inlet pressure stayed fixed.\n")
        corrected = self.run_checker()
        self.assertEqual(0, corrected.count(": warning:"), corrected)
        self.assertIn("abstract opener: Does coating a membrane increase water uptake at steady flow?", corrected)
        self.assertIn("Summary: 0 advisories (main 0, supplement 0), 0 terminology violations, 1 scan notice.", corrected)

    def test_abstract_opener_is_printed_without_an_advisory(self):
        sentence = "Two independent instruments measured the concentration."
        (self.root / "paper.tex").write_text(f"\\begin{{abstract}}\n{sentence}\n\\end{{abstract}}\n")
        output = self.run_checker(paths=("paper.tex",))
        self.assertIn(f"abstract opener: {sentence}", output)
        with self.subTest(check="certainty"):
            self.assertNotIn("certainty words", output)
        with self.subTest(check="advisory counts"):
            kinds = json.loads(self.run_checker("--summary-json", paths=("paper.tex",)))["kinds"]
            self.assertNotIn("abstract-opener", kinds)
            self.assertIn("Summary: 0 advisories (main 0, supplement 0)", output)
            self.assertIn("Kinds: none. Files: none.", output)

    def test_paragraph_with_one_measurement_is_not_numerically_dense(self):
        (self.root / "paper.tex").write_text("The mean temperature was 300 K.\n")
        output = self.run_checker(paths=("paper.tex",))
        self.assertNotIn("paragraph density", output)
        self.assertIn("Summary: 0 advisories", output)

    def test_writing_tells_respect_literal_and_scientific_usage(self):
        (self.root / "paper.md").write_text(
            "Certainly! Moreover, the coating could possibly fail.\n"
            "The comparison not only reduced scatter but also lowered the mean.\n"
            'The authors wrote "Certainly!" in the margin.\n'
            "The example contains `could possibly` and ``Here is a revised version``.\n"
            "Landscape ecology uses a significant wave height threshold.\n"
            "The treated group had significantly lower uptake (Mann–Whitney, p = 0.003).\n"
            "The uptake was significantly higher.\n"
            "The landscape index tracks vegetation. We measured the cutting-edge radius.\n"
            "The test recorded a paradigm shift.\n"
            "Here is a revised version: uptake fell.\n"
            "The median was not only lower\n"
            "but also less variable.\n"
            "The label was\n"
            "Additionally Treated throughout.\n"
            "There was a significant increase in uptake. The paired t-test gave p = 0.004.\n"
            "A paired permutation test showed a significant difference.\n"
            "At pressure p = 1 bar we observed a significant increase in yield.\n"
        )
        (self.root / "paper.tex").write_text(
            "The result sheds light on the mechanism.\n"
            r"Use \texttt{could possibly} to quote ``Certainly!''." "\n"
        )
        (self.root / "GLOSSARY.md").write_text(
            "## Language\n\n**Paradigm shift**: A benchmark outcome label.\nSource: Benchmark manual.\n"
        )
        paths = ("paper.md", "paper.tex")
        output = self.run_checker(paths=paths)
        for location, tell in (
            ("paper.md:1", "Certainly!"),
            ("paper.md:1", "Moreover"),
            ("paper.md:1", "could possibly"),
            ("paper.md:2", "not only reduced scatter but also"),
            ("paper.md:7", "significantly higher"),
            ("paper.md:10", "Here is a revised version"),
            ("paper.md:11", "not only lower but also"),
            ("paper.md:17", "significant increase"),
            ("paper.tex:1", "sheds light on"),
        ):
            self.assertIn(f"{location}: warning: writing tell {tell!r}", output)
        kinds = json.loads(self.run_checker("--summary-json", paths=paths))["kinds"]
        self.assertEqual(9, kinds.get("writing-tell"), output)

    def test_print_form_in_standalone_printing_commands(self):
        (self.root / "paper.tex").write_text(
            "\\section{Threshold at 1e-3}\n\\caption{Pressure at 2e-3}\n\\footnote{Calibration at 3e-3}\n"
        )
        output = self.run_checker(paths=("paper.tex",))
        for line in range(1, 4):
            self.assertIn(f"paper.tex:{line}: warning: print form '{line}e-3'", output)

    def test_paragraph_density_takes_precedence_over_sentence_density(self):
        dense = "The samples retained 1, 2,\n3, 4, and 5 grams.\n"
        background = (
            "The treated and reference membranes reached steady uptake under humid air.\n"
            "The measurements agreed within the calibration uncertainty at the outlet.\n"
        ) * 9
        for suffix, heading in (("tex", r"\section{Results}"), ("qmd", "# Results")):
            with self.subTest(suffix=suffix):
                name = f"paper.{suffix}"
                (self.root / name).write_text(heading + "\n" + dense.replace("and 5", "5, 6, and 7")
                                              + "\n" + background + dense)
                output = self.run_checker(paths=(name,))
                warnings = [line for line in output.splitlines() if "density:" in line]
                self.assertEqual(2, len(warnings), output)
                self.assertIn(f"{name}:2: warning: paragraph density:", warnings[0])
                self.assertIn(f"{name}:23: warning: numeric density:", warnings[1])

    def test_abstract_default_limit_and_unqualified_roundoff(self):
        (self.root / "paper.tex").write_text(
            "\\begin{abstract}\n" + "We measured uptake in coated membrane samples. " * 36
            + "\nThe value was $3 \\times 10^{-8}$.\n\\end{abstract}\n"
        )
        output = self.run_checker(paths=("paper.tex",))
        self.assertIn("abstract length: 255 words (limit 250)", output)
        self.assertIn("abstract roundoff: '3 × 10^ -8'", output)
        self.assertNotIn("roundoff-scale numerical detail", output)

    def test_since_keeps_changed_lines_and_full_manuscript_context(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "Fixture")
        self.assertIn("Summary: 0 advisories", self.run_checker("--since", "HEAD"))
        article = self.root / "main.tex"
        article.write_text(article.read_text().replace("The experiment verified", "The experiment confirmed"))
        git("add", "main.tex")
        results = self.root / "fragments/results.tex"
        results.write_text(results.read_text().replace("high humidity calculation did not converge",
                                                       "high humidity calculation remains provisional"))
        conclusions = self.root / "fragments/conclusions.tex"
        conclusions.write_text(conclusions.read_text().replace("However, the effect", "In contrast, the effect"))
        (self.root / "new.tex").write_text("The result is not established.\n")
        output = self.run_checker("--since", "HEAD", paths=("extra.tex", "main.tex", "new.tex"))
        self.assertIn("main.tex:8: warning: certainty words: confirmed", output)
        self.assertIn("fragments/results.tex:47: warning: non-result wording 'provisional'", output)
        self.assertIn("fragments/conclusions.tex:2: warning: repeated clause in 3 files", output)
        self.assertIn("new.tex:1: warning: non-result wording 'not established'", output)
        self.assertNotIn("fragments/results.tex:44:", output)
        self.assertNotIn("extra.tex:", output)
        self.assertIn("Summary: 5 advisories", output)
        self.assertIn("configuration error:", self.run_checker("--since", "unknown-revision", status=2))

    def test_numerical_approval_requires_authority(self):
        style = self.root / "docs/scientific/writing/STYLE.md"
        style.write_text(style.read_text().replace("Example owner decision", ""))
        output = self.run_checker()
        self.assertIn("roundoff-scale numerical detail '5e-8'", output)
        self.assertEqual(1, output.count("malformed numerical-value approval"))

    def test_non_result_wording(self):
        for term in ("did not converge", "not established", "unconverged", "cause unknown", "provisional"):
            with self.subTest(term=term):
                (self.root / "paper.tex").write_text(f"Calculation status: {term}.\n")
                self.assertIn(f"non-result wording {term!r}", self.run_checker(paths=("paper.tex",)))

    def test_declarations_keep_existing_terminology_exit_contract(self):
        output = self.run_checker()
        self.assertIn("0 terminology violations", output)
        paper = self.root / "main.tex"
        paper.write_text(paper.read_text().replace(r"\section{Results}", r"\section{Results}" + "\nThe contract changed."))
        output = self.run_checker(status=1)
        self.assertEqual(1, output.count("avoid 'contract'"))
        self.assertIn("1 terminology violation", output)

    def test_claims_flag_is_opt_in_advisory_for_unanchored_long_paragraphs(self):
        base_sentence = (
            "The reactive membrane transport mechanism couples boundary-layer diffusion with "
            "surface sorption across polymer channels during steady operation. "
        )
        unanchored = base_sentence * 3  # ~48 words, zero numbers/citations/refs
        short_para = base_sentence  # ~16 words, < 40 words
        with_number = base_sentence * 2 + "The operating temperature remained fixed at 313 K throughout the test."
        with_tex_cite = base_sentence * 2 + r"This thermodynamic coupling matches earlier measurements \cite{smith2020}."
        with_tex_ref = base_sentence * 2 + r"The conservation balance follows directly from Eq.~\eqref{eq:mass}."
        with_md_cite = base_sentence * 2 + "This thermodynamic coupling matches earlier measurements [@smith2020]."
        with_num_cite = base_sentence * 2 + "This thermodynamic coupling matches earlier measurements [1]."
        with_md_ref = base_sentence * 2 + "The full sensitivity comparison appears in Table 2 and @fig-flux."

        (self.root / "claims.tex").write_text(
            "\\section{Discussion}\n\n"
            + unanchored + "\n\n"
            + short_para + "\n\n"
            + with_number + "\n\n"
            + with_tex_cite + "\n\n"
            + with_tex_ref + "\n",
            encoding="utf-8",
        )
        (self.root / "claims.md").write_text(
            "# Discussion\n\n"
            + unanchored + "\n\n"
            + short_para + "\n\n"
            + with_md_cite + "\n\n"
            + with_num_cite + "\n\n"
            + with_md_ref + "\n",
            encoding="utf-8",
        )

        # Opt-in: default invocation emits zero unanchored-claim warnings.
        default_out = self.run_checker(paths=("claims.tex", "claims.md"), status=0)
        self.assertNotIn("unanchored prose paragraph", default_out)

        # Enabled: emits advisories only for the two unanchored >=40-word paragraphs and still exits 0.
        claims_out = self.run_checker("--claims", paths=("claims.tex", "claims.md"), status=0)
        warnings = [line for line in claims_out.splitlines() if "unanchored prose paragraph" in line]
        self.assertEqual(2, len(warnings), claims_out)
        self.assertTrue(any("claims.tex:" in line for line in warnings))
        self.assertTrue(any("claims.md:" in line for line in warnings))
        kinds = json.loads(self.run_checker("--claims", "--summary-json", paths=("claims.tex", "claims.md")))["kinds"]
        self.assertEqual(2, kinds.get("unanchored-claim"))

    def health(self, output):
        """Return the leading Editorial Health Summary as {group: detail}, or {} when it is absent."""
        lines = output.splitlines()
        if not lines[0].startswith("Editorial Health Summary"):
            self.assertNotIn("Editorial Health Summary", output)
            return {}
        groups = {}
        for line in lines[1:]:
            if not line.startswith("- "):
                break
            title, _, detail = line[2:].partition(": ")
            groups[title] = detail
        return groups

    def kinds(self, *options, paths=("paper.tex",)):
        return json.loads(self.run_checker(*options, "--summary-json", paths=paths))["kinds"]

    def test_repeated_qualifiers_are_grouped_across_sections(self):
        text = r"""\begin{abstract}
The coating doubled the uptake in the versions examined.
\end{abstract}
\section{Results}
The coated membrane responded faster in the
versions examined, and the profile stayed smooth.
The sensitivity holds on a regular branch.
\section{Discussion}
The calculation converged on the regular branch.
The estimate may depend on the solver build, as expected.
\section{Conclusions}
Coating raised uptake in the versions examined.
Each solution lies on a regular branch.
"""
        (self.root / "paper.tex").write_text(text)
        output = self.run_checker(paths=("paper.tex",))
        self.assertEqual(6, output.count("warning: repeated qualifier"), output)
        for line in (2, 5, 12):
            self.assertIn(f"paper.tex:{line}: warning: repeated qualifier 'in the versions examined': 3 uses in 3 sections", output)
        self.assertEqual("2 ('in the versions examined' ×3 in 3 sections; 'on a regular branch' ×3 in 3 sections)",
                         self.health(output)["Repeated qualifiers"])
        # Two uses, or any number in one section, are not an echo.
        (self.root / "paper.tex").write_text(text.replace("uptake in the versions examined.\n\\end", "uptake.\n\\end"))
        self.assertNotIn("'in the versions examined'", self.run_checker(paths=("paper.tex",)))
        (self.root / "paper.tex").write_text("\\section{Scope}\n" + "The bound holds in the versions examined.\n" * 3)
        self.assertNotIn("repeated qualifier", self.run_checker(paths=("paper.tex",)))

    def test_repeated_qualifiers_join_chapters_but_not_the_supplement(self):
        for name in ("one.tex", "two.tex", "supplement.tex"):
            (self.root / name).write_text(f"\\section{{Part {name[:3]}}}\nThe rate holds under the conditions tested.\n")
        paths = ("one.tex", "two.tex", "supplement.tex")
        self.assertNotIn("repeated-qualifier", self.kinds(paths=paths))
        (self.root / "three.tex").write_text("\\section{Third}\nThe yield holds under the conditions tested.\n")
        self.assertEqual(3, self.kinds(paths=(*paths, "three.tex"))["repeated-qualifier"])

    def test_health_summary_breaks_down_endings_and_unanchored_paragraphs_by_section(self):
        unanchored = ("The transport mechanism couples boundary diffusion with surface sorption across polymer "
                      "channels during steady operation. ") * 4
        tex = (f"\\begin{{abstract}}\nUptake rose. The gain may vary.\n\\end{{abstract}}\n"
               f"\\section{{Results}}\n{unanchored}\n\n{unanchored}\n\nUptake could fall.\n"
               "\\begin{figure}\\caption{Uptake rose, except at the inlet.}\\end{figure}\n"
               "\\section{Discussion}\nUptake rose with humidity.\n"
               f"\\section{{Conclusions}}\n{unanchored}\n\nThe gain might shrink.\n"
               "\\section{Declaration of competing interest}\nThe interests could only be financial.\n")
        markdown = (f"# Abstract\n\nUptake rose. The gain may vary.\n\n# Results\n\n{unanchored}\n\n{unanchored}\n\n"
                    f"Uptake could fall.\n\n# Discussion\n\nUptake rose with humidity.\n\n# Conclusions\n\n"
                    f"{unanchored}\n\nThe gain might shrink.\n")
        for name, text, count, caption in (("paper.tex", tex, 4, "Results caption 1"), ("paper.md", markdown, 3, None)):
            with self.subTest(source=name):
                (self.root / name).write_text(text)
                health = self.health(self.run_checker("--claims", paths=(name,)))
                endings = health["Caveat endings"]
                # The abstract and Conclusions come first because they carry the headline.
                self.assertTrue(endings.startswith(f"{count} (Abstract closing 1; Conclusions closing 1; "), endings)
                self.assertIn("Results closing 1", endings)
                self.assertNotIn("Discussion", endings)
                self.assertNotIn("Declaration", endings)
                if caption:
                    self.assertIn(caption, endings)
                self.assertEqual("3 (Conclusions 1; Results 2)", health["Unanchored paragraphs"])
                self.assertNotIn("Unanchored paragraphs", self.health(self.run_checker(paths=(name,))))

    def test_internal_residue_flags_slugs_meta_commentary_and_hand_set_formulas(self):
        cases = {
            "Packet packet-07-flash gave the fastest solve.": ("internal-slug", "packet-07-flash"),
            r"The column used flash\_bench\_v2 inputs.": ("internal-slug", "flash_bench_v2"),
            "Results for column-benchmark-20 follow.": ("internal-slug", "column-benchmark-20"),
            "The reactive-flash-packet inputs follow.": ("internal-slug", "reactive-flash-packet"),
            "To be fully transparent, the solver failed once.": ("meta-commentary", "To be fully transparent,"),
            "We added this table in response to a referee.": ("meta-commentary", "in response to a referee"),
            "This check was retained from a previous\nreview round.": ("meta-commentary", "review round"),
            "Candidates are ranked by $1 + 0.45n + 0.15p$.": ("heuristic-formula", "1 + 0.45n + 0.15p"),
            r"The trial fraction is proportional to $1+0.45\,i+0.15\,p$.": ("heuristic-formula", "0.45"),
        }
        for text, (kind, value) in cases.items():
            with self.subTest(text=text):
                (self.root / "paper.tex").write_text(text + "\n")
                self.assertEqual({kind: 1}, self.kinds())
                output = self.run_checker(paths=("paper.tex",))
                self.assertIn("paper.tex:1: warning:", output)
                self.assertIn(value, self.health(output)["Internal residue"])

    def test_approved_slug_is_exempt(self):
        (self.root / "main.md").write_text("The case-012-hot run follows.\n")
        self.assertEqual({"internal-slug": 1}, self.kinds(paths=("main.md",)))
        style = self.root / "docs/scientific/writing/STYLE.md"
        style.write_text("## Paper\nSources: main.md\n| Scope | Standing owner decision | Authority |\n| --- | --- | --- |\n"
                         "| main.md | Approved scientific labels: `case-012-hot` | Owner, dated |\n")
        self.assertEqual({}, self.kinds(paths=("main.md",)))

    def test_supplement_table_dump_counts_numeric_rows_in_supplements_only(self):
        def table(rows, caption, body=r"{i} & {i}.25 & \num{{1.5e-3}} \\"):
            lines = "\n".join(body.format(i=i) for i in range(1, rows + 1))
            return ("\\section{Tables}\n\\begin{table}\n\\caption{" + caption + "}\n\\begin{tabular}{rrr}\n"
                    "Run & Value & Error \\\\\n\\midrule\n" + lines + "\n\\end{tabular}\n\\end{table}\n")

        words = r"Species {i} & hydrogen bonding donor & see the model section \\"
        for name, text, rows in (
            ("supplement.tex", table(40, "Flash grid."), 40),
            ("supplement.tex", table(20, "Stencil error in ulps."), 20),
            ("supplement.tex", table(39, "Flash grid."), None),
            ("supplement.tex", table(19, "Stencil error in ulps."), None),
            ("supplement.tex", table(60, "Species roles.", words), None),
            ("paper.tex", table(60, "Flash grid."), None),
        ):
            with self.subTest(name=name, rows=rows, caption=text[40:80]):
                (self.root / name).write_text(text)
                output = self.run_checker(paths=(name,))
                if rows is None:
                    self.assertNotIn("table dump", output)
                else:
                    self.assertIn(f"{name}:2: warning: supplement table dump: {rows} rows", output)
                    self.assertIn("scientific-writing.md#supplement", output)
                    self.assertEqual(f"1 ({name}:2 ({rows} rows))", self.health(output)["Supplement table dumps"])

    def test_clean_scientific_prose_has_no_health_signals(self):
        body = r"""\begin{abstract}
A cubic equation of state predicts the vapor--liquid equilibrium of the binary mixture.
\end{abstract}
\section{Methods}
The equation of state gives the residual Helmholtz energy at constant temperature and pressure.
Regular solution theory describes 1-butyl-3-methylimidazolium salts, 2-methyl-2-propanol, and n-hexane.
The density follows $\rho = 0.95 + 0.12x + 0.03y$, where $x$ and $y$ are mass fractions \cite{bench-2024-01}.
Solvents are scored by $s = 0.6a + 0.4b$, where $a$ is the capacity and $b$ is the selectivity.
Equation~\eqref{eq:case-01-balance} closes the balance in the liquid phase.
\begin{equation}\label{eq:packet-07}
r = 1 + 0.45i + 0.15j
\end{equation}
\section{Results}
The model was evaluated at constant temperature and pressure in the liquid phase.
PC-SAFT and the cubic equation of state agree for the base-case column and a bench-scale absorber (Figure~\ref{fig:run-01}).
The case-by-case comparison covers run-of-river flow, a two-phase region, and three-phase equilibrium.
The membrane had to be transparent, and samples in the column were tested twice.
\section{Discussion}
The equation of state holds at constant temperature and pressure in the liquid phase.
Wave propagation uses a packet-switched logger during the benchmark, as \citet{case-003} measured.
\section{Conclusions}
The equation of state predicts the mixture at constant temperature and pressure in the liquid phase.
"""
        (self.root / "paper.tex").write_text(body)
        output = self.run_checker("--claims", paths=("paper.tex",))
        self.assertEqual({}, self.health(output))
        self.assertIn("Summary: 0 advisories", output)

    def test_new_advisories_never_fail_the_check_or_enter_violations(self):
        sys.path.insert(0, str(CHECKER.parent))
        from check_prose import identifier_warnings, violations
        paper = self.root / "paper.md"
        paper.write_text("# One\n\nThe case-012-hot bound holds in the cases examined.\n\n# Two\n\nIt holds in the cases examined.\n\n"
                         "# Three\n\nTo be honest, it holds in the cases examined.\n")
        self.assertEqual({"internal-slug": 1, "meta-commentary": 1, "repeated-qualifier": 3}, self.kinds(paths=("paper.md",)))
        self.assertEqual([], violations([paper], root=self.root))
        self.assertTrue(any("internal slug" in line for line in identifier_warnings([paper], root=self.root)))

    def test_distinct_limits_are_not_one_repeated_qualifier(self):
        groups = {
            "objects": ["We make no claim about electrolytes.", "We make no claim about polymers.", "We make no claim about solids."],
            "list tails": ["We make no claim for water, ethanol.", "We make no claim for water, acetone.", "We make no claim for water, hexane."],
            "quantifiers": ["It holds in all versions examined.", "It holds in some versions examined.", "It holds in most versions examined."],
            "quantifier or none": ["It holds in every version examined.", "It holds in any version examined.", "It holds in the version examined."],
            "polarity": ["It holds in the cases tested.", "It holds only in the cases tested.", "It fails, but not in the cases tested."],
            "scope nouns": ["It holds over the tested mass fraction range.", "It holds over the tested mass flow range.", "It holds over the tested mass range."],
            "scope objects": ["It holds in the tested range for methane.", "It holds in the tested range for ethane.",
                              "It holds in the tested range for propane."],
            "negated clauses": ["The bound holds on a regular branch.", "The bound does not hold on a regular branch.",
                                "The bound does not, however, hold on a regular branch."],
            "hedge subjects": ["The density should be interpreted with caution.", "The viscosity should be interpreted with caution.",
                               "The enthalpy should be interpreted with caution."],
            "hedge details": ["The fit may fail at high pressure (above 5 MPa).", "The fit may fail at high pressure (above 10 MPa).",
                              "The fit may fail at high pressure (above 20 MPa)."],
        }
        for name, sentences in groups.items():
            with self.subTest(distinct=name):
                (self.root / "paper.tex").write_text("".join(f"\\section{{Part}}\n{text}\n" for text in sentences))
                self.assertNotIn("repeated-qualifier", self.kinds())
            with self.subTest(repeated=name):
                (self.root / "paper.tex").write_text(f"\\section{{Part}}\n{sentences[0]}\n" * 3)
                self.assertEqual(3, self.kinds().get("repeated-qualifier"))

    def test_hand_set_formula_respects_earlier_definitions(self):
        formula = "Solvents are ranked by $0.6n + 0.4p$.\n"
        indexed = "The trial fraction is proportional to $1 + 0.45i + 0.15p$.\n"
        for text in (
            "The capacity $n$ and the selectivity $p$ are dimensionless.\n\\section{Ranking}\n" + formula,
            "Here, $n$ and $p$ denote the capacity and selectivity.\n\n" + formula,
            "\\begin{tabular}{ll}\n$n$ & Capacity \\\\\n$p$ & Selectivity \\\\\n\\end{tabular}\n\n" + formula,
            "The index $p$ counts phases, and the $i$th species is a solute.\n\\section{Start}\n" + indexed,
        ):
            with self.subTest(defined=text):
                (self.root / "paper.tex").write_text(text)
                self.assertNotIn("heuristic-formula", self.kinds())
        for text in (formula, indexed, "The capacity $n$ is dimensionless.\n\n" + formula,
                     "Option $n$ is slower, and section $p$ compares the solvents with option $n$.\n\n" + formula,
                     "Here we report $n$ and $p$ in the supplement.\n\n" + formula,
                     "We chose capacity $n$ over price $p$.\n\n" + formula):
            with self.subTest(undefined=text):
                (self.root / "paper.tex").write_text(text)
                self.assertEqual(1, self.kinds().get("heuristic-formula"))
        (self.root / "paper.tex").write_text("The capacity $n$ is dimensionless.\n\n" + formula)
        self.assertIn("no definition found for p:", self.run_checker(paths=("paper.tex",)))
        pair = "Solvents are ranked by $0.6a + 0.4b$.\n"
        for definition in ("We use the weights $a$ and $b$.", "$a$ and $b$ denote capacity and selectivity.",
                           "The capacity $a$ and the selectivity $b$ are dimensionless.", "Let $a$ and $b$ be the two properties."):
            with self.subTest(defined=definition):
                (self.root / "paper.tex").write_text(definition + "\n\n" + pair)
                self.assertNotIn("heuristic-formula", self.kinds())
        (self.root / "paper.tex").write_text("We tested a solvent with a column, where a pump is used.\n\n" + pair)
        self.assertIn("no definition found for a, b:", self.run_checker(paths=("paper.tex",)))

    def test_negation_in_another_clause_keeps_a_qualifier_echo(self):
        (self.root / "paper.tex").write_text("".join(f"\\section{{Part}}\n{text}\n" for text in (
            "The bound holds on a regular branch.", "The search does not stop, and the bound holds on a regular branch.",
            "The rate did not change but the bound holds on a regular branch.")))
        self.assertEqual(3, self.kinds().get("repeated-qualifier"))

    def test_administrative_back_matter_is_not_a_scientific_closing(self):
        conclusion = "\\section{Conclusions}\nUptake rose with humidity.\n"
        note = "The work was possible only with support that may continue."
        titles = ("Funding", "Funding sources", "Acknowledgments", "Acknowledgements", "Acknowledgments and funding", "Competing Interests",
                  "Conflicts of interest", "Declaration of competing interest", "Author Contributions", "CRediT authorship contribution statement",
                  "Data Availability", "Data and code availability", "Availability of data and materials", "Disclaimer")
        blocks = [f"\\section*{{{title}}}\n{note}\n" for title in titles] + [
            f"\\begin{{acknowledgments}}\n{note}\n\\end{{acknowledgments}}\n", f"\\funding{{{note}}}\n",
            f"\\dataavailability{{{note}}}\n", f"\n\\textbf{{Funding.}} {note}\n"]
        for block in blocks:
            with self.subTest(block=block):
                (self.root / "paper.tex").write_text(conclusion + block)
                self.assertNotIn("caveat-ending", self.kinds())
                # The Conclusions still count when back matter follows them.
                (self.root / "paper.tex").write_text(conclusion.replace("rose", "could rise") + block)
                self.assertEqual("1 (Conclusions closing 1)", self.health(self.run_checker(paths=("paper.tex",)))["Caveat endings"])
        (self.root / "paper.md").write_text(f"# Conclusions\n\nUptake rose.\n\n# Acknowledgments {{.unnumbered}}\n\n{note}\n\n**Funding:** {note}\n")
        self.assertNotIn("caveat-ending", self.kinds(paths=("paper.md",)))
        for label in (r"\textbf{Acknowledgments.}", r"\textbf{Funding:}"):
            with self.subTest(run_in=label):
                tail = f"\n{label} {note}\n\nThe authors could rely only on shared equipment.\n"
                (self.root / "paper.tex").write_text(conclusion + tail)
                self.assertNotIn("caveat-ending", self.kinds())
                (self.root / "paper.tex").write_text(conclusion.replace("rose", "could rise") + tail + "\\section{Appendix}\nThe rate may fall.\n")
                self.assertEqual("2 (Conclusions closing 1; Appendix closing 1)",
                                 self.health(self.run_checker(paths=("paper.tex",)))["Caveat endings"])
        for title in ("Public funding and capture cost", "Availability of waste heat", "Contributions to the pressure"):
            with self.subTest(scientific=title):
                (self.root / "paper.tex").write_text(f"\\section{{{title}}}\nThe cost could fall.\n")
                self.assertEqual(1, self.kinds().get("caveat-ending"))

    def test_supplement_table_dump_follows_included_rows(self):
        project = self.root / "project"
        (project / "tables").mkdir(parents=True)
        rows = "\n".join(rf"{i} & {i}.25 & \num{{1.5e-3}} \\" for i in range(1, 42)) + "\n"
        (project / "tables/rows.tex").write_text(rows)
        supplement = project / "supplement.tex"

        def write(body):
            supplement.write_text("\\section{Tables}\n\\begin{table}\n\\caption{Stencil verification.}\n" + body + "\n\\end{table}\n")

        def dumps():
            output = self.run_checker("--root", str(project), paths=("project/supplement.tex",))
            return [line for line in output.splitlines() if "warning: supplement table dump" in line]

        write("\\begin{tabular}{rrr}\nRun & Value & Error \\\\\n\\input{tables/rows}\n\\end{tabular}")
        self.assertEqual(1, len(dumps()))
        self.assertIn("project/supplement.tex:2: warning: supplement table dump: 41 rows of verification output", dumps()[0])
        # A fragment holding the whole tabular is counted once, at the table that prints it.
        (project / "tables/whole.tex").write_text("\\begin{tabular}{rrr}\n\\input{tables/rows}\n\\end{tabular}\n")
        write("\\input{tables/whole}")
        self.assertEqual(1, len(dumps()))
        self.assertIn("project/supplement.tex:2:", dumps()[0])
        # Cycles end, and missing files or files outside the project add no rows.
        (project / "tables/rows.tex").write_text(rows + "\\input{tables/rows}\n")
        self.assertIn("41 rows", dumps()[0])
        (self.root / "outside.tex").write_text(rows)
        for target in ("tables/missing", "../outside"):
            with self.subTest(target=target):
                write(f"\\begin{{tabular}}{{rrr}}\n\\input{{{target}}}\n\\end{{tabular}}")
                self.assertEqual([], dumps())
        # A complete table outside the project is not scanned on its own either.
        whole = "\\begin{table}\n\\begin{tabular}{rrr}\n" + rows + "\\end{tabular}\n\\end{table}\n"
        for target, count in (("../outside", 0), ("tables/inside", 1)):
            with self.subTest(complete=target):
                (project / f"{target}.tex").write_text(whole)
                supplement.write_text(f"\\section{{Tables}}\n\\input{{{target}}}\n")
                self.assertEqual(count, len(dumps()))

    def test_documented_commands_are_not_internal_slugs(self):
        commands = {
            "paper.tex": [r"Use \texttt{bench-run-v2} to repeat the timing.", r"Use \verb|bench-run-v2 --all| to repeat it.",
                          r"Use \lstinline{bench-run-v2} here.", "\\newcommand{\\tool}{\\texttt{bench-run-v2}}\nUse \\tool{} here.",
                          "The bench-run-v2 command repeats the timing.", "Run bench-run-v2 --help first.",
                          "Type bench-run-v2 --help first."],
            "paper.md": ["Use `bench-run-v2` to repeat the timing.", "Use ``bench-run-v2 --all`` here.", "Use `uv run\nbench-run-v2` here.",
                         "Use <code>bench-run-v2</code> here.", "Invoke the script bench-run-v2 first.", "Run bench-run-v2 --help first.",
                         "Use ```bench-run-v2``` here.", "```bench-run-v2``` repeats the timing.",
                         "```\nbench-run-v2\n\nmore\n```"],
        }
        for name, texts in commands.items():
            for text in texts:
                with self.subTest(text=text):
                    (self.root / name).write_text(text + "\n")
                    self.assertNotIn("internal-slug", self.kinds(paths=(name,)))
                    (self.root / name).write_text(text + "\n\nThe bench-run-v2 column converged.\n")
                    self.assertEqual(1, self.kinds(paths=(name,)).get("internal-slug"))
        for prose in ("The uptake in run packet-07-flash rose.\n", "After run packet-07-flash, the fit held.\n"):
            with self.subTest(prose=prose):
                (self.root / "paper.md").write_text(prose)
                self.assertEqual(1, self.kinds(paths=("paper.md",)).get("internal-slug"))

    def tells(self, text, name="paper.md"):
        (self.root / name).write_text(text + "\n")
        output = self.run_checker(paths=(name,))
        return re.findall(r"writing tell '([^']+)'", output)

    def test_decorative_verbs_are_flagged_in_every_inflection(self):
        cases = {
            "The design unlocks savings.": ["unlocks"],
            "Savings unlocked by the new flowsheet follow.": ["unlocked"],
            "Unlocking the potential of the column matters.": ["Unlocking"],
            "We unlock capacity.": ["unlock"],
            "Valve timing unlocks savings at the gate.": ["unlocks"],
            "The model harnesses the data and harnessed it before, harnessing more.": ["harnesses", "harnessed", "harnessing"],
            "We harness the power of the data.": ["harness"],
            "The workflow harnesses simulation data.": ["harnesses"],
            "The solver empowers users and empowered them, empowering teams.": ["empowers", "empowered", "empowering"],
            "We leverage prior runs and leveraged them, to leverage more, leveraging it.": ["We leverage", "leveraged", "to leverage", "leveraging"],
            "It can leverage the existing data.": ["can leverage"],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(expected, self.tells(text))

    def test_harness_verb_is_flagged_after_a_singular_determiner(self):
        self.assertEqual(["harnesses"], self.tells("A tool that harnesses simulation data."))
        self.assertEqual(["harnessing"], self.tells("The team is harnessing simulation data."))

    def test_literal_harness_leverage_and_unlock_stay_clean(self):
        for text in ("The test harness runs the suite.", "The wiring harness connects the sensors.",
                     "High leverage points dominate the fit.", "The leverage statistic is 0.3 for the last observation.",
                     "Mechanical leverage increases the torque.", "The lever rule gives the phase fractions.",
                     "The operator unlocked the interlock.", "Unlock the safety valve before service.",
                     "The mutex is unlocked after the write.", "The door unlocks at 8 am.",
                     "The harnesses were tested.", "Each cable harness carries 12 signals.",
                     "We use two spare harnesses to connect the sensors.", "A harness carries 12 signals.",
                     "Order 4 harnesses for the rack."):
            with self.subTest(text=text):
                self.assertEqual([], self.tells(text))

    def test_promotional_powered_by_and_powers(self):
        for text, expected in {
            "The tool is powered by machine learning.": ["powered by"],
            "A framework that powers the analysis follows.": ["powers the"],
            "The model is powered by machine learning and estimates compressor power.": ["powered by"],
            "A framework tied to the turbine log powers the analysis.": ["powers the"],
        }.items():
            with self.subTest(text=text):
                self.assertEqual(expected, self.tells(text))
        for text in ("The sensor is powered by two AA batteries.", "The pump is powered by a 5 kW electric motor.", "The compressor is powered by steam from the grid.",
                     "Solar panels powered by sunlight charge the battery.", "The turbine powers the generator.",
                     "Heat powers the cycle.", "The series uses powers of ten.", "Integer powers of the matrix converge."):
            with self.subTest(text=text):
                self.assertEqual([], self.tells(text))

    def test_promotional_beating_of_baselines(self):
        for text, expected in {
            "The new model beats existing methods.": ["beats existing methods"],
            "Beating the baseline took two solvers.": ["Beating the baseline"],
            "The correlation beat all conventional correlations.": ["beat all conventional correlations"],
            "We are beating state-of-the-art approaches.": ["beating state-of-the-art"],
            "Our model beat the baseline.": ["beat the baseline"],
            "It succeeded by beating prior methods.": ["beating prior methods"],
        }.items():
            with self.subTest(text=text):
                self.assertEqual(expected, self.tells(text))
        for text in ("The beat frequency was 3 Hz.", "Beating between two close tones produced a 3 Hz envelope.",
                     "The heart beat was recorded.", "We beat the mixture for ten minutes.",
                     "The beat model predicts the acoustic envelope.", "A beat method separates the tones.",
                     "Beat models predict the acoustic envelope."):
            with self.subTest(text=text):
                self.assertEqual([], self.tells(text))

    def test_untapped_and_vague_levers(self):
        self.assertEqual(["untapped"], self.tells("An untapped heat source remains."))
        self.assertEqual(["levers"], self.tells("Cost levers for improvement follow."))
        self.assertEqual(["levers"], self.tells("Valve timing and heat integration are cost levers."))
        self.assertEqual(["levers"], self.tells("Price and valve timing are cost levers that affect actuator torque."))
        for text in ("Two levers open the valve.", "Two levers actuate the clamp.", "The lever rule gives the phase fractions of the mixture.", "Two levers in the linkage pivot on one fulcrum.",
                     "The brake levers transmit torque to the valve."):
            with self.subTest(text=text):
                self.assertEqual([], self.tells(text))

    def test_typst_prose_is_checked_and_comments_and_raw_code_are_ignored(self):
        source = r"""#import "@preview/touying:0.5.0": *
#let flash_drum_model = 3
// This unlocks savings and mentions flash_drum_state
/* harness the power of the model
   across lines, with FlashDrumModel */
= Results <sec-flash_drum>
The column is powered by machine learning, so savings unlocked by it follow.
Use `flash_drum_state` and `unlock` here, or
```python
unlocked = FlashDrumModel()
```
See https://example.com/flash_drum_state for the source.
#slide[
  The model empowers operators.
  #grid(columns: (1fr, 1fr), [The solver stores flash_drum_state.], [Left cell prose])
]
"""
        (self.root / "deck.typ").write_text(source)
        output = self.run_checker(paths=("deck.typ",))
        found = re.findall(r"^deck\.typ:(\d+): warning: (writing tell '[^']+'|snake_case name '[^']+')", output, re.M)
        self.assertEqual(
            [("7", "writing tell 'unlocked'"), ("7", "writing tell 'powered by'"), ("14", "writing tell 'empowers'"),
             ("15", "snake_case name 'flash_drum_state'")], found, output)
        self.assertNotIn("CamelCase", output)

    def typst_tells(self, source):
        (self.root / "deck.typ").write_text(source)
        return re.findall(r"^deck\.typ:(\d+): warning: (writing tell '[^']+'|snake_case name '[^']+'|CamelCase name '[^']+')",
                          self.run_checker(paths=("deck.typ",)), re.M)

    def test_typst_raw_spans_and_comments_are_scanned_alike_in_code_and_markup(self):
        self.assertEqual([("2", "writing tell 'unlocks'")],
                         self.typst_tells("#let snippet = { `// note` }\nThe design unlocks savings.\n"))
        self.assertEqual([("4", "writing tell 'unlocks'")], self.typst_tells(
            '#if x == "[" { // see [note]\n  y\n}\nThe design unlocks savings.\n'
            "#let table = (key: // unlocks [x\n 1)\n"))
        for truncated in ("#let x = {", "#let s = `", "#text(\"abc", "/* open", "#let a = { /* x", "#let a = (b: "):
            with self.subTest(source=truncated):
                self.typst_tells(truncated)  # the scan reports nothing and raises nothing

    def test_typst_comment_after_a_colon_is_masked_but_urls_stay(self):
        self.assertEqual([("2", "writing tell 'unlocks'")], self.typst_tells(
            "Note:// The process unlocks savings.\nThe design unlocks savings. See https://example.com/flash_drum_state.\n"))
        tell = [("1", "writing tell 'unlocks'")]
        for source in ("Source:https://example.com. The design unlocks savings.\n",
                       "See https://example.com/a//b for details; it unlocks savings.\n",
                       "(http://example.com) unlocks savings.\n"):
            with self.subTest(source=source):
                self.assertEqual(tell, self.typst_tells(source))
        self.assertEqual([], self.typst_tells("Note:// The process unlocks savings.\n"))

    def test_typst_show_rule_titles_print_and_other_strings_stay_code(self):
        title = '"The design unlocks savings with FlashDrumModel."'
        self.assertEqual([("1", "writing tell 'unlocks'"), ("1", "CamelCase name 'FlashDrumModel'")],
                         self.typst_tells(f"#show: deck.with(title: {title})\n"))
        self.assertEqual([], self.typst_tells(f"#set document(title: {title})\n"))
        self.assertEqual([], self.typst_tells('#show: deck.with(font: "FlashDrumModel")\n'))

    def test_typst_branch_operands_survive_parentheses_and_comments(self):
        tell = [("1", "writing tell 'unlocks'")]
        for source in ("#if ([FlashDrumModel] == [FlashDrumModel]) { [The design unlocks savings.] }\n",
                       "#if [FlashDrumModel] == /* comment */ [FlashDrumModel] { [The design unlocks savings.] }\n",
                       "#if [FlashDrumModel] /* c */ == [FlashDrumModel] { [The design unlocks savings.] }\n"):
            with self.subTest(source=source):
                self.assertEqual(tell, self.typst_tells(source))
        self.assertEqual(tell, self.typst_tells("#if x == 1 [The design unlocks savings.]\n"))

    def test_typst_branch_conditions_are_code_and_bodies_are_prose(self):
        self.assertEqual([("1", "writing tell 'unlocks'")], self.typst_tells(
            "#if [FlashDrumModel] == [FlashDrumModel] { [The design unlocks savings.] }\n"))
        self.assertEqual([("1", "writing tell 'unlocks'")], self.typst_tells("#if x == 1 [The design unlocks savings.] else [Plain.]\n"))

    def test_typst_printed_strings_are_scanned_and_code_strings_are_not(self):
        printed = {
            '#text("The process unlocks savings with FlashDrumModel.")\n': [("1", "writing tell 'unlocks'"), ("1", "CamelCase name 'FlashDrumModel'")],
            '#text(size: 10pt, "The design unlocks savings.")\n': [("1", "writing tell 'unlocks'")],
            '#strong("The design unlocks savings.") #emph("It empowers users.")\n': [("1", "writing tell 'unlocks'"), ("1", "writing tell 'empowers'")],
            '#box("The process unlocks savings with FlashDrumModel.")\n': [("1", "writing tell 'unlocks'"), ("1", "CamelCase name 'FlashDrumModel'")],
            '#align(center, "The design unlocks savings.")\n': [("1", "writing tell 'unlocks'")],
            '#heading("Unlocking savings")\n': [("1", "writing tell 'Unlocking'")],
            '#slide(title: "Unlocking savings")[Body]\n': [("1", "writing tell 'Unlocking'")],
            '#figure(image("unlock_flash_drum.png"), caption: "The flowsheet unlocks savings.")\n': [("1", "writing tell 'unlocks'")],
        }
        for source, expected in printed.items():
            with self.subTest(source=source):
                self.assertEqual(expected, self.typst_tells(source))
        code = ('#import "unlock_flash_drum.typ": *\n#include "empowers_flash_drum.typ"\n#image("unlocks_flash_drum.png", alt: "x")\n'
                '#text(font: "Unlocking Sans", fill: rgb("#unlock"), "Plain copy.")\n#set document(title: "Unlocking savings")\n')
        self.assertEqual([], self.typst_tells(code))

    def test_plain_text_is_scanned_only_when_named(self):
        text = "The design unlocks savings and flash_drum_state appears.\n"
        (self.root / "extracted.txt").write_text(text)
        output = self.run_checker(paths=("extracted.txt",))
        self.assertIn("extracted.txt:1: warning: writing tell 'unlocks'", output)
        self.assertIn("extracted.txt:1: warning: snake_case name 'flash_drum_state'", output)
        folder = self.root / "notes"
        folder.mkdir()
        (folder / "requirements.txt").write_text(text)
        self.assertIn("Summary: 0 advisories", self.run_checker(paths=("notes",)))

    def test_plain_text_lines_starting_with_markup_characters_are_scanned(self):
        text = "> 95% Unlocked savings\n% Unlocking savings\nThe \"quoted unlocks\" passage stays masked.\n"
        (self.root / "extracted.txt").write_text(text)
        output = self.run_checker("--forbid", "savings", paths=("extracted.txt",), status=1)
        for number in ("1", "2"):
            self.assertIn(f"extracted.txt:{number}:", output)
        self.assertEqual({"1", "2"}, set(re.findall(r"^extracted\.txt:(\d+): warning: writing tell", output, re.M)), output)
        self.assertNotIn("extracted.txt:3:", output)
        tool = self.fake_pdftotext(text.rstrip("\n"))
        (self.root / "deck.pdf").write_bytes(b"%PDF-1.4\n")
        result = subprocess.run([sys.executable, str(CHECKER), "--root", str(self.root), "--forbid", "savings", "--pdf", "deck.pdf"],
                                cwd=self.root, text=True, capture_output=True,
                                env={**os.environ, "PATH": os.pathsep.join([str(tool), "/usr/bin", "/bin"])})
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertEqual({"1", "2"}, set(re.findall(r"^deck\.pdf \(extracted text\):(\d+): warning: writing tell", result.stdout, re.M)), result.stdout)

    def test_raw_names_skip_formulas_units_math_urls_and_proper_names(self):
        raw = "The flash_drum_state and FlashDrumModel and HeatExchangerModel objects appear."
        (self.root / "slides.txt").write_text(raw + "\n")
        output = self.run_checker(paths=("slides.txt",))
        for name in ("flash_drum_state", "FlashDrumModel", "HeatExchangerModel"):
            self.assertIn(f"'{name}'", output)
        clean = (
            "H2O, CO2, NaCl, CaCO3, LiPF6, Fe2O3, TiO2, MgCl2 and LiCoO2 dissolve at 5 MPa, 3 kPa, 2 kJ, 4 mL, pH 7, 3 kWh, 2 mPa, 1 kW, 2 MW.\n"
            "The critical point T_c, mole fraction x_i, and P_{sat} follow, with alpha_ij and k_eff.\n"
            "PyTorch, SciPy, NumPy, GitHub, LaTeX, BibTeX, PowerPoint, LibreOffice, McCabe-Thiele and VanderWaals apply.\n"
            "See https://example.com/flash_drum_state and doi 10.1000/flash_drum_state, or {template_field}.\n")
        (self.root / "slides.txt").write_text(clean)
        self.assertIn("Summary: 0 advisories", self.run_checker(paths=("slides.txt",)))
        (self.root / "slides.md").write_text("Use `flash_drum_state` and `FlashDrumModel` in code.\n")
        self.assertEqual({}, self.kinds(paths=("slides.md",)))

    def test_camel_case_flags_class_names_and_spares_two_hump_product_names(self):
        flagged = "FlashDrumModel ProcessFlowsheetModel CO2CaptureModel EOSFlashModel HTTPClientFactory"
        spared = ("OpenType TrueType MathJax WaveLab SeaSlides DataCite OpenAlex WebPlotDigitizer HTTPServer NaHCO3 CaCO3 CH3COOH "
                  "Fe2O3 LiCoO2 NaCl.")
        (self.root / "slides.txt").write_text(flagged + "\n" + spared + "\n")
        output = self.run_checker(paths=("slides.txt",))
        self.assertEqual(flagged.split(), re.findall(r"CamelCase name '([^']+)'", output), output)

    def fake_pdftotext(self, output):
        folder = self.root / "bin"
        folder.mkdir(exist_ok=True)
        tool = folder / "pdftotext"
        tool.write_text(f"#!/bin/sh\ncat <<'TEXT'\n{output}\nTEXT\n")
        tool.chmod(0o755)
        return folder

    def run_pdf(self, path_dirs, *pdfs):
        (self.root / "deck.pdf").write_bytes(b"%PDF-1.4\n")
        result = subprocess.run(
            [sys.executable, str(CHECKER), "--root", str(self.root), *(a for pdf in pdfs for a in ("--pdf", pdf))],
            cwd=self.root, text=True, capture_output=True,
            env={**os.environ, "PATH": os.pathsep.join(str(item) for item in path_dirs)})
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        return result.stdout

    def test_pdf_text_is_scanned_through_pdftotext(self):
        tool = self.fake_pdftotext("Slide one\nThe design unlocks savings for FlashDrumModel and NaCl.\nflash_drum_state at 5 MPa.")
        output = self.run_pdf([tool, "/usr/bin", "/bin"], "deck.pdf")
        self.assertIn("deck.pdf (extracted text):2: warning: writing tell 'unlocks'", output)
        self.assertIn("deck.pdf (extracted text):2: warning: CamelCase name 'FlashDrumModel'", output)
        self.assertIn("deck.pdf (extracted text):3: warning: snake_case name 'flash_drum_state'", output)
        self.assertNotIn("NaCl", output)
        self.assertIn("Files: deck.pdf (extracted text) 3.", output)
        self.assertIn("0 scan notices", output)

    def test_missing_or_failing_pdftotext_is_an_incomplete_scan_notice(self):
        empty = self.root / "empty"
        empty.mkdir()
        output = self.run_pdf([empty], "deck.pdf")
        self.assertIn("deck.pdf: incomplete scan: pdftotext is not installed", output)
        self.assertIn("1 scan notice", output)
        failing = self.root / "failing"
        failing.mkdir()
        tool = failing / "pdftotext"
        tool.write_text("#!/bin/sh\necho 'Syntax Error' >&2\nexit 1\n")
        tool.chmod(0o755)
        output = self.run_pdf([failing, "/usr/bin", "/bin"], "deck.pdf")
        self.assertIn("deck.pdf: incomplete scan: pdftotext failed: Syntax Error", output)
        self.assertIn("Summary: 0 advisories", output)

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
    def test_real_pdf_text_is_scanned(self):
        content = b"BT /F1 12 Tf 72 720 Td (Savings unlocked by flash_drum_state.) Tj ET"
        (self.root / "real.pdf").write_bytes(
            b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
            b"4 0 obj<</Length " + str(len(content)).encode() + b">>stream\n" + content + b"\nendstream endobj\n"
            b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
        result = subprocess.run([sys.executable, str(CHECKER), "--root", str(self.root), "--pdf", "real.pdf"],
                                cwd=self.root, text=True, capture_output=True)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("real.pdf (extracted text):1: warning: writing tell 'unlocked'", result.stdout)
        self.assertIn("snake_case name 'flash_drum_state'", result.stdout)

    def test_pdf_findings_use_the_pdf_path_for_scoped_rules_and_approvals(self):
        tool = self.fake_pdftotext("The deck shows prefix_flash_drum_state and flash_drum_state.")
        (self.root / "docs/scientific/writing/STYLE.md").write_text(
            "## Deck\nSources: deck.pdf\n| Scope | Standing owner decision | Authority |\n| --- | --- | --- |\n"
            "| deck.pdf | Approved scientific labels: `flash_drum_state` | Owner, dated |\n")
        rules = self.root / "rules.toml"
        rules.write_text('[[terminology]]\nAvoid = "shows"\nPrefer = "reports"\nMeaning = "m"\nScope = ["*.pdf"]\n'
                         'Exceptions = []\nEvidence = "Owner"\n')
        (self.root / "deck.pdf").write_bytes(b"%PDF-1.4\n")
        result = subprocess.run([sys.executable, str(CHECKER), "--root", str(self.root), "--config", str(rules), "--pdf", "deck.pdf"],
                                cwd=self.root, text=True, capture_output=True,
                                env={**os.environ, "PATH": os.pathsep.join([str(tool), "/usr/bin", "/bin"])})
        self.assertIn("avoid 'shows'", result.stdout + result.stderr)
        self.assertIn("snake_case name 'prefix_flash_drum_state'", result.stdout)
        self.assertNotIn("name 'flash_drum_state'", result.stdout)

    def test_pdf_findings_follow_the_pdf_under_since(self):
        tool = self.fake_pdftotext("The design unlocks savings for flash_drum_state.")
        env = {**os.environ, "PATH": os.pathsep.join([str(tool), "/usr/bin", "/bin"])}

        def run(*since, pdf="deck.pdf"):
            result = subprocess.run([sys.executable, str(CHECKER), "--root", str(self.root), "--pdf", pdf, *since],
                                    cwd=self.root, text=True, capture_output=True, env=env)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            return result.stdout

        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=self.root, check=True, capture_output=True)

        (self.root / "deck.pdf").write_bytes(b"%PDF-1.4\n")
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        self.assertIn("Summary: 2 advisories", run())
        self.assertIn("Summary: 0 advisories", run("--since", "HEAD"))  # the PDF is unchanged
        (self.root / "deck.pdf").write_bytes(b"%PDF-1.4\n% rebuilt\n")
        output = run("--since", "HEAD")
        self.assertIn("deck.pdf (extracted text):1: warning: writing tell 'unlocks'", output)
        self.assertIn("Summary: 2 advisories", output)
        git("commit", "-q", "-am", "rebuild")
        (self.root / "new.pdf").write_bytes(b"%PDF-1.4\n")  # untracked, so new
        self.assertIn("Summary: 2 advisories", run("--since", "HEAD", pdf="new.pdf"))
