import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "name",
    "integrity ingest features models conformal geo harm routing dispatch placement mentat".split(),
)
def test_python_subpackage_imports(name: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", f"import arrakis.{name}"],
        check=False,
        capture_output=True,
        env={**os.environ, "PYTHONPATH": str(Path("engine").resolve())},
    )
    assert result.returncode == 0, result.stderr.decode()


@pytest.mark.parametrize(
    ("tags", "expected"),
    [(["verification"], True), ([], False)],
    ids=["verification-output-passes", "untagged-output-fails"],
)
def test_notebook_checker_output_policy(tmp_path, tags: list[str], expected: bool) -> None:
    notebook = {"cells": [{"cell_type": "code", "outputs": [{"output_type": "stream"}], "metadata": {"tags": tags}}]}
    path = tmp_path / "tiny.ipynb"
    path.write_text(json.dumps(notebook), encoding="utf-8")
    from tools.check_notebooks import check

    assert check(path) is expected
