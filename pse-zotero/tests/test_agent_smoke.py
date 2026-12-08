import os
from pathlib import Path
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
from scripts.agent_smoke import run_smoke


@pytest.mark.live
def test_public_cli_agent_contract_is_read_only():
    from corpus_paths import WIKI_ROOT

    result = run_smoke(
        WIKI_ROOT,
        REPO_ROOT / "benchmarks/agent_tasks.json",
        task_limit=1,
    )

    assert result["summary"] == {
        "all_read_only": True,
        "full_pdf_reads": 0,
        "passed_count": 1,
        "repository_writes": False,
        "task_count": 1,
        "zotero_mutation": False,
    }


def test_installed_cli_resolves_packaged_schema_outside_checkout(tmp_path):
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    for alias in ("pse-zotero", "zotero-companion"):
        completed = subprocess.run(
            [
                "uv",
                "run",
                "--isolated",
                "--with",
                str(REPO_ROOT),
                "--directory",
                str(tmp_path),
                alias,
                "--help",
            ],
            cwd=tmp_path,
            env=environment,
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr
        assert "wiki-context" in completed.stdout

    assets = subprocess.run(
        [
            "uv",
            "run",
            "--isolated",
            "--with",
            str(REPO_ROOT),
            "--directory",
            str(tmp_path),
            "python",
            "-c",
            (
                "from importlib.resources import files; "
                "schemas = files('zotero_companion').joinpath('schemas/json'); "
                "assert all(schemas.joinpath(f'{name}.schema.json').is_file() for name in "
                "('knowledge-record', 'project-manifest', 'relation', 'release-manifest'))"
            ),
        ],
        cwd=tmp_path,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    assert assets.returncode == 0, assets.stderr


@pytest.mark.parametrize("command", [
    "schema-validate", "data-catalog", "data-query", "data-search",
    "data-register", "data-select", "registry-migrate",
])
def test_retired_registry_commands_are_invalid_choices(monkeypatch, capsys, command):
    from zotero_companion import cli

    monkeypatch.setattr(sys, "argv", ["pse-zotero", command, "--json"])
    with pytest.raises(SystemExit) as failure:
        cli.main()
    assert failure.value.code == 2
    assert f"invalid choice: '{command}'" in capsys.readouterr().err
