"""Read-only consequences for historical review and manufacturing evidence."""

import hashlib
import json
from copy import deepcopy
from shutil import copytree

import pytest
from coppertoys import EasyEDADesign, inspection, profiles
from test_circuit_requirements import circuit, pair, request, track
from test_pcb import board, row, rule
from test_pcb_planning import _blank, _edit
from test_schematic import line


def compare(a, b):
    return EasyEDADesign.from_file(a).compare_revision(EasyEDADesign.from_file(b))


def test_reference_plane_can_affect_a_neighboring_pair(tmp_path):
    a = circuit(tmp_path / "a", line("POURED", "zone-9", layerId=15, netName="GND"))
    b = circuit(tmp_path / "b")
    diff = compare(a, b)
    bound = profiles.resolve_requirements(a, [pair("pair-2")])
    assert not bound["unresolved"]
    original = deepcopy((diff, bound))
    result = inspection.change_impact(diff, requirements=bound)
    (plane,) = [i for i in result["impacts"] if i["change"] == "copper"]
    assert plane["subject"]["id"] == "zone-9" and plane["layers"] == [15]
    assert plane["affected"] == ["pair-2"] and plane["direct"] == []
    assert {"reference_coverage", "inner_artwork", "refill"} <= set(plane["recheck"])
    assert plane["dependency"] and plane["reason"]
    assert any("neighbor" in item["reason"] for item in result["unresolved"])
    assert (diff, bound) == original
    assert json.loads(json.dumps(result)) == result
    assert result["approval"] is None
    bound["requirements"].clear()
    with pytest.raises(ValueError):
        inspection.change_impact(diff, requirements=bound)


def test_external_changes_with_identical_board(tmp_path):
    project = board(
        tmp_path / "project", rule("NET_LENGTH_TOLERANCE", "t", netLengthTolerance=5)
    ).manifest
    diff = compare(project, project)
    a = {"name": "proto", "parts": {"U1": {"fit": "smt"}}}
    b = {"name": "proto", "parts": {"U1": {"fit": "dnp"}}}
    path = tmp_path / "variant.json"
    path.write_text(json.dumps(a))
    replay = inspection.change_impact(diff, variants=(path, a))
    assert not replay["impacts"] and not replay["recheck"] and not replay["unresolved"]
    fit = inspection.change_impact(diff, variants=(path, b))
    assert {
        "bom",
        "placement",
        "paste",
        "fit",
        "access",
        "path",
        "assembly",
        "package",
    } <= set(fit["recheck"])
    assert fit["impacts"][0]["subject"] == {"ref": "U1"}
    assert "native" not in fit["recheck"]
    process = inspection.change_impact(
        diff, processes=({"revision": "a"}, {"revision": "b"})
    )
    assert {"process", "dfm", "package"} <= set(process["recheck"])
    assert not {"placement", "native", "path"}.intersection(process["recheck"])
    missing = inspection.change_impact(diff, processes=({"revision": "a"}, None))
    assert missing["unresolved"][0]["side"] == "after"


def test_historical_scope_and_misbound_current_receipts(tmp_path):
    a = board(tmp_path / "a", row("STRING", "s", layerId=3, value="ABC")).manifest
    b = board(tmp_path / "b", row("STRING", "s", layerId=3, value="XYZ")).manifest
    diff = compare(a, b)
    before = inspection.summarize_delivery(
        {
            "schema": "application-check/1",
            "project_sha256": diff["before"]["project_sha256"],
            "status": "failed",
            "failed": ["artwork"],
            "missing": [],
            "warnings": [],
            "native": {"sha256": "c" * 64, "pcb": "P"},
            "film_receipt": {"sha256": "e" * 64},
        },
        required=["assembly", "artwork"],
    )
    report = inspection.change_impact(diff, delivery=before)
    assert {
        "legend",
        "openings",
        "artwork",
        "assembly",
        "native",
        "reopen",
        "package",
    } <= set(report["recheck"])
    assert "placement" not in report["recheck"]
    assert report["historical"]["delivery"]["status"] == "failed"
    with pytest.raises(ValueError):
        inspection.change_impact(diff, delivery=(before, before))
    with pytest.raises(ValueError):
        inspection.change_impact(
            diff,
            delivery=dict(before, evidence=dict(before["evidence"], board="wrong")),
        )
    diff["before"]["native_check_sha256"] = "d" * 64
    with pytest.raises(ValueError):
        inspection.change_impact(diff, delivery=before)
    del diff["before"]["native_check_sha256"]
    with pytest.raises(ValueError):
        inspection.change_impact(
            diff, delivery=dict(before, evidence=dict(before["evidence"], pcb="other"))
        )
    diff["rules"]["evidence"]["final"] = "c" * 64
    with pytest.raises(ValueError):
        inspection.change_impact(diff)


def test_unknown_identity_never_implies_no_change(tmp_path):
    a = board(tmp_path / "a").manifest
    b = board(tmp_path / "b", row("UNRECOGNIZED", "opaque", value=True)).manifest
    diff = compare(a, b)
    report = inspection.change_impact(diff)
    assert report["unresolved"]
    assert {
        "manual_comparison",
        "assembly",
        "placement",
        "path",
        "process",
        "artwork",
    } <= set(report["recheck"])
    diff = compare(a, a)
    diff["unresolved"] = [{"side": "after", "reason": "ambiguous connector"}]
    report = inspection.change_impact(diff)
    assert "manual_comparison" in report["recheck"]
    assert diff["unresolved"][0] in report["unresolved"]


def test_fixed_connector_and_renamed_net(tmp_path):
    a = board(tmp_path / "a").manifest
    b = copytree(a.parent, tmp_path / "b") / a.name
    path = b.parent / "b.epcb2"
    path.write_bytes(
        path.read_bytes().replace(b'"x":-50', b'"x":-20', 1).replace(b"D+", b"DP")
    )
    diff = EasyEDADesign.from_file(a).compare_revision(EasyEDADesign.from_file(b))
    placement = {
        "operation": "placement",
        "status": "confirmed",
        "fixedRefs": ["U1"],
        "adjustableMm": {},
        "target": {
            "board": "B",
            "pcb": "P",
            "digest": diff["before"]["project_sha256"],
        },
        "review_id": "c" * 64,
    }
    report = inspection.change_impact(diff, placement=placement)
    assert {
        "placement",
        "mating",
        "escape",
        "nets",
        "path",
        "nearby_copper",
        "rule_selection",
    } <= set(report["recheck"])
    assert any(
        "fixed" in r["reason"] and "U1" in r["reason"] for r in report["impacts"]
    )
    assert any(i["change"] == "net" for i in report["impacts"])
    with pytest.raises(ValueError):
        inspection.change_impact(diff, placement=(placement, placement))


@pytest.fixture
def reviewed(tmp_path):
    path = _blank(tmp_path / "Orbit")
    plan = profiles.plan_pcb(path)
    doc = profiles.plan_pcb(
        path, destination=tmp_path / "base", approved=plan["review_id"]
    )["output"]
    facts = {
        "target": plan["target"],
        "outlineMm": [[0, 0], [10, 0], [10, 10]],
        "parts": {"J1": [2, 1, 90, "top"], "R1": [2, 0, 0, "top"]},
        "adjustableMm": {"R1": 0.25},
    }
    first = profiles.review_placement(path, facts, profile=doc)
    old = profiles.review_placement(
        path,
        facts,
        profile=doc,
        approved=first["review_id"],
        destination=tmp_path / "old",
    )["output"]
    design = EasyEDADesign.from_file(path)
    diff = design.compare_revision(design)
    decision = profiles.review_placement(path, facts, profile=old)
    new = copytree(tmp_path / "old", tmp_path / "new") / "DESIGN.md"
    return path, facts, old, new, diff, decision


@pytest.mark.parametrize("target", ["placement", "rules"])
@pytest.mark.parametrize("remove", [True, False])
def test_changed_decision_reopens_only_its_own_review(reviewed, target, remove):
    path, facts, old, new, diff, decision = reviewed
    file = new.parent / "easyeda/pcb.json"
    data = json.loads(file.read_bytes())
    section = data["placementReview"] if target == "placement" else data
    if remove:
        del section["decision"]
    else:
        section["decision"]["reviewId"] = "0" * 64
    file.write_text(json.dumps(data))
    assert profiles.review_placement(path, facts, profile=new)[
        "requiresPlacementReview"
    ] == (target == "placement")
    assert (profiles.plan_pcb(path, profile=new)["status"] == "proposed") == (
        target == "rules"
    )
    report = inspection.change_impact(diff, placement=decision, profiles=(old, new))
    assert report["recheck"] == [target]


@pytest.mark.parametrize(
    "settings",
    [
        {"preferCenteredPadEntry": False},
        {"style": "orthogonal-45", "netStyles": {"RF": "rounded-45-90"}},
    ],
)
def test_routing_reminder_preserves_placement_and_rule_targets(reviewed, settings):
    path, facts, old, new, diff, decision = reviewed
    _edit(
        new.parent / "easyeda/pcb.json",
        routingPreferences=settings,
    )
    result = inspection.change_impact(diff, placement=decision, profiles=(old, new))
    assert result["recheck"] == ["routing_preferences"]
    assert profiles.review_placement(path, facts, profile=new)["status"] == "confirmed"
    assert profiles.plan_pcb(path, profile=new)["status"] == "confirmed"
    adjusted = deepcopy(facts)
    for displacement, requires_review in ((0.2, False), (0.3, True)):
        adjusted["parts"]["R1"][0] = 2 + displacement
        current = profiles.review_placement(path, adjusted, profile=new)
        impacts = inspection.change_impact(diff, placement=(decision, current))
        assert ("placement" in impacts["recheck"]) == requires_review
        assert "escape" in impacts["recheck"]
    _edit(new.parent / "easyeda/stackup.json", thicknessMm=1.2)
    result = inspection.change_impact(diff, placement=decision, profiles=(old, new))
    assert {"placement", "rules", "process", "reference_coverage"} <= set(
        result["recheck"]
    )


def test_changed_request_and_stale_variant(tmp_path):
    a = circuit(tmp_path / "board")
    variant = {
        "name": "proto",
        "parts": {"C1": {"fit": "manual"}, "U1": {"fit": "manual"}},
    }
    diff = compare(a, a)
    old = profiles.resolve_requirements(a, [pair(), request()], variant=variant)
    new = profiles.resolve_requirements(
        a, [pair(), request(source="rev B")], variant=variant
    )
    report = inspection.change_impact(diff, requirements=(old, new))
    (changed,) = [i for i in report["impacts"] if i["change"] == "requirement"]
    assert changed["affected"] == ["path"]
    with pytest.raises(ValueError):
        inspection.change_impact(
            diff,
            requirements=(old, new),
            variants=(variant, dict(variant, name="wrong")),
        )


def test_direct_copper_and_changed_variant_bytes(tmp_path):
    a = circuit(tmp_path / "a", track("stub", "N", 10, -40, 10, -50))
    b = circuit(tmp_path / "b")
    diff = compare(a, b)
    bound = profiles.resolve_requirements(a, [pair(), request()])
    variant = {
        "name": "prototype",
        "parts": {"U1": {"fit": "manual"}, "C1": {"fit": "manual"}},
    }
    path = tmp_path / "variant.json"
    path.write_text(json.dumps(variant))
    summary = inspection.summarize_delivery(
        {
            "schema": "application-check/1",
            "project_sha256": diff["before"]["project_sha256"],
            "native": {"pcb": "pcb", "sha256": "c" * 64},
            "variant": {
                "name": variant["name"],
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            },
            "failed": [],
            "warnings": [],
            "missing": [],
            "status": "measured",
        },
        required=["assembly"],
    )
    report = inspection.change_impact(
        diff, requirements=bound, delivery=summary, variants=(variant, variant)
    )
    (stub,) = [i for i in report["impacts"] if i["change"] == "copper"]
    assert stub["direct"] == ["pair"] and stub["affected"] == ["pair", "path"]
    assert any("variant file" in gap["reason"] for gap in report["unresolved"])
    report = inspection.change_impact(diff, delivery=summary, variants=(path, variant))
    assert not any("variant file" in gap["reason"] for gap in report["unresolved"])
    path.write_text(json.dumps(variant, indent=2))
    with pytest.raises(ValueError):
        inspection.change_impact(diff, delivery=summary, variants=(path, variant))


@pytest.mark.parametrize("rename", [False, True])
def test_visible_designator_move_and_combined_change(tmp_path, rename):
    a = board(tmp_path / "a").manifest
    b = copytree(a.parent, tmp_path / "b") / a.name
    file = b.parent / "b.epcb2"
    data = file.read_bytes()
    old = next(line for line in data.splitlines() if b"oDesignator" in line)
    new = old.replace(b'"x":-50', b'"x":-55')
    if rename:
        new = new.replace(b'"U1"', b'"U2"')
    file.write_bytes(data.replace(old, new))
    result = inspection.change_impact(compare(a, b))
    assert {"legend", "labels", "openings"} <= set(result["recheck"])
    for check in ("placement", "nets", "bom"):
        assert (check in result["recheck"]) == rename


def test_changed_legend_evidence_on_same_revision(tmp_path):
    from test_printed_legend import asymmetric, bundle, string

    args = bundle(tmp_path, [string()], bottom=asymmetric())
    diff = compare(args[0], args[0])

    def summary(text, cutoff, required=("legend",)):
        legend = inspection.inspect_legend(
            *args, labels=[{"layer": 4, "text": text}], minimum_silk_iou=cutoff
        )
        evidence = legend["evidence"]
        report = {
            "schema": "application-check/1",
            "status": "measured",
            "failed": [],
            "warnings": [],
            "missing": [],
            "project_sha256": evidence["project_sha256"],
            "native": {"pcb": evidence["pcb"], "sha256": evidence["check_sha256"]},
            "film_receipt": {"sha256": evidence["films_sha256"]},
        }
        return inspection.summarize_delivery(report, required=required, legend=legend)

    old = summary("F", 0.8)
    new = summary("B", 0.8)
    result = inspection.change_impact(diff, delivery=(old, new))
    assert {"legend", "labels"} <= set(result["recheck"])
    assert result["current"]["delivery"]["status"] == "failed"
    assert result["current"]["delivery"]["failed"] == new["failed"]
    assert result["historical"]["delivery"]["status"] == old["status"] != "failed"
    for key, scope in (
        ("silk_font_sha256", "legend"),
        ("sections_sha256", "process"),
        ("gerber_sha256", "artwork"),
    ):
        alt = deepcopy(old)
        alt["evidence"][key] = "d" * 64
        assert scope in inspection.change_impact(diff, delivery=(old, alt))["recheck"]
    limit = summary("F", 0.9)
    assert "legend" in inspection.change_impact(diff, delivery=(old, limit))["recheck"]
    alt = summary("F", 0.8, required=["process"])
    assert {"process", "legend"} <= set(
        inspection.change_impact(diff, delivery=(old, alt))["recheck"]
    )


@pytest.mark.parametrize("replacement", [False, True])
def test_bound_footprint_nets_do_not_follow_reused_designator(tmp_path, replacement):
    a = circuit(tmp_path / "a")
    b = circuit(tmp_path / "b")
    file = b.parent / "board.epcb2"
    data = file.read_bytes().replace(b'"x":0', b'"x":1', 1)
    if replacement:
        data = data.replace(b"load", b"new-load")
    file.write_bytes(data)
    diff = compare(a, b)
    bound = profiles.resolve_requirements(a, [pair(), request()])
    result = inspection.change_impact(diff, requirements=bound)
    components = {
        item["subject"]["id"]: item
        for item in result["impacts"]
        if item["change"] == "component"
    }
    assert components["load"]["nets"] == ["N", "P"]
    assert components["load"]["direct"] == ["pair", "path"]
    if replacement:
        assert components["new-load"]["direct"] == []
        assert any("reused" in issue["reason"] for issue in result["unresolved"])
