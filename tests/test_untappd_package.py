from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

from export_inspector.untappd import checkins


FIXTURES = Path(__file__).parent / "fixtures"
UNTAPPD_JSON = FIXTURES / "untappd" / "checkins_multi.json"


def test_untappd_checkins_does_not_import_the_cli_or_qt() -> None:
    tree = ast.parse(Path(checkins.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module if isinstance(node, ast.ImportFrom) else alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert not {name for name in imported if name and name.startswith(("PySide6", "export_inspector"))}


def test_untappd_package_import_does_not_load_the_cli() -> None:
    code = (
        "import sys\n"
        "from export_inspector import untappd\n"
        "import export_inspector.untappd.checkins\n"
        "assert 'export_inspector.untappd.cli' not in sys.modules\n"
        "untappd.normalize_text('x')\n"
        "assert 'export_inspector.untappd.cli' not in sys.modules\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.parametrize("module", ["export_inspector.untappd", "export_inspector.untappd.cli"])
def test_untappd_runs_as_module(module: str) -> None:
    result = subprocess.run(
        [sys.executable, "-W", "error::RuntimeWarning", "-m", module, "show", str(UNTAPPD_JSON), "1"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.startswith("Beer: ")
    assert result.stderr == ""
