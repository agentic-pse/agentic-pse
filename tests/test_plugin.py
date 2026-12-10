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
SKILLS = {
    "setup", "research", "diagnose", "design", "build", "analyze",
    "review", "write", "prose", "audit", "zotero", "data", "digitize",
    "plot", "tikz", "flowsheet", "latex", "quarto", "beamer", "touying", "idaes",
}
MARKDOWN_LINK = re.compile(r"\[[^\]\n]*\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"(?ms)^(```|~~~).*?^\1")


def markdown_links(text: str) -> list[str]:
    """Relative link targets outside code, so literal syntax such as `[text](target)` is ignored."""
    prose = re.sub(r"`[^`\n]*`", "", FENCE.sub("", text))
    return [target for target in MARKDOWN_LINK.findall(prose) if not re.match(r"[a-z][a-z0-9+.-]*:", target)]


def heading_anchors(path: Path) -> set[str]:
    """GitHub heading slugs, with -1, -2 suffixes for repeats, plus explicit HTML anchors."""
    text = FENCE.sub("", path.read_text(encoding="utf-8"))
    anchors = set(re.findall(r'<a\s+(?:id|name)="([^"]+)"', text))
    repeats: dict[str, int] = {}
    for heading in re.findall(r"(?m)^#{1,6}\s+(.+?)\s*#*\s*$", text):
        slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        anchors.add(f"{slug}-{repeats[slug]}" if slug in repeats else slug)
        repeats[slug] = repeats.get(slug, 0) + 1
    return anchors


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

    def test_one_manifest_and_all_skills_use_pse_namespace(self):
        manifest = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text())
        references = {path.stem for path in (PLUGIN / "references").rglob("*.md")} | {
            path.stem for path in (PLUGIN / "kit").glob("*.md")
        }
        self.assertEqual("pse", manifest["name"])
        self.assertEqual(SKILLS, {path.name for path in (PLUGIN / "skills").iterdir()})
        self.assertFalse((ROOT / "extensions").exists())
        self.assertFalse((ROOT / ".codex-plugin").exists())
        self.assertFalse((ROOT / "pse-plugin").exists())
        expected_url = "https://github.com/agentic-pse/agentic-pse"
        for host in (".codex-plugin", ".claude-plugin", ".antigravity-plugin"):
            host_manifest = json.loads((PLUGIN / host / "plugin.json").read_text())
            self.assertEqual("pse", host_manifest["name"])
            self.assertEqual(expected_url, host_manifest["homepage"], host)
            self.assertEqual(expected_url, host_manifest["repository"], host)
            self.assertNotIn("version", host_manifest, host)
        antigravity = json.loads((PLUGIN / ".antigravity-plugin/plugin.json").read_text())
        self.assertEqual(manifest["skills"], antigravity["skills"])
        self.assertEqual(manifest["interface"]["displayName"], antigravity["displayName"])
        root_catalog = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        self.assertEqual(
            {"name": "pse", "owner": {"name": "Tanner Polley"},
             "plugins": [{"name": "pse", "source": "./plugin"}]},
            root_catalog,
        )
        self.assertEqual(PLUGIN, (ROOT / root_catalog["plugins"][0]["source"]).resolve())
        for skill in SKILLS:
            frontmatter = yaml.safe_load((PLUGIN / "skills" / skill / "SKILL.md").read_text().split("---", 2)[1])
            self.assertEqual(skill, frontmatter["name"])
            self.assertIn("Use when", frontmatter["description"])
            self.assertLessEqual(len(frontmatter["description"]), 300)
            self.assertNotRegex(frontmatter["description"], r"(?i)sub-?agent")
            routing = frontmatter["metadata"]["pse-routing"]
            self.assertTrue(routing["direct"])
            for kind in ("direct", "conditional"):
                self.assertLessEqual(set(routing[kind]), references)
            codex = yaml.safe_load((PLUGIN / "skills" / skill / "agents/openai.yaml").read_text())
            self.assertEqual(
                not codex.get("policy", {}).get("allow_implicit_invocation", True),
                frontmatter.get("disable-model-invocation", False),
            )
            interface = codex["interface"]
            self.assertTrue(interface["display_name"])
            self.assertTrue(interface["short_description"])
            self.assertTrue(interface["default_prompt"].startswith("Use $pse:"))

    def test_payload_and_contributor_scripts_do_not_depend_on_one_coordinator(self):
        files = [*PLUGIN.rglob("*"), *(ROOT / "scripts").iterdir(), ROOT / "install.sh"]
        text = "\n".join(path.read_text(errors="replace") for path in files
                         if path.is_file() and path.suffix in {".md", ".py", ".sh", ".json", ".txt", ".yaml"})
        self.assertNotIn("PSE execution mode", text)

    def test_every_host_reference_is_linked_from_the_shared_workflow(self):
        workflow = (PLUGIN / "references/workflow/operating-model.md").read_text()
        hosts = {path.name for path in (PLUGIN / "references/hosts").glob("*.md")} - {"stop-hooks.md"}
        self.assertEqual({"antigravity.md", "claude.md", "codex.md", "generic.md"}, hosts)
        for host in hosts:
            self.assertIn(f"(../hosts/{host})", workflow)
        for host in ("antigravity.md", "claude.md", "codex.md"):
            self.assertIn("(stop-hooks.md)", (PLUGIN / "references/hosts" / host).read_text())

    def test_every_pse_skill_reference_names_a_shipped_skill(self):
        # Tests are excluded: they build stale names on purpose.
        sources = [ROOT / "README.md", ROOT / "AGENTS.md",
                   *(path for base in (PLUGIN, ROOT / "docs", ROOT / "examples") for path in base.rglob("*")
                     if path.is_file() and path.suffix in {".md", ".py", ".sh", ".json", ".yaml", ".yml", ".tex", ".typ", ".txt"})]
        unknown = sorted(
            f"{path.relative_to(ROOT)}: pse:{name}"
            for path in sources
            for name in re.findall(r"(?<![\w/.-])pse:([a-z][a-z0-9_-]*)", path.read_text(encoding="utf-8", errors="replace"))
            if name not in SKILLS
        )
        self.assertEqual([], unknown)

    def test_skill_and_reference_links_resolve_and_every_reference_is_linked(self):
        references = PLUGIN / "references"
        kit = PLUGIN / "kit"
        self.assertLess((kit / "CONTRACT.md").stat().st_size, 6_000)
        checked = [*(PLUGIN / "skills").rglob("*.md"), *references.rglob("*.md"), *kit.glob("*.md"), PLUGIN / "README.md"]
        linkers = [*checked, ROOT / "README.md", ROOT / "AGENTS.md", *(ROOT / "docs").glob("*.md")]
        inbound = {path.resolve(): 0 for path in references.rglob("*") if path.is_file()}
        broken = []
        kit_escapes = []
        for source in linkers:
            for target in markdown_links(source.read_text(encoding="utf-8")):
                relative, _, anchor = unquote(target).partition("#")
                destination = (source.parent / relative).resolve() if relative else source.resolve()
                if destination != source.resolve() and destination in inbound:
                    inbound[destination] += 1
                if source.resolve().is_relative_to(kit.resolve()) and not destination.is_relative_to(kit.resolve()):
                    kit_escapes.append(f"{source.relative_to(ROOT)} -> {target}")
                if source not in checked:
                    continue
                label = f"{source.relative_to(ROOT)} -> {target}"
                if not destination.exists():
                    broken.append(f"{label}: missing file")
                elif anchor and destination.suffix == ".md" and anchor not in heading_anchors(destination):
                    broken.append(f"{label}: missing anchor")
        self.assertEqual([], broken)
        self.assertEqual([], kit_escapes)
        self.assertEqual([], sorted(str(path.relative_to(PLUGIN.resolve())) for path, count in inbound.items() if not count))

    def test_link_helpers_ignore_code_and_number_repeated_headings(self):
        text = "See `[text](target)` and\n```\n[a](b.md)\n```\n[real](x.md#y) and [web](https://example.org)."
        self.assertEqual(["x.md#y"], markdown_links(text))
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / "page.md"
            page.write_text("# Fit, then *check*\n## Notes\n## Notes\n```\n# not a heading\n```\n", encoding="utf-8")
            self.assertEqual({"fit-then-check", "notes", "notes-1"}, heading_anchors(page))

    def test_active_payload_has_no_retired_namespaces_or_guards(self):
        contract = (PLUGIN / "kit/CONTRACT.md").resolve()
        payload_files = [
            path for path in PLUGIN.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
        ]
        non_contract_text = "\n".join(
            path.read_text(errors="replace") for path in payload_files if path.resolve() != contract
        ).casefold()
        for retired in ("pse-sources", "pse-visualize", "optional companion"):
            self.assertNotIn(retired, non_contract_text)
        all_text = "\n".join(path.read_text(errors="replace") for path in payload_files).casefold()
        self.assertNotIn("requires the core pse", all_text)

    def test_skill_phases_and_externally_linked_headings(self):
        phase_descriptions = {
            "setup": "Research and design", "research": "Research and design",
            "diagnose": "Research and design", "design": "Research and design",
            "build": "Execute and deliver", "analyze": "Execute and deliver",
            "write": "Execute and deliver",
        }
        for skill, phase in phase_descriptions.items():
            interface = yaml.safe_load((PLUGIN / "skills" / skill / "agents/openai.yaml").read_text())["interface"]
            self.assertNotIn("Workflow", interface["display_name"])
            self.assertIn(phase.replace(" or ", " / "), interface["display_name"])
        prose = yaml.safe_load((PLUGIN / "skills/prose/SKILL.md").read_text().split("---", 2)[1])
        self.assertEqual("supporting", prose["metadata"]["pse-kind"])
        workflow = (PLUGIN / "references/workflow/operating-model.md").read_text()
        # External skills link to these headings.
        for heading in ("## Decision frontier, handoff, and reference reuse",
                        "## Continuation and investigator promotion", "## Explore and Promote"):
            self.assertIn(f"\n{heading}\n", workflow)

    def test_writing_skills_route_to_their_shared_references(self):
        direct, conditional = "direct", "conditional"
        writing_routes = {
            "write": {direct: {"scientific-writing", "manuscript-review"},
                      conditional: {"latex-layout-and-qa", "referee-responses", "manuscript-audits",
                                    "manuscript-checkpoint", "bibliography", "retrospective"}},
            "prose": {direct: {"scientific-writing", "manuscript-review"},
                      conditional: {"manuscript-audits", "manuscript-checkpoint", "bibliography", "retrospective"}},
            "review": {direct: {"scientific-review"},
                       conditional: {"scientific-writing", "manuscript-review", "manuscript-checkpoint", "retrospective"}},
            "latex": {conditional: {"latex-layout-and-qa", "manuscript-checkpoint"}},
            "quarto": {conditional: {"latex-layout-and-qa", "operating-model"}},
            "beamer": {direct: {"slide-decks", "rendering-guide"},
                       conditional: {"latex-layout-and-qa", "operating-model", "manuscript-review"}},
            "touying": {direct: {"slide-decks", "typst-touying-guide", "rendering-guide"},
                        conditional: {"operating-model", "process-diagrams", "manuscript-review"}},
            "plot": {conditional: {"manuscript-review"}},
            "flowsheet": {conditional: {"manuscript-review"}},
        }
        for skill, expected in writing_routes.items():
            text = (PLUGIN / f"skills/{skill}/SKILL.md").read_text()
            frontmatter = yaml.safe_load(text.split("---", 2)[1])
            routing = frontmatter["metadata"]["pse-routing"]
            for kind, references in expected.items():
                with self.subTest(skill=skill, kind=kind):
                    self.assertLessEqual(references, set(routing[kind]))
            if skill == "write":
                self.assertNotIn("latex-layout-and-qa", routing[direct])
            if skill == "beamer":
                self.assertEqual({"slide-decks", "rendering-guide"}, set(routing[direct]))
                self.assertNotIn("latex-layout-and-qa", routing[direct])
                self.assertNotIn("operating-model", routing[direct])
            if skill == "touying":
                self.assertEqual({"slide-decks", "typst-touying-guide", "rendering-guide"}, set(routing[direct]))
                self.assertEqual({"operating-model", "process-diagrams", "manuscript-review"}, set(routing[conditional]))
            if skill == "quarto":
                self.assertNotIn("operating-model", routing[direct])
        manuscript_routes = {
            "write": ("scientific-writing.md#fixing-a-review-finding",
                      "scientific-writing.md#emphasis-in-proportion",
                      "manuscript-review.md#story-spine-read",
                      "manuscript-audits.md#post-trim-guard",
                      "manuscript-review.md#framing-and-currency-check",
                      "manuscript-review.md#subtraction-and-emphasis-pass"),
            "prose": ("scientific-writing.md#emphasis-in-proportion",
                      "manuscript-review.md#story-spine-read",
                      "manuscript-audits.md#story-tightness-audit",
                      "manuscript-audits.md#supplement-page-budget-audit",
                      "manuscript-review.md#framing-and-currency-check",
                      "manuscript-review.md#whole-manuscript-inspection",
                      "manuscript-review.md#subtraction-and-emphasis-pass",
                      "manuscript-review.md#materiality-of-manuscript-findings"),
            "review": ("manuscript-checkpoint.md#comparison-reconciliation",
                       "manuscript-review.md#materiality-of-manuscript-findings",
                       "scientific-writing.md#shared-article-requirements"),
        }
        for skill, targets in manuscript_routes.items():
            body = (PLUGIN / "skills" / skill / "SKILL.md").read_text()
            for target in targets:
                with self.subTest(skill=skill, target=target):
                    self.assertIn(f"(../../references/workflow/{target})", body)

    def test_pse_domain_references_are_wired_without_drift(self):
        domain_refs = {
            "thermodynamics-and-properties",
            "estimation-and-surrogates",
            "dynamics-and-tea",
        }
        for ref in domain_refs:
            self.assertTrue((PLUGIN / f"references/workflow/{ref}.md").is_file(), ref)
        for skill in ("design", "build", "analyze", "diagnose", "review"):
            text = (PLUGIN / f"skills/{skill}/SKILL.md").read_text()
            _, frontmatter_text, body = text.split("---", 2)
            routing = yaml.safe_load(frontmatter_text)["metadata"]["pse-routing"]
            declared = set(routing["direct"]) | set(routing["conditional"])
            linked = set(re.findall(r"\.\./\.\./references/[^/]+/([a-z0-9-]+)\.md", body))
            with self.subTest(skill=skill):
                self.assertLessEqual(domain_refs, set(routing["conditional"]))
                self.assertEqual(declared, linked)

    def test_inventory_stages_only_the_unified_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "staged"
            result = subprocess.run(
                ["python3", str(ROOT / "scripts/package_inventory.py"), "stage", "pse", str(destination), "--commit", "0" * 40],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            identity = json.loads(result.stdout)
            self.assertEqual(sorted(SKILLS), sorted(identity["payloadSkills"]))
            self.assertEqual((PLUGIN / "packs.json").read_bytes(), (destination / "packs.json").read_bytes())
            style = Path("assets/visualize/project/matplotlib/pse.mplstyle")
            self.assertEqual((PLUGIN / style).read_bytes(), (destination / style).read_bytes())
            for staged_rel in (
                Path("references/visualize/typst-touying-guide.md"),
                Path("assets/visualize/project/touying/pse-deck.typ"),
                Path("assets/visualize/project/touying/visual-presets.typ"),
                Path("assets/visualize/project/touying/worked-visuals.typ"),
                Path("assets/visualize/project/touying/worked-deck.typ"),
                Path("assets/visualize/project/touying/worked-curves.csv"),
                Path("assets/visualize/project/touying/poster-template.typ"),
                Path("assets/visualize/project/touying/build_deck.py"),
            ):
                self.assertEqual((PLUGIN / staged_rel).read_bytes(), (destination / staged_rel).read_bytes(), staged_rel)
            for script in (
                Path("kit/BANNED.md"),
                Path("kit/CONTRACT.md"),
                Path("kit/check_prose.py"),
                Path("kit/manuscript_text.py"),
                Path("kit/pse_contract.py"),
                Path("scripts/sources/verify_citations.py"),
                Path("scripts/visualize/submission_preflight.py"),
            ):
                self.assertEqual((PLUGIN / script).read_bytes(), (destination / script).read_bytes())
            self.assertEqual([], list(destination.rglob("role-models.json")))
            self.assertFalse((destination / "tests").exists())
            self.assertFalse((destination / "extensions").exists())


if __name__ == "__main__":
    unittest.main()
