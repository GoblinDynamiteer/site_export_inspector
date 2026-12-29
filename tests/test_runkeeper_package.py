from __future__ import annotations

import ast
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from export_inspector.runkeeper import formatting, loader, map, models, search


FIXTURES = Path(__file__).parent / "fixtures"
DOMAIN_MODULES = [models, formatting, loader, search, map]


@pytest.mark.parametrize("module", DOMAIN_MODULES, ids=lambda module: module.__name__)
def test_runkeeper_domain_modules_do_not_import_the_cli_or_qt(module) -> None:
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module if isinstance(node, ast.ImportFrom) else alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert not {name for name in imported if name and name.startswith("PySide6")}
    assert "export_inspector.runkeeper.cli" not in imported


def test_runkeeper_package_import_does_not_load_the_cli() -> None:
    code = (
        "import sys\n"
        "from export_inspector import runkeeper\n"
        "import export_inspector.runkeeper.loader\n"
        "runkeeper.format_duration(61)\n"
        "assert 'export_inspector.runkeeper.cli' not in sys.modules\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.parametrize("module", ["export_inspector.runkeeper", "export_inspector.runkeeper.cli"])
def test_runkeeper_runs_as_module(module: str, tmp_path) -> None:
    zip_path = tmp_path / "runkeeper-export.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for name in ("activity.gpx", "measurements.csv", "photos.csv"):
            archive.write(FIXTURES / "runkeeper" / name, name)
    result = subprocess.run(
        [sys.executable, "-W", "error::RuntimeWarning", "-m", module, "show", str(zip_path), "1"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.startswith("Index: 1\n")
    assert result.stderr == ""
