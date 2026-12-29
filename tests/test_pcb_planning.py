"""Exercise portable proposals and independent target measurements on synthetic projects."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from coppertoys import EasyEDAProject, Project, profiles
from coppertoys.profiles import planning
from coppertoys.profiles.review import compare_profile
from test_pcb import board, row, rule
from test_profile_board import sample
from test_profile_intent import _proofs


def _blank(path):
    project = EasyEDAProject.create("Orbit", path)
    project.add_schematic()
    project.add_pcb()
    return project.write_project().project_file


def _edit(path, **values):
    data = json.loads(path.read_text())
    data.update(values)
    path.write_text(json.dumps(data))


def test_starter_and_scoped_decision(tmp_path):
    path = _blank(tmp_path / "Orbit")
    digest = Project.read(path).digest
    draft = tmp_path / "draft"
    first = profiles.plan_pcb(path, destination=draft)
    assert first["profile"] is None and first["status"] == "proposed"
    assert first["proposed"]["pcb"]["layoutPreferences"] == {
        "priority": "compact",
        "powerDistribution": "copper",
    }
    assert first["current"]["layers"] == 2 and "defaults" not in first["current"]
    assert first["proposed"]["stackup"]["copperOz"] == [1, 1]
    assert "decision" not in first["proposed"]["pcb"]
    assert "ordinarySignal" not in json.loads((draft / "easyeda/pcb.json").read_text())
    assert profiles.read_defaults(first["proposed"]["rules"])["via_drill_mil"] == 12
    selected = path.parent.parent / (path.stem + ".design")
    saved = profiles.plan_pcb(
        path, profile=first["output"], destination=selected, approved=first["review_id"]
    )
    assert saved["status"] == "confirmed"
    assert profiles.plan_pcb(path)["status"] == "confirmed"
    assert Project.read(path).digest == digest
    with pytest.raises(ValueError, match="new profile"):
        profiles.plan_pcb(path, destination=selected)
    with pytest.raises(ValueError, match="EPRJ3"):
        profiles.plan_pcb(path, destination=path.parent / "nested")
    rules = selected / "easyeda/rules.json"
    defaults = first["proposed"]["rules"]["defaults"]
    _edit(rules, defaults=dict(defaults, track_mil=7))
    updated = profiles.plan_pcb(path)
    assert updated["status"] == "proposed" and updated["warnings"]
    assert updated["proposed"]["pcb"]["ordinarySignal"]["preferredWidthMil"] == 7
    with pytest.raises(ValueError, match="Stale"):
        profiles.plan_pcb(
            path, approved=first["review_id"], destination=tmp_path / "bad"
        )
    assert not (tmp_path / "bad").exists()
    (path.parent / "extra.txt").write_text("updated")
    assert profiles.plan_pcb(path)["review_id"] != updated["review_id"]


def test_project_priority_and_copy(tmp_path):
    path = _blank(tmp_path / "Orbit")
    doc = profiles.init_profile(
        path.parent.parent, language="de", priority="debug", layers=4
    )
    _edit(
        doc.parent / "easyeda/stackup.json", manufacturer="Example", service="standard"
    )
    (doc.parent / "unrelated").write_text("private")
    old = profiles.load_profile(doc)
    result = profiles.plan_pcb(path, destination=tmp_path / "copy")
    assert result["profile"] == str(doc)
    assert result["proposed"]["pcb"]["layoutPreferences"]["priority"] == "debug"
    assert result["references"] == {}
    assert len(result["proposed"]["stackup"]["copperOz"]) == 4
    assert not (tmp_path / "copy/unrelated").exists()
    assert profiles.schematic_style(profile=result["output"]).language == "de"
    old.verify()
    with pytest.raises(ValueError, match="conflict"):
        profiles.plan_pcb(path, layers=2)
    with pytest.raises(ValueError, match="conflict"):
        profiles.plan_pcb(path, priority="compact")
    override = profiles.init_profile(tmp_path / "other", pcb=True)
    assert (
        profiles.plan_pcb(path, profile=override)["proposed"]["stackup"]["manufacturer"]
        == "JLC"
    )


def test_partial_profile_and_review_only(tmp_path):
    p = board(tmp_path / "source")
    md = tmp_path / "DESIGN.md"
    md.write_text("`@pcb.json`")
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "ordinarySignal": {"preferredWidthMil": 8, "escapeWidthMil": 5},
            }
        )
    )
    result = profiles.plan_pcb(p.manifest, destination=tmp_path / "copy")
    assert result["proposed"]["rules"]["defaults"]["track_mil"] == 8
    assert result["hints"]["usb"] == ["D+", "D-"]
    assert (
        profiles.load_profile(result["output"]).data["sources"]["pcb"]["file"]
        == "pcb.json"
    )
    example = Path(__file__).parents[1] / "examples/design-profile/DESIGN.md"
    with pytest.raises(ValueError, match="capture or draft"):
        profiles.plan_pcb(p.manifest, profile=example)


def test_guard_bad_and_orphan_files(tmp_path):
    path = _blank(tmp_path / "Orbit")
    doc = profiles.init_profile(tmp_path, pcb=True)
    rules = tmp_path / "easyeda/rules.json"
    _edit(rules, minimumAnnularRingMil=4)
    with pytest.raises(ValueError, match="annular|Annular"):
        profiles.plan_pcb(path)
    _edit(rules, minimumAnnularRingMil=3)
    _edit(tmp_path / "easyeda/stackup.json", copperOz=[1, 1, 1, 1])
    with pytest.raises(ValueError, match="role count"):
        profiles.load_profile(doc)
    doc.unlink()
    with pytest.raises(ValueError, match="Link"):
        profiles.plan_pcb(path)


def test_process_cannot_be_approved_when_conflicting(tmp_path):
    path = _blank(tmp_path / "Orbit")
    profiles.init_profile(tmp_path, pcb=True)
    rules = tmp_path / "easyeda/rules.json"
    defaults = json.loads(rules.read_text())["defaults"]
    _edit(rules, defaults=dict(defaults, track_min_mil=3))
    report = profiles.plan_pcb(path)
    assert report["conflicts"] and report["status"] == "conflict"
    with pytest.raises(ValueError, match="conflicting"):
        profiles.plan_pcb(
            path, destination=tmp_path / "new", approved=report["review_id"]
        )
    _edit(rules, defaults=defaults)
    _edit(tmp_path / "easyeda/stackup.json", controlledImpedance=True)
    report = profiles.plan_pcb(path)
    assert report["status"] == "proposed"
    assert any("paid service" in reason for reason in report["pending"])


def test_changing_priority_updates_inherited_ranking_only(tmp_path):
    path = _blank(tmp_path / "Orbit")
    draft = profiles.plan_pcb(path, destination=tmp_path / "draft")
    pcb = tmp_path / "draft/easyeda/pcb.json"
    _edit(pcb, layoutPreferences={"priority": "debug"})
    planned = profiles.plan_pcb(path, profile=draft["output"])
    policy = planned["proposed"]["pcb"]
    assert policy["layoutPreferences"]["powerDistribution"] == "copper"
    assert policy["rankFeasibleLayoutsBy"][0] == "more-accessible-test-points"
    _edit(pcb, rankFeasibleLayoutsBy=[])
    assert (
        profiles.plan_pcb(path, profile=draft["output"])["proposed"]["pcb"][
            "rankFeasibleLayoutsBy"
        ]
        == []
    )


def test_native_observations_do_not_certify_targets(tmp_path, monkeypatch):
    p = board(tmp_path / "source")
    doc = profiles.init_profile(tmp_path, pcb=True)
    capture = sample(p)
    capture.target.update(board=p.board().uuid, pcb=p.board().pcb.uuid)
    monkeypatch.setattr(planning, "capture_board", lambda *a, **kw: capture)
    report = profiles.plan_pcb(p.manifest, native=True)
    assert report["current"]["defaults"]["track_mil"] == 8
    assert report["protected"]["net"]
    diff = compare_profile(profiles.load_profile(doc), capture)
    assert diff["status"] == "incomplete" and not diff["eligible"]
    assert diff["changes"] == report["changes"]
    assert "defaults.track_mil" in {c["field"] for c in diff["changes"]}
    capture.target["pcb"] = "different"
    with pytest.raises(ValueError, match="target changed"):
        profiles.plan_pcb(p.manifest, native=True)


def test_measurements_and_preferences(tmp_path):
    p = board(
        tmp_path / "source",
        row("NET", ("RF",)),
        rule(
            "TRACK",
            "T",
            track={
                "content": [{"layerId": 1, "stroMin": 4, "stroDef": 8, "stroMax": 20}]
            },
        ),
        rule(
            "RADIUS",
            "V",
            minRadius=8,
            defRadius=10,
            maxRadius=16,
            minInner=5,
            defInner=6,
            maxInner=9,
        ),
    )
    doc = profiles.init_profile(tmp_path, priority="debug")
    _edit(
        tmp_path / "easyeda/pcb.json",
        specialNets={"RF": {"kind": "rf", "minimumWidthMil": 7, "impedanceOhm": 50}},
    )
    policy = profiles.load_profile(doc).data["files"]["pcb"]
    good = {
        "name": "A",
        "verified": dict(_proofs(), rules=True, stackup=True),
        "silkscreen": dict(policy["silkscreen"], bottomMirrored=True),
        "layerRolesTopToBottom": policy["layerRolesTopToBottom"],
        "measurements": {
            "accessibleTestPoints": 2,
            "layerChanges": 0,
            "powerDistribution": "traces",
        },
        "routes": [
            {
                "net": "RF",
                "regions": [],
                "layer": 1,
                "widthMil": 7,
                "trackClearanceMil": 6,
                "pourClearanceMil": 6,
                "verified": {"impedanceOhm": 50},
                "via": {
                    "span": [1, 2],
                    "type": "through",
                    "outerMil": 18,
                    "drillMil": 12,
                },
            }
        ],
    }
    other = deepcopy(good)
    other["name"] = "B"
    other["measurements"]["accessibleTestPoints"] = 3
    facts = {"digest": p.digest, "candidates": [good, other]}
    report = profiles.check_intent(doc, p.manifest, facts)
    assert report["ranking"] == ["B", "A"]
    assert report["candidates"]["A"]["preferences"] == ["powerDistribution"]
    route = other["routes"][0]
    route["via"]["drillMil"] = 14
    route["widthMil"] = 6
    route["trackClearanceMil"] = 4
    del route["verified"]
    del route["pourClearanceMil"]
    report = profiles.check_intent(doc, p.manifest, facts)
    assert report["ranking"] == ["A"] and report["status"] == "incomplete"
    assert set(report["candidates"]["B"]["failures"]) == {
        "project annular ring",
        "RF minimum width",
        "project trackClearanceMil",
    }
    assert set(report["candidates"]["B"]["missing"]) == {
        "RF impedance target",
        "pourClearanceMil",
    }


def test_rf_hint_on_empty_board_preserves_explicit_choices(tmp_path):
    path = _blank(tmp_path / "Orbit")
    pcb = path.parent / "pcb" / "PCB1.epcb2"
    with pcb.open("ab") as stream:
        stream.write(row("NET", ("RF_ANT",)).encode())
        stream.write(row("LINE", "outline", layerId=11).encode())
    report = profiles.plan_pcb(path)
    assert report["current"]["layers"] == 2
    assert len(report["proposed"]["stackup"]["copperOz"]) == 4
    assert report["hints"]["rf"] == ["RF_ANT"]
    assert report["proposed"]["pcb"]["specialNets"] == {}
    assert (
        len(profiles.plan_pcb(path, layers=2)["proposed"]["stackup"]["copperOz"]) == 2
    )
    with pcb.open("ab") as stream:
        stream.write(row("LINE", "trace", layerId=1).encode())
    assert len(profiles.plan_pcb(path)["proposed"]["stackup"]["copperOz"]) == 2


def test_native_conflict_snapshot_and_private_evidence(tmp_path, monkeypatch):
    from dataclasses import replace

    p = board(tmp_path / "source", row("NET", ("XTAL_N",)))
    capture = sample(p)
    capture.target.update(board=p.board().uuid, pcb=p.board().pcb.uuid)
    capture = replace(capture, evidence={"session": "private-receipt"})
    monkeypatch.setattr(planning, "capture_board", lambda *a, **kw: capture)
    doc = profiles.init_profile(tmp_path, pcb=True)
    rules = tmp_path / "easyeda/rules.json"
    defaults = json.loads(rules.read_text())["defaults"]
    _edit(
        rules,
        defaults=dict(
            defaults,
            via_min_outer_mil=15,
            via_outer_mil=15,
            via_min_drill_mil=9,
            via_drill_mil=9,
        ),
    )
    r = profiles.plan_pcb(p.manifest, native=True, destination=tmp_path / "draft")
    assert r["nativeEvidence"] == capture.evidence
    assert r["nativeConflicts"] and r["warnings"] and r["requiresNativeChanges"]
    assert not r["conflicts"] and r["status"] == "proposed"
    assert "XTAL_N" in r["hints"]["crystal"]
    rendered = Path(r["output"]).read_text()
    assert "private-receipt" not in rendered
    assert (
        "**Conflict**" in rendered and "XTAL_N" in rendered and "via outer" in rendered
    )
    capture = replace(capture, evidence={"session": "another-receipt"})
    accepted = profiles.plan_pcb(
        p.manifest,
        native=True,
        profile=r["output"],
        approved=r["review_id"],
        destination=tmp_path / "accepted",
    )
    text = Path(accepted["output"]).read_text()
    assert text.count("### PCB review snapshot") == 1 and "**Confirmed**" in text
    assert accepted["nativeConflicts"] == r["nativeConflicts"]
    assert "another-receipt" not in text
    assert profiles.load_profile(doc).data["files"]["pcb"].get("decision") is None


def test_untrusted_net_names_do_not_create_profile_links(tmp_path):
    path = _blank(tmp_path / "Orbit")
    pcb = path.parent / "pcb" / "PCB1.epcb2"
    with pcb.open("ab") as stream:
        stream.write(row("NET", ("RF_`@private.json`",)).encode())
    r = profiles.plan_pcb(path, destination=tmp_path / "draft")
    assert not r["current"]["outlineRecords"]
    assert "No saved board outline" in Path(r["output"]).read_text()
    assert "@private.json" not in Path(r["output"]).read_text()
    assert len(profiles.load_profile(r["output"]).data["hashes"]) == 4


@pytest.mark.parametrize("manufacturer,count", [("Example", 6), ("JLC", 2)])
def test_explicit_nonstarter_process_and_assembly(tmp_path, manufacturer, count):
    path = _blank(tmp_path / "Orbit")
    doc = profiles.init_profile(tmp_path, pcb=True)
    files = doc.parent / "easyeda"
    _edit(
        files / "stackup.json",
        manufacturer=manufacturer,
        service="custom",
        copperOz=[1] * count,
    )
    preferences = {
        "priority": "debug",
        "assemblySides": 2,
        "passivePackages": ["0805", "1206"],
        "powerDistribution": "traces",
    }
    _edit(
        files / "pcb.json",
        layoutPreferences=preferences,
        layerRolesTopToBottom=["signals"] * count,
    )
    defaults = json.loads((files / "rules.json").read_text())["defaults"]
    _edit(files / "rules.json", defaults=dict(defaults, track_min_mil=3))
    plan = profiles.plan_pcb(path, destination=tmp_path / "draft")
    assert plan["status"] == "proposed" and not plan["conflicts"]
    assert any("selected fabrication process" in item for item in plan["pending"])
    assert plan["proposed"]["pcb"]["layoutPreferences"] == preferences
    assert (
        profiles.plan_pcb(path, profile=plan["output"])["review_id"]
        == plan["review_id"]
    )
