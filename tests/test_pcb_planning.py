"""Exercise portable proposals and independent target measurements on synthetic projects."""

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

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


def _comparisons(report):
    rows = {item["field"]: item for item in report["comparison"]}
    assert len(rows) == len(report["comparison"])
    return rows


def test_explain_saved_origins_and_unread_defaults(tmp_path, monkeypatch):
    path = _blank(tmp_path / "Orbit")
    capture = Mock(side_effect=AssertionError("Saved planning must not open Pro"))
    monkeypatch.setattr(planning, "capture_board", capture)
    plain = profiles.plan_pcb(path)
    explained = profiles.plan_pcb(path, explain=True)
    rows = _comparisons(explained)
    assert rows["layers"]["source"] == "saved.layers"
    assert rows["stackThicknessMm"]["origin"] == "starter"
    assert rows["track_mil"] == {
        "field": "track_mil",
        "origin": "starter",
        "source": "rules.defaults.track_mil",
        "scope": "board_defaults",
        "readback": "saved",
        "unit": "mil",
        "target": 5,
        "current": None,
        "relation": "unknown",
        "missing": "board_defaults",
    }
    del explained["comparison"]
    assert explained == plain
    selected = _comparisons(profiles.plan_pcb(path, layers=2, explain=True))
    assert selected["layers"]["origin"] == "option"
    assert selected["layers"]["relation"] == "equal"
    profiles.init_profile(tmp_path, pcb=True)
    profile = _comparisons(profiles.plan_pcb(path, layers=2, explain=True))
    assert profile["layers"]["origin"] == "profile"
    assert profile["track_mil"]["target"] == 5
    assert profile["track_mil"]["origin"] == "profile"
    capture.assert_not_called()
    assert Project.read(path).digest == plain["target"]["digest"]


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


def test_explain_preserves_legacy_rule_receipt_without_consent_to_placement(tmp_path):
    from coppertoys.profiles.references import fingerprint

    path = _blank(tmp_path / "Orbit")
    profiles.init_profile(tmp_path, pcb=True)
    draft = profiles.plan_pcb(path)
    targets = draft["proposed"]
    del targets["pcb"]["placementReview"]
    legacy = fingerprint(
        [
            draft["target"],
            targets,
            draft["current"],
            draft["protected"],
            False,
            draft["hints"],
            sorted(draft["pending"]),
            draft["conflicts"],
            draft["nativeConflicts"],
        ]
    )
    assert legacy != draft["review_id"]
    _edit(
        tmp_path / "easyeda/pcb.json", decision={"reviewId": legacy, **draft["target"]}
    )
    plan = profiles.plan_pcb(path, explain=True)
    assert plan["status"] == "confirmed" and plan["review_id"] == legacy
    del plan["comparison"]
    assert plan == profiles.plan_pcb(path)
    facts = {
        "target": draft["target"],
        "outlineMm": [[0, 0], [25, 0], [25, 10], [0, 10]],
        "parts": {"R1": [4, 3, 0, "top"]},
    }
    assert profiles.review_placement(path, facts)["status"] == "pending"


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
    explained = profiles.plan_pcb(p.manifest, explain=True)
    assert "routingPreferences" not in explained["proposed"]["pcb"]
    rows = _comparisons(explained)
    assert rows["track_mil"]["origin"] == "derived"
    assert rows["track_mil"]["source"] == "pcb.ordinarySignal.preferredWidthMil"
    assert rows["track_min_mil"]["source"] == "pcb.ordinarySignal.escapeWidthMil"
    assert rows["via_outer_mil"]["origin"] == "starter"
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
    layers = _comparisons(profiles.plan_pcb(path, explain=True))["layers"]
    assert layers["origin"] == "derived" and layers["source"] == "hints.rf"
    assert layers["relation"] == "different"
    assert report["proposed"]["pcb"]["specialNets"] == {}
    assert (
        len(profiles.plan_pcb(path, layers=2)["proposed"]["stackup"]["copperOz"]) == 2
    )
    with pcb.open("ab") as stream:
        stream.write(row("LINE", "trace", layerId=1).encode())
    assert len(profiles.plan_pcb(path)["proposed"]["stackup"]["copperOz"]) == 2


def test_native_conflict_snapshot_and_private_evidence(tmp_path, monkeypatch):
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
    explained = profiles.plan_pcb(
        p.manifest,
        native=True,
        profile=r["output"],
        approved=r["review_id"],
        destination=tmp_path / "explained",
        explain=True,
    )
    rows = _comparisons(explained)
    assert rows["via_outer_mil"] == {
        "field": "via_outer_mil",
        "origin": "profile",
        "source": "rules.defaults.via_outer_mil",
        "scope": "board_defaults",
        "readback": "native",
        "unit": "mil",
        "target": 15,
        "current": 20,
        "minimum": 16,
        "maximum": 80,
        "relation": "below_minimum",
    }
    assert rows["via_drill_mil"]["relation"] == "below_minimum"
    assert explained["status"] == "confirmed"
    assert "decision" not in explained["proposed"]["pcb"]["placementReview"]

    def files(result):
        root = Path(result.pop("output")).parent
        return {
            f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()
        }

    del explained["comparison"]
    assert files(explained) == files(accepted)
    assert explained == accepted


def test_explain_native_defaults_limits_and_protected_scopes(tmp_path, monkeypatch):
    p = board(tmp_path / "source")
    capture = sample(p, "mm")
    capture.target.update(board=p.board().uuid, pcb=p.board().pcb.uuid)
    capture.value("region").append({"name": "RF", "Track": "wide"})
    read = Mock(return_value=capture)
    monkeypatch.setattr(planning, "capture_board", read)
    profiles.init_profile(tmp_path, pcb=True)
    _edit(
        tmp_path / "easyeda/stackup.json", dielectrics=[{"thicknessMm": 1.48, "er": 4}]
    )
    planned = profiles.plan_pcb(p.manifest, native=True, explain=True)
    read.assert_called_once()
    rows = _comparisons(planned)
    assert planned["protected"]["region"] == [{"name": "RF", "Track": "wide"}]
    assert planned["protected"]["net"][0]["Track"] == "wide"
    assert {item["scope"] for item in rows.values()} == {"board_defaults", "stackup"}
    track = rows["track_mil"]
    assert track["unit"] == "mil" and track["relation"] == "different"
    assert (track["minimum"], track["current"], track["maximum"]) == (4, 8, 100)
    assert track["target"] == 5 and not planned["nativeConflicts"]
    assert rows["via_drill_mil"]["relation"] == "equal"
    assert rows["track_clearance_mil"]["relation"] == "equal"
    assert rows["pour_clearance_mil"]["relation"] == "different"
    assert rows["pour_clearance_mil"]["current"] == 9
    assert rows["smd_connection"]["unit"] is None
    assert rows["stackThicknessMm"]["current"] == pytest.approx(1.56972)
    gap = rows["dielectricMm"]
    assert gap["relation"] == "different" and gap["unit"] == "mm"
    assert gap["current"] == pytest.approx([1.4986]) and gap["target"] == [1.48]

    rules = tmp_path / "easyeda/rules.json"
    defaults = json.loads(rules.read_text())["defaults"]
    _edit(
        rules,
        defaults=dict(defaults, track_mil=101, via_outer_mil=81, via_drill_mil=41),
    )
    conflict = profiles.plan_pcb(p.manifest, native=True, explain=True)
    rows = _comparisons(conflict)
    for key in ("track_mil", "via_outer_mil", "via_drill_mil"):
        assert rows[key]["relation"] == "above_maximum"
    assert conflict["status"] == "conflict" and not conflict["nativeConflicts"]
    del conflict["comparison"]
    assert conflict == profiles.plan_pcb(p.manifest, native=True)
    with pytest.raises(ValueError):
        profiles.plan_pcb(
            p.manifest,
            native=True,
            explain=True,
            approved=conflict["review_id"],
            destination=tmp_path / "bad",
        )
    assert not (tmp_path / "bad").exists()


def test_explain_missing_native_scopes_and_stale_decision(tmp_path, monkeypatch):
    p = board(tmp_path / "source")
    capture = sample(p)
    capture.target.update(board=p.board().uuid, pcb=p.board().pcb.uuid)
    monkeypatch.setattr(planning, "capture_board", lambda *a, **kw: capture)
    key = profiles.plan_pcb(p.manifest, native=True)["review_id"]
    for scope in ("configuration", "stackup", "region"):
        capture.scopes[scope] = {"status": "missing"}
    report = profiles.plan_pcb(p.manifest, native=True, explain=True)
    rows = _comparisons(report)
    assert rows["layers"]["readback"] == "saved"
    assert rows["stackThicknessMm"]["missing"] == "stackup"
    assert rows["track_mil"]["readback"] == "native"
    assert rows["track_mil"]["missing"] == "board_defaults"
    assert rows["track_mil"]["relation"] == "unknown"
    assert "minimum" not in rows["track_mil"] and "maximum" not in rows["track_mil"]
    assert "region: missing target readback" in report["pending"]
    assert report["requiresNativeChanges"] is None
    with pytest.raises(ValueError):
        profiles.plan_pcb(
            p.manifest,
            native=True,
            explain=True,
            approved=key,
            destination=tmp_path / "bad",
        )
    assert not (tmp_path / "bad").exists()


def test_mixed_clearances_preserve_only_independent_size_evidence(
    tmp_path, monkeypatch
):
    p = board(tmp_path / "source")
    capture = sample(p, "mm")
    capture.target.update(board=p.board().uuid, pcb=p.board().pcb.uuid)
    config = capture.value("configuration")["config"]
    spacing = config["Spacing"]["Safe Spacing"]["safe"]["tables"]["1"]["content"]
    spacing[1][0] = 0.2
    config["Physics"]["Track"]["t"]["form"]["data"]["1"]["minValue"] = 0.1524
    capture.value("region").append({"name": "RF", "Track": "wide"})
    read = Mock(return_value=capture)
    monkeypatch.setattr(planning, "capture_board", read)
    plain = profiles.plan_pcb(p.manifest, native=True)
    assert "defaults" not in plain["current"] and not plain["nativeConflicts"]
    read.reset_mock()
    explained = profiles.plan_pcb(p.manifest, native=True, explain=True)
    read.assert_called_once()
    rows = _comparisons(explained)
    assert rows["track_clearance_mil"]["relation"] == "unknown"
    assert rows["track_min_mil"]["current"] == 6
    track = rows["track_mil"]
    assert track["partial"] and track["relation"] == "below_minimum"
    assert (track["minimum"], track["current"], track["maximum"]) == (6, 8, 100)
    assert rows["via_outer_mil"]["partial"] and rows["via_outer_mil"]["current"] == 20
    assert rows["via_drill_mil"]["relation"] == "equal"
    assert rows["via_drill_mil"]["maximum"] == 40
    assert explained["requiresNativeChanges"] is None
    assert explained["protected"]["region"] == [{"name": "RF", "Track": "wide"}]
    del explained["comparison"]
    assert explained == plain

    read.return_value = replace(capture, issues=("configuration: conflicting limits",))
    rejected = profiles.plan_pcb(p.manifest, native=True, explain=True)
    track = _comparisons(rejected)["track_mil"]
    assert track["relation"] == "unknown" and track["current"] is None
    assert "minimum" not in track and "partial" not in track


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
