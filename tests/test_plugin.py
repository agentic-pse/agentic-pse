from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"


class PluginBehaviorTests(unittest.TestCase):
    def test_identifier_cli_visible_boundaries(self):
        cases = {
            '.tex': (r'''\caption{F2 and A1} \label{F3} % F4
F4-0 & \texttt{issue \#13} & \nolinkurl{commit abc123} commit abcdef
\texttt{docs/fit\_table.csv}
\cite[F6]{A8} \ref{F8} \includegraphics{docs/F9.png}
\href{https://host/docs/F8.py}{F5}
\ce{F8} \SI{A8}{F9} $F8$ \(A8\)
\begin{verbatim}
F8
\end{verbatim}
$$
F8
$$
''', ['F2', 'A1', 'F4-0', 'issue #13', 'commit abc123', 'commit abcdef', 'docs/fit_table.csv', 'F6', 'F5']),
            '.md': ('''# F2
> "A1" and `F4-0` [F5](docs/F8.py)
`git show F8` <!-- F8 --> [@F8] {#F8}
```python
F8
```
    F8
$F8$ [safe][F8]
[F8]: docs/F8.py
''', ['F2', 'A1', 'F4-0', 'F5']),
            '.qmd': ('''---
title: F2
subtitle: |
  A1
other: F8
---
```{python}
#| fig-cap: F4-0
print("F8")
```
''', ['F2', 'A1', 'F4-0']),
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for suffix, (text, expected) in cases.items():
                path = root / ('paper' + suffix)
                path.write_text(text + '\nCO2 H2O Li/Na TBAC/DA/TOPO PrOMMiS/IDAES https://host/docs/F8.py 10.1234/docs/F8.py\n')
                result = subprocess.run([sys.executable, str(PLUGIN / 'kit/check_prose.py'), '--root', str(root), str(path)], capture_output=True, text=True)
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                for value in expected:
                    self.assertIn(repr(value), result.stdout)
                self.assertNotIn('F8', result.stdout)
                self.assertIn('manuscript-review.md#reader-facing-identifiers', result.stdout)
                self.assertIn(f'{path}:2:', result.stdout)
                self.assertEqual(len(expected), result.stdout.count(': warning:'))
            path.write_text('The schema changed with F2.\n')
            result = subprocess.run([sys.executable, str(PLUGIN / 'kit/check_prose.py'), str(path)], capture_output=True, text=True)
            self.assertEqual(1, result.returncode)
            self.assertIn('warning: run/fit label', result.stdout)

    def test_identifier_scientific_approval_isolation(self):
        sys.path.insert(0, str(PLUGIN / 'kit'))
        from check_prose import identifier_warnings
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [root / name for name in ('one.md', 'two.md', 'plot.py')]
            for path in paths:
                path.write_text('ax.set(title="F2 F4-0 issue #13 docs/file.py")' if path.suffix == '.py' else 'F2 F4-0 issue #13 docs/file.py')
            style = root / 'docs/pse/writing/STYLE.md'
            style.parent.mkdir(parents=True)
            style.write_text('''## One
Sources: one.md; plot.py
| Scope | Standing owner decision | Authority |
| --- | --- | --- |
| *.md; *.py | Approved scientific labels: `F2`; `F4` | Owner, dated |
| *.md | Approved scientific labels: `F4-0` | |
## Two
Sources: two.md
External brief pointer: editorial.md
''')
            result = '\n'.join(identifier_warnings(paths + [style], root=root))
            self.assertNotIn("one.md:1: warning: run/fit label 'F2'", result)
            self.assertNotIn("plot.py:1: warning: run/fit label 'F2'", result)
            self.assertIn("two.md:1: warning: run/fit label 'F2'", result)
            self.assertEqual(3, result.count("run/fit label 'F4-0'"))
            self.assertEqual(3, result.count("issue/PR 'issue #13'"))
            self.assertEqual(3, result.count("repository path 'docs/file.py'"))
            self.assertIn('malformed scientific-label approval', result)
            self.assertIn('external editorial approval', result)
            style.unlink()
            self.assertEqual(3, '\n'.join(identifier_warnings(paths, root=root)).count("run/fit label 'F2'"))

    def test_identifier_figure_and_deck_extraction(self):
        import zipfile
        sys.path.insert(0, str(PLUGIN / 'kit'))
        from check_prose import identifier_warnings
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script, deck = root / 'plot.py', root / 'deck.pptx'
            script.write_text('''# F8
filename = "F8"
ax.set(title="F2", xlabel="A1")
ax.set_xticklabels(["F3", "F4-0"])
ax.text(0, 0, f"F5 {value}")
ax.annotate(dynamic)
ax.set_title(f"F{value}8")
ax.legend(labels=("A2",))
ax.plot(x, y, label="A3")
''')
            with zipfile.ZipFile(deck, 'w') as archive:
                archive.writestr('ppt/slides/slide1.xml', '<s xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>F</a:t></a:r><a:r><a:t>2</a:t></a:r></a:p><table><a:p><a:r><a:t>A1</a:t></a:r></a:p></table></s>')
                archive.writestr('docProps/core.xml', '<text>F8</text>')
            result = '\n'.join(identifier_warnings([script, deck], root=root))
            self.assertNotIn('F8', result)
            for value in ('F2', 'A1', 'F3', 'F4-0', 'F5', 'A2', 'A3'):
                self.assertIn(repr(value), result)
            self.assertEqual(3, result.count('dynamic figure label'))
            self.assertIn('deck.pptx:ppt/slides/slide1.xml:paragraph 1:', result)
            script.write_text('not valid python !')
            deck.write_bytes(b'broken zip')
            self.assertEqual(2, '\n'.join(identifier_warnings([script, deck], root=root)).count('incomplete scan:'))

    def test_numerical_advisories_flag_print_form_and_roundoff_detail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paper, notes, plot = root / 'paper.tex', root / 'notes.md', root / 'plot.py'
            paper.write_text(r'''The fit uses 2.4e-3 and 3 * 4 and 8k samples.
Masked $2.4e-3$ \num{2.4e-3} \qty{1e-3}{\metre} \SI{5e-3}{\second} \(1e-4\).
Charge residual (mol) & $-7.739\times 10^{-17}$ \\
One step lowers the objective by \num{6.6e-8}, above the tolerance.
The diffusivity is $1.9\times10^{-9}$ m$^2$/s and the rate constant is \num{3e-8}.
\definecolor{pseGreen}{HTML}{009E73} See docs/file.py.
''')
            notes.write_text('Interphase residuals agree to 7 × 10⁻¹².\nCode `1e-3` stays quiet; prose 1e-3 does not.\n')
            plot.write_text('x = 1e-3\nax.set_xlabel("rate 1e-3")\n')
            result = subprocess.run([sys.executable, str(PLUGIN / 'kit/check_prose.py'), '--root', str(root), str(paper), str(notes), str(plot)], capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            out = result.stdout
            for value in ("'2.4e-3'", "'3 * 4'", "'8k'"):
                self.assertIn(f'paper.tex:1: warning: print form {value}', out)
            self.assertIn("notes.md:2: warning: print form '1e-3'", out)
            self.assertIn("plot.py:2: warning: print form '1e-3'", out)
            self.assertIn('scientific-writing.md#equations-quantities-and-units', out)
            self.assertEqual(5, out.count('print form'))
            for location in ('paper.tex:3:', 'paper.tex:4:', 'notes.md:1:'):
                self.assertIn(f'{location} warning: roundoff-scale numerical detail', out)
            self.assertEqual(3, out.count('roundoff-scale'))
            self.assertIn("repository path 'docs/file.py' ", out)

    def test_numeric_density_advisory_checks_sentences_outside_displays(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paper, notes = root / 'paper.tex', root / 'notes.qmd'
            background = ('We conditioned the samples under humid air before measuring their steady uptake.\n' * 14)
            paper.write_text(r'''At 10 and 20 kPa, the yields were 3.2 and 4.1 g after 5 s.
''' + background + r'''
The yield was 3.2 g after 5 s. The next run used 10, 20, and 30 kPa.
The four measurements were 1, 2, 3, and 4 with $x=5$ and \num{6} and \qty{7}{\second} \cite[8--9]{source2024}.
\begin{tabular}{rrrrr}
1 & 2 & 3 & 4 & 5 \\
\end{tabular}
\begin{tikzpicture}
\draw (1, 2) -- (3, 4) -- (5, 6);
\end{tikzpicture}
''')
            notes.write_text('''At 10 and 20 kPa,
the yields were 3.2 and 4.1 g after 5 s.
''' + background + '''
The four measurements were 1, 2, 3, and 4 [@source2024, pp. 5–6].

One | Two | Three | Four | Five
----|-----|-------|------|-----
1   | 2   | 3     | 4    | 5
''')
            result = subprocess.run([sys.executable, str(PLUGIN / 'kit/check_prose.py'), '--root', str(root), str(paper), str(notes)], capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            warnings = [line for line in result.stdout.splitlines() if 'warning: numeric density' in line]
            self.assertEqual(2, len(warnings), result.stdout)
            for warning, location in zip(warnings, ('paper.tex:1:', 'notes.qmd:1:')):
                self.assertIn(location, warning)
                self.assertIn('scientific-writing.md#argument', warning)

    def test_numerical_advisories_are_quiet_on_shipped_examples(self):
        sys.path.insert(0, str(PLUGIN / 'kit'))
        from check_prose import identifier_warnings
        result = '\n'.join(identifier_warnings([ROOT / 'examples'], root=ROOT / 'examples'))
        self.assertNotIn('print form', result)
        self.assertNotIn('roundoff-scale', result)

    def test_prose_check_keeps_fitting_regression_and_ignores_link_targets(self):
        sys.path.insert(0, str(PLUGIN / "kit"))
        from check_prose import violations

        allowed = [
            "The joint regression fixes the MEA parameters.",
            "A parameter\nregression follows.",
            "The regression\nparameters are fixed.",
            "Weighted least-squares regression converged.",
            "The regression parameters and regression residuals are retained.",
            "The regressed parameters differ from the coupled-regression designs.",
            "Regression-based estimation uses the regression objective.",
            "The MEA–water interaction regressed against Cai data.",
            "See [the fitted table](results/regression_manifest-receipt.json).",
            "[ref]: docs/manifest.csv",
        ]
        flagged = [
            "The regression test passed.",
            "Run the regression suite.",
            "There is no regression.",
            "A regression in the solver output appeared.",
            "Two regressions remain.",
            "The solver regressed.",
            "The linear regression tests failed.",
            "See [the manifest](results/table.csv).",
            "[^1]: The regression test failed.",
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, text in enumerate(allowed + flagged):
                path = Path(directory) / f"case{index}.md"
                path.write_text(text + "\n", encoding="utf-8")
                self.assertEqual(index >= len(allowed), bool(violations([path])), text)

    def test_prose_check_retains_domain_regression_route_and_robustness(self):
        sys.path.insert(0, str(PLUGIN / "kit"))
        from check_prose import violations

        allowed = [
            "We regressed the NRTL binary parameters to the VLE data.",
            "Kinetic constants were regressed from the batch measurements.",
            "The regression converged with R² = 0.98.",
            "The regression reproduces the solubility data within 5 %.",
            "The regression of the VLE data gave a complete result.",
            "With the binary parameter fixed at zero, the regression reproduces the measurements.",
            "We fix the binary interaction parameters and repeat the regression.",
            "The regression of the isotherms breaks down above 5 bar.",
            "The regression updated the fitted parameters.",
            "The regression of the experiments is reported in the supplementary file.",
            "The synthesis route gives complete conversion of propylene.",
            "The hydroformylation-based route reaches a complete result.",
            "The Haber-Bosch route gave the best result.",
            "Robustness to feed composition was tested from 0.1 to 0.4 mole fraction.",
            "Robust optimization handles the price uncertainty.",
            "The controller is robust against a 10 % feed disturbance.",
            "The controller is robust to changes in feed composition.",
            "Robust to all feed compositions between 0.1 and 0.4.",
            "The design is robust under all operating cases tested.",
        ]
        flagged = [
            "The flash calculation regressed after the refactor.",
            "The fitted model regression test failed after the commit.",
            "The regression in convergence data after the update was fixed.",
            "The patch introduced a regression that broke data export.",
            "The parser update regressed parsing of the data files.",
            "The route returned a complete result.",
            "The Newton-Raphson route returned a complete result.",
            "The solver is robust.",
            "Its robustness is clear.",
            "Robust against failures.",
            "The solver is robust against all failures.",
            "The model is robust with respect to everything.",
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, text in enumerate(allowed + flagged):
                for suffix in (".md", ".tex"):  # the Stop hook blocks on .tex
                    path = Path(directory) / f"case{index}{suffix}"
                    path.write_text(text + "\n", encoding="utf-8")
                    self.assertEqual(index >= len(allowed), bool(violations([path], root=Path(directory))), text)

    def test_beamer_overlays_and_column_widths_are_not_prose_numbers(self):
        sys.path.insert(0, str(PLUGIN / "kit"))
        from check_prose import identifier_warnings

        with tempfile.TemporaryDirectory() as directory:
            deck = Path(directory) / "deck.tex"
            deck.write_text(
                "\\documentclass{beamer}\n\\begin{document}\n"
                "\\begin{frame}<1-3>[t,label=fit]{Fitted activity model}\n"
                "\\begin{columns}[T]\n\\begin{column}{0.48\\textwidth}\n"
                "\\only<2>{Model curve} \\uncover<3->{Measured points} \\alert<2>{Deviation}\n"
                "\\end{column}\n\\column{0.5\\textwidth} \\item<+-> Residual plot for F12\n"
                "\\end{columns}\n\\end{frame}\n\\end{document}\n", encoding="utf-8")
            warnings = identifier_warnings([deck], root=Path(directory))
            self.assertEqual(["run/fit label 'F12'"], [w.split("warning: ")[1].split(" (")[0] for w in warnings], warnings)

    def test_prose_check_inline_backticks_diagnostic_status_and_banned_advisories(self):
        sys.path.insert(0, str(PLUGIN / "kit"))
        from check_prose import banned_rules, violations

        advisory_terms = {rule["Avoid"] for rule in banned_rules() if rule["advisory"]}
        for term in ("showcase", "boast", "garner", "multifaceted", "holistic", "meticulous"):
            self.assertIn(term, advisory_terms)

        allowed = [
            "Run `curl API` to fetch the metadata.",
            "Inspect `schema.json v2` before loading.",
            "The solver status and returned result are recorded.",
            "The termination status passed the tolerance check.",
            "The exit flag and final result are logged.",
        ]
        flagged = [
            "The API returned the value.",
            "The schema changed.",
            "The status passed.",
            "The flag indicates success.",
            "The route returned a complete result.",
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, text in enumerate(allowed + flagged):
                path = Path(directory) / f"case{index}.md"
                path.write_text(text + "\n", encoding="utf-8")
                self.assertEqual(index >= len(allowed), bool(violations([path])), text)

    def test_every_host_reference_is_linked_from_the_shared_workflow(self):
        workflow = (PLUGIN / "references/workflow/operating-model.md").read_text(encoding="utf-8")
        hosts = {path.name for path in (PLUGIN / "references/hosts").glob("*.md")} - {"stop-hooks.md"}
        self.assertEqual({"antigravity.md", "claude.md", "codex.md", "generic.md"}, hosts)
        for host in hosts:
            self.assertIn(f"(../hosts/{host})", workflow)
        for host in ("antigravity.md", "claude.md", "codex.md"):
            self.assertIn("(stop-hooks.md)", (PLUGIN / "references/hosts" / host).read_text(encoding="utf-8"))

    def test_skill_phases_and_externally_linked_headings(self):
        phase_descriptions = {
            "setup": "Research and design",
            "research": "Research and design",
            "diagnose": "Research and design",
            "design": "Research and design",
            "build": "Execute and deliver",
            "analyze": "Execute and deliver",
        }
        for skill, phase in phase_descriptions.items():
            interface = yaml.safe_load((PLUGIN / "skills" / skill / "agents/openai.yaml").read_text(encoding="utf-8"))["interface"]
            self.assertNotIn("Workflow", interface["display_name"])
            self.assertIn(phase.replace(" or ", " / "), interface["display_name"])
        workflow = (PLUGIN / "references/workflow/operating-model.md").read_text(encoding="utf-8")
        for heading in (
            "## Decision frontier, handoff, and reference reuse",
            "## Continuation and investigator promotion",
            "## Explore and Promote",
        ):
            self.assertIn(f"\n{heading}\n", workflow)

    def test_simulator_mcp_reference_is_optional_and_routed(self):
        for path in (PLUGIN / "skills").glob("*/SKILL.md"):
            skill = path.parent.name
            frontmatter = path.read_text(encoding="utf-8").split("---", 2)[1]
            routing = yaml.safe_load(frontmatter)["metadata"]["pse-routing"]
            with self.subTest(skill=skill):
                self.assertNotIn("simulator-mcp", routing["direct"])
                if skill in ("build", "diagnose"):
                    self.assertIn("simulator-mcp", routing["conditional"])
        flowsheets = (PLUGIN / "references/workflow/flowsheets.md").read_text(encoding="utf-8")
        self.assertIn("(simulator-mcp.md)", flowsheets)

    def test_pse_domain_references_are_wired_without_drift(self):
        domain_refs = {
            "thermodynamics-and-properties",
            "estimation-and-surrogates",
            "dynamics-and-tea",
        }
        for ref in domain_refs:
            self.assertTrue((PLUGIN / f"references/workflow/{ref}.md").is_file(), ref)
        for skill in ("design", "build", "analyze", "diagnose", "review"):
            text = (PLUGIN / f"skills/{skill}/SKILL.md").read_text(encoding="utf-8")
            _, frontmatter_text, body = text.split("---", 2)
            routing = yaml.safe_load(frontmatter_text)["metadata"]["pse-routing"]
            declared = set(routing["direct"]) | set(routing["conditional"])
            linked = set(re.findall(r"\.\./\.\./(?:references/[^/]+|kit)/([A-Za-z0-9-]+)\.md", body))
            with self.subTest(skill=skill):
                self.assertLessEqual(domain_refs, set(routing["conditional"]))
                self.assertEqual(declared, linked)


if __name__ == "__main__":
    unittest.main()
