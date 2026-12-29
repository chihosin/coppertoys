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


def test_init_and_offline_project(tmp_path, capsys):
    from coppertoys import EasyEDAProject

    workspace = tmp_path / "design"
    args = ["profile", "init", str(workspace), "--json"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["output"] == str(workspace / "DESIGN.md")
    assert main(args) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "invalid"
    assert main(["profile", "lint", str(workspace / "DESIGN.md"), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["warnings"] == []
    schema = workspace / "easyeda/schematic.json"
    schema.write_text(schema.read_text().replace('"A4"', '"A3"'))
    assert (
        main(
            [
                "project",
                "create",
                "--name",
                "Orbit",
                "--dir",
                str(workspace),
                "--sheet-name",
                "Power",
                "--topic",
                "DC",
                "--section",
                "Input",
                "J1",
                "--section",
                "Output",
                "3V3",
                "--language",
                "de",
                "--drawn-by",
                "Demo",
                "--checked-by",
                "Check",
                "--approved-by",
                "Review",
                "--document-number",
                "S-001",
                "--date",
                "2026-01-01",
                "--company",
                "Lab",
                "--rev",
                "B",
            ]
        )
        == 0
    )
    info = json.loads(capsys.readouterr().out)
    assert info["native_reopen"] is False
    project = EasyEDAProject.from_file(info["path"])
    assert project.schematic.paper.size == "A3"
    title = project.schematic.title_block
    assert title.rev == "B"
    assert (title.drawn_by, title.checked_by, title.approved_by) == (
        "Demo",
        "Check",
        "Review",
    )
    assert (title.document_number, title.date, title.company) == (
        "S-001",
        "2026-01-01",
        "Lab",
    )
    svg = project.schematic.draw_page().svg
    assert "GEZEICHNET" in svg and "DATEI" in svg
    assert all(v in svg for v in ("Power", "DC", "01   Input", "02   Output", "3V3"))
    assert project.digest == info["project_sha256"]
    assert {p.name for p in (workspace / "easyeda").iterdir()} == {
        "schematic.json",
        "schematic-layout.json",
    }


def test_init_current_directory(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["profile", "init"]) == 0
    assert capsys.readouterr().out.count("DESIGN.md") == 1
    assert (tmp_path / "DESIGN.md").is_file()
    assert (tmp_path / "easyeda/schematic.json").is_file()


def test_template_metadata_updates_visible_styled_fields(tmp_path, capsys):
    from coppertoys import EasyEDADesign

    assert (
        main(
            [
                "project",
                "create",
                "--name",
                "Source",
                "--dir",
                str(tmp_path),
                "--company",
                "Example",
                "--rev",
                "A",
            ]
        )
        == 0
    )
    src = json.loads(capsys.readouterr().out)
    assert (
        main(
            [
                "project",
                "create",
                "--name",
                "Next",
                "--dir",
                str(tmp_path),
                "--template",
                src["path"],
                "--digest",
                src["project_sha256"],
                "--company",
                "Lab",
                "--rev",
                "B",
            ]
        )
        == 0
    )
    copy = json.loads(capsys.readouterr().out)
    page = EasyEDADesign.from_file(copy["path"]).top_schematic
    assert (page.title_block.company, page.title_block.rev) == ("Lab", "B")
    svg = page.draw_page().svg
    assert ">Lab<" in svg and ">B<" in svg
    assert EasyEDADesign.from_file(src["path"]).project.digest == src["project_sha256"]
