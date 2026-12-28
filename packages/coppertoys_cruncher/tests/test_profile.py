import json

import pytest
from coppertoys_cruncher._cli import main


def test_lint_and_invalid(tmp_path, capsys):
    path = tmp_path / "DESIGN.md"
    path.write_text("## Overview\nRead this.")
    assert main(["profile", "lint", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "valid"
    path.write_text("`@missing.json`")
    assert main(["profile", "lint", str(path)]) == 2
    assert "missing.json" in capsys.readouterr().out
    assert main(["profile", "lint", str(path), "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "invalid"


def test_read_only(capsys):
    with pytest.raises(SystemExit):
        main(["profile", "--help"])
    text = capsys.readouterr().out
    assert "lint" in text and "apply" not in text
