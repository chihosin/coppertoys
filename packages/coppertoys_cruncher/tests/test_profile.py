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


def test_pcb_plan(tmp_path, capsys):
    from coppertoys import EasyEDAProject

    project = EasyEDAProject.create("Orbit", tmp_path / "Orbit")
    project.add_schematic()
    project.add_pcb()
    path = project.write_project().project_file
    assert (
        main(
            [
                "profile",
                "init",
                str(tmp_path),
                "--pcb",
                "--layers",
                "4",
                "--priority",
                "debug",
            ]
        )
        == 0
    )
    capsys.readouterr()
    args = ["profile", "plan", "--path", str(path)]
    assert main(args) == 0
    text = capsys.readouterr().out
    assert "4 layers" in text and "debug" in text and "18/12" in text
    assert main([*args, "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["status"] == "proposed" and d["readback"] == "saved"
    assert (
        main(
            [
                *args,
                "--json",
                "--approve",
                d["review_id"],
                "--out",
                str(tmp_path / "accepted"),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "confirmed"
    assert main([*args, "--layers", "2"]) == 2


def test_placement_review(tmp_path, capsys):
    from coppertoys import EasyEDAProject, profiles

    project = EasyEDAProject.create("Orbit", tmp_path / "Orbit")
    project.add_schematic()
    project.add_pcb()
    path = project.write_project().project_file
    profiles.init_profile(tmp_path, pcb=True)
    plan = profiles.plan_pcb(path)
    facts = tmp_path / "placement.json"
    data = {
        "target": plan["target"],
        "outlineMm": [[0, 0], [2, 0], [0, 2]],
        "parts": {"J1": [1, 0, 90, "bottom"]},
    }
    facts.write_text(json.dumps(data))
    args = ["profile", "placement", "--path", str(path), "--facts", str(facts)]
    assert main(args) == 4
    assert "wait for the user" in capsys.readouterr().out
    assert main([*args, "--json"]) == 4
    first = json.loads(capsys.readouterr().out)
    assert first["requiresPlacementReview"] and first["fixedRefs"] == ["J1"]
    out = tmp_path / "confirmed"
    record = [*args, "--approve", first["review_id"], "--out", str(out), "--json"]
    data["parts"]["J1"][2] = 0
    facts.write_text(json.dumps(data))
    assert main(record) == 2
    assert "Stale" in json.loads(capsys.readouterr().out)["reason"] and not out.exists()
    data["parts"]["J1"][2] = 90
    facts.write_text(json.dumps(data))
    assert main(record) == 0
    accepted = json.loads(capsys.readouterr().out)
    assert accepted["status"] == "confirmed"
    assert main([*args, "--profile", accepted["output"]]) == 0
    assert "wait for the user" not in capsys.readouterr().out
    assert main(record) == 2


def test_explain_plan_preserves_intent(fab_board, capsys):
    from coppertoys import profiles

    args = ["profile", "plan", "--path", str(fab_board)]
    assert main([*args, "--json"]) == 0
    original = json.loads(capsys.readouterr().out)
    assert "comparison" not in original
    assert main([*args, "--explain", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == json.loads(json.dumps(profiles.plan_pcb(fab_board, explain=True)))
    rows = {item["field"]: item for item in report.pop("comparison")}
    assert report == original
    assert rows["via_outer_mil"]["relation"] == "unknown"
    assert rows["layers"]["current"] == 2
    assert main([*args, "--explain"]) == 0
    text = capsys.readouterr().out
    assert "via_outer_mil" in text and "saved unknown" in text


def test_explain_scoped_facts(fab_board, tmp_path, capsys):
    from coppertoys import Project, profiles

    document = profiles.init_profile(tmp_path, pcb=True)
    facts = tmp_path / "facts.json"
    facts.write_text(
        json.dumps(
            {
                "digest": Project.read(fab_board).digest,
                "candidates": [
                    {
                        "name": "First",
                        "routes": [
                            {"net": "n", "layer": 1, "regions": [], "widthMil": 5},
                            {"net": "n", "layer": 1, "widthMil": 8},
                        ],
                    }
                ],
            }
        )
    )
    args = ["profile", "check", str(document), "--path", str(fab_board)]
    assert main([*args, "--scope", "schematic", "--explain"]) == 2
    assert "--explain requires PCB" in capsys.readouterr().out
    args += ["--scope", "pcb", "--facts", str(facts)]
    assert main([*args, "--json"]) == 4
    original = json.loads(capsys.readouterr().out)
    assert main([*args, "--json", "--explain"]) == 4
    report = json.loads(capsys.readouterr().out)
    expected = profiles.check_intent(document, fab_board, facts, explain=True)
    assert report == json.loads(json.dumps(expected))
    rows = report["candidates"]["First"].pop("comparison")
    assert {r["route"] for r in rows if r["field"] == "widthMil"} == {0, 1}
    assert report == original
    assert main([*args, "--explain"]) == 4
    text = capsys.readouterr().out
    assert "route 0 n layer 1" in text and "route 1 context unknown" in text


def test_profile_failure_only_shares_desktop_context(monkeypatch, capsys):
    from coppertoys import EasyEDAError, profiles

    def refuse(*args, **kwargs):
        error = EasyEDAError("BRIDGE_NOT_READY", "Bridge unavailable")
        error.diagnostics = {
            "stage": "open",
            "attempts": 1,
            "session_acquired": False,
            "session": "private-session",
            "native": {"path": "private-project"},
        }
        raise error

    monkeypatch.setattr(profiles, "plan_pcb", refuse)
    args = ["profile", "plan", "--path", "unused.eprj3"]
    assert main([*args, "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report == {
        "status": "failed",
        "code": "BRIDGE_NOT_READY",
        "reason": "Bridge unavailable",
        "diagnostics": {"stage": "open", "attempts": 1, "session_acquired": False},
    }
    assert main(args) == 1
    text = capsys.readouterr().out
    assert "stage=open" in text and "private-" not in text


def test_declared_pair_distinct_from_route_peer():
    from coppertoys_cruncher.profile import _comparison

    rule = {
        "scope": {"net": "P", "peer": "X", "regions": []},
        "layer": 1,
        "pairs": {"USB": {"nets": ["P", "N"], "rule": {"rule": "USB-only"}}},
    }
    row = {
        "kind": "limit",
        "rule_source": "saved",
        "rule": "DIFFER_ENTAIL",
        "source": "submitted_facts",
        "field": "widthMil",
        "route": 0,
        "context": 0,
        "pair": "USB",
        "observed": 6,
        "minimum": 8,
        "unit": "mil",
        "relation": "below_minimum",
    }
    text = _comparison(row, [rule])
    assert "pair USB P/N rule USB-only" in text
    assert "peer X" not in text and "minimum 8 mil" in text


def test_profile_validation_retains_identity_diagnostics(monkeypatch, capsys):
    from coppertoys import profiles

    expected = {"stage": "identity", "cleanup": "failed"}

    class Mismatch(ValueError):
        desktop_context = expected

    def reject(*args, **kwargs):
        raise Mismatch("Target mismatch")

    monkeypatch.setattr(profiles, "plan_pcb", reject)
    assert main(["profile", "plan", "--path", "unused.eprj3", "--json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "invalid"
    assert report["diagnostics"] == expected
