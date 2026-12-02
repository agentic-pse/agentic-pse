from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib import error as urllib_error


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugin/scripts/sources/verify_citations.py"


def load_module():
    spec = importlib.util.spec_from_file_location("verify_citations", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


vc = load_module()


class FakeClient(vc.HttpClient):
    """Offline mocked HTTP client returning canned (status, body) responses."""

    def __init__(self, routes: dict[str, tuple[int, str] | Exception]):
        super().__init__(timeout=5.0)
        self.routes = routes
        self.requested: list[str] = []

    def get(self, url: str) -> tuple[int, str]:
        self.requested.append(url)
        for prefix, response in self.routes.items():
            if prefix in url:
                if isinstance(response, Exception):
                    raise response
                return response
        return 404, "{}"


ARXIV_ATOM_OK = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2401.12345v1</id>
    <published>2024-01-22T18:00:00Z</published>
    <title>Equation of State Derivatives for Reactive Mixtures</title>
    <author><name>Jane Doe</name></author>
    <author><name>John Roe</name></author>
  </entry>
</feed>
"""


class VerifyCitationsTests(unittest.TestCase):
    def test_crossref_datacite_arxiv_and_openalex_verified(self) -> None:
        bib = r"""
@article{smith2020,
  author = {Smith, Alice and Jones, Bob},
  title = {Vapor--Liquid Equilibria of {CO}$_2$ in Aqueous Amines},
  year = {2020},
  doi = {https://doi.org/10.1021/acs.iecr.0c00001}
}

@software{zenodo2023,
  author = {M{\"u}ller, Lukas},
  title = {ThermoKernel: Analytic Residual Derivatives},
  year = {2023},
  doi = {10.5281/zenodo.9999999}
}

@misc{doe2024,
  author = {Doe, Jane and Roe, John},
  title = {Equation of State Derivatives for Reactive Mixtures},
  year = {2024},
  eprint = {2401.12345},
  archivePrefix = {arXiv}
}

@article{no_id_2021,
  author = {Garcia, Maria},
  title = {Benchmarks for Rate-Based Absorption Columns},
  year = {2021}
}
"""
        routes: dict[str, tuple[int, str]] = {
            "api.crossref.org/works/10.1021": (
                200,
                json.dumps(
                    {
                        "message": {
                            "DOI": "10.1021/acs.iecr.0c00001",
                            "title": ["Vapor-Liquid Equilibria of CO2 in Aqueous Amines"],
                            "author": [{"family": "Smith", "given": "Alice"}],
                            "published-print": {"date-parts": [[2020, 5]]},
                        }
                    }
                ),
            ),
            "api.openalex.org/works/https%3A%2F%2Fdoi.org%2F10.1021": (
                200,
                json.dumps({"id": "https://openalex.org/W1", "is_retracted": False}),
            ),
            "api.crossref.org/works/10.5281": (404, "{}"),
            "api.datacite.org/dois/10.5281": (
                200,
                json.dumps(
                    {
                        "data": {
                            "attributes": {
                                "doi": "10.5281/zenodo.9999999",
                                "titles": [{"title": "ThermoKernel: Analytic Residual Derivatives"}],
                                "creators": [{"familyName": "Müller", "givenName": "Lukas"}],
                                "publicationYear": 2023,
                            }
                        }
                    }
                ),
            ),
            "api.openalex.org/works/https%3A%2F%2Fdoi.org%2F10.5281": (404, "{}"),
            "export.arxiv.org/api/query?id_list=2401.12345": (200, ARXIV_ATOM_OK),
            "api.openalex.org/works?search=": (
                200,
                json.dumps(
                    {
                        "results": [
                            {
                                "id": "https://openalex.org/W2",
                                "display_name": "Benchmarks for Rate-Based Absorption Columns",
                                "publication_year": 2021,
                                "is_retracted": False,
                                "authorships": [{"author": {"display_name": "Maria Garcia"}}],
                            }
                        ]
                    }
                ),
            ),
        }
        client = FakeClient(routes)
        with tempfile.TemporaryDirectory() as tmp:
            bib_path = Path(tmp) / "references.bib"
            bib_path.write_text(bib, encoding="utf-8")
            results, code = vc.verify_file(bib_path, client=client)

        self.assertEqual(0, code)
        self.assertEqual(["verified", "verified", "verified", "verified"], [r.status for r in results])
        self.assertEqual(["crossref", "datacite", "arxiv", "openalex"], [r.source for r in results])

    def test_mismatch_retracted_and_unverified_never_trust_http_200(self) -> None:
        bib = r"""
@article{wrongmeta2022,
  author = {Chen, Wei},
  title = {A Totally Different Fabricated Title},
  year = {2022},
  doi = {10.1016/j.compchemeng.2022.100001}
}

@article{retracted_crossref,
  author = {Lee, Min},
  title = {Questionable Catalyst Kinetics},
  year = {2019},
  doi = {10.1016/j.jcat.2019.00001}
}

@article{retracted_openalex,
  author = {Patel, Raj},
  title = {Membrane Selectivity Measurements},
  year = {2018},
  doi = {10.1016/j.memsci.2018.00002}
}

@article{ghost2025,
  author = {Nobody, N.},
  title = {Nonexistent Paper That Resolves Nowhere},
  year = {2025},
  doi = {10.9999/does.not.exist}
}
"""
        routes: dict[str, tuple[int, str]] = {
            "api.crossref.org/works/10.1016%2Fj.compchemeng": (
                200,
                json.dumps(
                    {
                        "message": {
                            "DOI": "10.1016/j.compchemeng.2022.100001",
                            "title": ["Actual Real Paper About Distillation"],
                            "author": [{"family": "Alvarez", "given": "Carlos"}],
                            "published-print": {"date-parts": [[2020]]},
                        }
                    }
                ),
            ),
            "api.openalex.org/works/https%3A%2F%2Fdoi.org%2F10.1016%2Fj.compchemeng": (
                200,
                json.dumps({"id": "https://openalex.org/W10", "is_retracted": False}),
            ),
            "api.crossref.org/works/10.1016%2Fj.jcat": (
                200,
                json.dumps(
                    {
                        "message": {
                            "DOI": "10.1016/j.jcat.2019.00001",
                            "title": ["Questionable Catalyst Kinetics"],
                            "author": [{"family": "Lee", "given": "Min"}],
                            "issued": {"date-parts": [[2019]]},
                            "update-to": [{"type": "retraction", "label": "Retraction"}],
                        }
                    }
                ),
            ),
            "api.crossref.org/works/10.1016%2Fj.memsci": (
                200,
                json.dumps(
                    {
                        "message": {
                            "DOI": "10.1016/j.memsci.2018.00002",
                            "title": ["Membrane Selectivity Measurements"],
                            "author": [{"family": "Patel", "given": "Raj"}],
                            "issued": {"date-parts": [[2018]]},
                        }
                    }
                ),
            ),
            "api.openalex.org/works/https%3A%2F%2Fdoi.org%2F10.1016%2Fj.memsci": (
                200,
                json.dumps({"id": "https://openalex.org/W11", "is_retracted": True}),
            ),
        }
        client = FakeClient(routes)
        with tempfile.TemporaryDirectory() as tmp:
            bib_path = Path(tmp) / "refs.bib"
            bib_path.write_text(bib, encoding="utf-8")
            results, code = vc.verify_file(bib_path, client=client, annotate=True)
            annotated_once = bib_path.read_text(encoding="utf-8")
            # Re-run --annotate to confirm idempotency and body preservation
            results_again, code_again = vc.verify_file(bib_path, client=client, annotate=True)
            annotated_twice = bib_path.read_text(encoding="utf-8")

        self.assertEqual(1, code)
        self.assertEqual(1, code_again)
        self.assertEqual(annotated_once, annotated_twice)
        by_key = {r.key: r for r in results}
        self.assertEqual("mismatch", by_key["wrongmeta2022"].status)
        self.assertTrue(any("title mismatch" in reason for reason in by_key["wrongmeta2022"].reasons))
        self.assertTrue(any("first-author mismatch" in reason for reason in by_key["wrongmeta2022"].reasons))
        self.assertTrue(any("year mismatch" in reason for reason in by_key["wrongmeta2022"].reasons))
        self.assertEqual("retracted", by_key["retracted_crossref"].status)
        self.assertEqual("retracted", by_key["retracted_openalex"].status)
        self.assertEqual("unverified", by_key["ghost2025"].status)

        self.assertIn("% MISMATCH (", annotated_once)
        self.assertIn("% RETRACTED (", annotated_once)
        self.assertIn("% UNVERIFIED (", annotated_once)
        self.assertEqual(1, annotated_once.count("% MISMATCH ("))
        self.assertEqual(2, annotated_once.count("% RETRACTED ("))
        self.assertEqual(1, annotated_once.count("% UNVERIFIED ("))
        # Entry bodies stay unchanged
        self.assertIn("title = {A Totally Different Fabricated Title},", annotated_once)
        self.assertIn("doi = {10.9999/does.not.exist}", annotated_once)
        self.assertEqual([r.status for r in results], [r.status for r in results_again])

    def test_cli_json_and_network_error_exit_code_2(self) -> None:
        bib = """
@article{neterr2024,
  author = {Kim, Seo},
  title = {Network Timeout Case},
  year = {2024},
  doi = {10.1000/timeout}
}
"""
        fake = FakeClient({"api.crossref.org": urllib_error.URLError("timed out")})
        with tempfile.TemporaryDirectory() as tmp:
            bib_path = Path(tmp) / "err.bib"
            bib_path.write_text(bib, encoding="utf-8")
            stdout = io.StringIO()
            with (
                patch.object(vc, "HttpClient", return_value=fake),
                patch.object(sys, "stdout", stdout),
            ):
                code = vc.main([str(bib_path), "--json"])
        self.assertEqual(2, code)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(1, payload["summary"]["error"])
        self.assertEqual("error", payload["entries"][0]["status"])

    def test_missing_file_returns_exit_code_2(self) -> None:
        stderr = io.StringIO()
        with patch.object(sys, "stderr", stderr):
            code = vc.main(["/nonexistent/path/missing.bib"])
        self.assertEqual(2, code)
        self.assertIn("file not found", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
