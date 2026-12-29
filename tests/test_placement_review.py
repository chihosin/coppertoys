"""Review a detached candidate without approving placement through a rule decision."""

import json
from copy import deepcopy

import pytest
from coppertoys import Project, profiles
from test_pcb_planning import _blank, _edit


@pytest.fixture
def candidate(tmp_path):
    path = _blank(tmp_path / "Orbit")
    first = profiles.plan_pcb(path)
    doc = profiles.plan_pcb(
        path, destination=tmp_path / "Orbit.design", approved=first["review_id"]
    )["output"]
    assert "unrouted placement" in (tmp_path / "Orbit.design/DESIGN.md").read_text()
    return (
        path,
        doc,
        {
            "target": first["target"],
            "outlineMm": [[0, 0], [25, 0], [25, 10], [0, 10]],
            "parts": {"J1": [5, 0, 90, "bottom"], "R1": [4, 3, 0, "top"]},
            "adjustableMm": {"R1": 0.25},
        },
    )


def test_rules_and_placement_are_independent(candidate, tmp_path):
    path, doc, facts = candidate
    decision = profiles.plan_pcb(path)["review_id"]
    pcb = tmp_path / "Orbit.design/easyeda/pcb.json"
    raw = json.loads(pcb.read_text())
    assert raw.pop("placementReview") == {"fixedRefs": []}
    pcb.write_text(json.dumps(raw))
    old = profiles.load_profile(doc)
    assert profiles.plan_pcb(path)["status"] == "confirmed"
    first = profiles.review_placement(path, facts)
    assert first["status"] == "pending" and first["requiresPlacementReview"]
    assert first["fixedRefs"] == ["J1"]
    with pytest.raises(ValueError, match="Stale placement"):
        profiles.review_placement(
            path, facts, approved=decision, destination=tmp_path / "bad"
        )
    out = tmp_path / "reviewed"
    result = profiles.review_placement(
        path, facts, approved=first["review_id"], destination=out
    )
    assert result["status"] == "confirmed" and not result["requiresPlacementReview"]
    old.verify()
    assert Project.read(path).digest == facts["target"]["digest"]
    assert not (tmp_path / "bad").exists()
    record = json.loads((out / "easyeda/pcb.json").read_text())
    assert record["decision"] == raw["decision"]
    assert record["placementReview"]["decision"]["baseline"] == facts
    plan = profiles.plan_pcb(
        path, profile=result["output"], destination=tmp_path / "next"
    )
    assert plan["status"] == "confirmed" and plan["review_id"] == decision
    assert (
        profiles.review_placement(path, facts, profile=plan["output"])["status"]
        == "confirmed"
    )


def test_changes_reopen_only_placement(candidate, tmp_path):
    path, _, facts = candidate
    review = profiles.review_placement(path, facts)
    doc = profiles.review_placement(
        path, facts, delegated=review["review_id"], destination=tmp_path / "selected"
    )["output"]
    assert profiles.review_placement(path, facts, profile=doc)["status"] == "delegated"
    adjusted = deepcopy(facts)
    adjusted["parts"]["R1"][0] += 0.25
    assert not profiles.review_placement(path, adjusted, profile=doc)[
        "requiresPlacementReview"
    ]
    for ref, index, value in (
        ("J1", 0, 5.001),
        ("R1", 0, 4.26),
        ("R1", 1, 3.1),
        ("R1", 2, 90),
        ("R1", 3, "bottom"),
    ):
        changed = deepcopy(adjusted)
        changed["parts"][ref][index] = value
        check = profiles.review_placement(path, changed, profile=doc)
        assert check["requiresPlacementReview"] and ref in check["issues"][0]
    for changed in (
        dict(facts, outlineMm=[[0, 0], [10, 1], [0, 10]]),
        dict(facts, adjustableMm={"R1": 0.5}),
        dict(facts, parts={"R1": facts["parts"]["R1"]}),
        dict(facts, parts=dict(facts["parts"], C2=[5, 1, 0, "top"])),
    ):
        result = profiles.review_placement(path, changed, profile=doc)
        assert result["status"] == "pending" and result["issues"]
    _edit(tmp_path / "selected/easyeda/stackup.json", thicknessMm=1.2)
    assert profiles.review_placement(path, facts, profile=doc)["status"] == "pending"


def test_resume_uses_fresh_facts_and_keeps_the_approved_baseline(candidate, tmp_path):
    path, profile, facts = candidate
    review = profiles.review_placement(path, facts, profile=profile)
    accepted = profiles.review_placement(
        path,
        facts,
        profile=profile,
        approved=review["review_id"],
        destination=tmp_path / "accepted",
    )
    doc = accepted["output"]
    saved = profiles.load_profile(doc)
    snapshot = tmp_path / "placement.json"

    def check():
        snapshot.write_text(json.dumps(facts))
        return profiles.review_placement(path, snapshot, profile=doc)

    facts["parts"]["R1"][0] += 0.25
    within = check()
    assert within["review_id"] != within["decision_id"] == review["review_id"]
    assert not within["requiresPlacementReview"] and not within["issues"]

    facts["parts"]["R1"][0] += 0.01
    beyond = check()
    assert beyond["requiresPlacementReview"] and "R1" in beyond["issues"][0]
    assert profiles.plan_pcb(path, profile=doc)["status"] == "confirmed"

    (path.parent / "changed.txt").write_text("new revision")
    with pytest.raises(ValueError, match="Stale placement target"):
        check()
    saved.verify()


def test_invalid_placements_and_publication(candidate, tmp_path):
    path, _, facts = candidate
    bad = tmp_path / "bad"
    key = profiles.review_placement(path, facts)["review_id"]
    for args in (
        {"approved": key},
        {"approved": key, "destination": path.parent / "bad"},
        {"approved": key, "destination": tmp_path},
        {"approved": key, "delegated": key, "destination": bad},
        {"destination": bad},
    ):
        with pytest.raises(ValueError):
            profiles.review_placement(path, facts, **args)
    for item in (
        dict(facts, target=dict(facts["target"], board="wrong")),
        dict(facts, adjustableMm={"R1": False}),
        dict(facts, adjustableMm={"R2": 1}),
        dict(facts, parts={"R1": [True, 1, 1, "top"]}),
        dict(facts, parts={"R1": [1, 1, float("nan"), "top"]}),
        dict(facts, outlineMm=[[0, 0]]),
    ):
        with pytest.raises(ValueError):
            profiles.review_placement(path, item)
    assert not bad.exists() and not (path.parent / "bad").exists()
    pcb = tmp_path / "Orbit.design/easyeda/pcb.json"
    for refs in (["R1"], ["U1"], ["J1", "J1"]):
        _edit(pcb, placementReview={"fixedRefs": refs})
        with pytest.raises(ValueError, match="fixedRef"):
            profiles.review_placement(path, facts)
    _edit(pcb, placementReview={"fixedRefs": ["J1"]})
    with pytest.raises(ValueError, match="Stale placement"):
        profiles.review_placement(path, facts, approved=key, destination=bad)
    _edit(pcb, placementReview={"decision": {"kind": "confirmed"}})
    with pytest.raises(ValueError, match="placement decision"):
        profiles.review_placement(path, facts)


def test_tolerance_is_relative_to_the_original_decision(candidate, tmp_path):
    path, _, facts = candidate
    facts["adjustableMm"]["R1"] = 0.2
    key = profiles.review_placement(path, facts)["review_id"]
    doc = profiles.review_placement(
        path, facts, approved=key, destination=tmp_path / "selected"
    )["output"]
    facts["parts"]["R1"][0] = 4.2
    result = profiles.review_placement(path, facts, profile=doc)
    assert result["status"] == "confirmed"
    assert result["decision_id"] == key != result["review_id"]
    pcb = tmp_path / "selected/easyeda/pcb.json"
    record = json.loads(pcb.read_text())
    record["placementReview"]["decision"]["baseline"]["parts"]["R1"][0] = 4.2
    pcb.write_text(json.dumps(record))
    assert profiles.review_placement(path, facts, profile=doc)["status"] == "pending"


def test_rule_record_and_advisories_do_not_revoke_placement(candidate, tmp_path):
    path, doc, facts = candidate
    pcb = tmp_path / "Orbit.design/easyeda/pcb.json"
    raw = json.loads(pcb.read_text())
    rule_id = raw.pop("decision")["reviewId"]
    pcb.write_text(json.dumps(raw))
    key = profiles.review_placement(path, facts, profile=doc)["review_id"]
    placed = profiles.review_placement(
        path, facts, delegated=key, destination=tmp_path / "placed"
    )
    out = tmp_path / "recorded"
    both = profiles.plan_pcb(
        path, profile=placed["output"], approved=rule_id, destination=out
    )["output"]
    _edit(
        out / "easyeda/pcb.json", routingPreferences={"preferCenteredPadEntry": False}
    )
    plan = profiles.plan_pcb(path, profile=both)
    review = profiles.review_placement(path, facts, profile=both)
    assert plan["status"] == "confirmed" and plan["review_id"] == rule_id
    assert review["status"] == "delegated" and review["review_id"] == key
    _edit(out / "easyeda/stackup.json", thicknessMm=1.2)
    assert profiles.plan_pcb(path, profile=both)["status"] == "proposed"
    assert profiles.review_placement(path, facts, profile=both)["status"] == "pending"


def test_legacy_placement_receipt_requires_an_exact_match(candidate, tmp_path):
    from coppertoys.profiles.pcb import ROLES
    from coppertoys.profiles.references import fingerprint

    path, doc, facts = candidate
    files = profiles.load_profile(doc).data["files"]
    policy = fingerprint({k: files[k] for k in ROLES})
    legacy = {
        "kind": "confirmed",
        "baseline": facts,
        "reviewId": fingerprint([policy, facts]),
    }
    pcb = tmp_path / "Orbit.design/easyeda/pcb.json"
    _edit(pcb, placementReview={"fixedRefs": [], "decision": legacy})
    assert profiles.review_placement(path, facts)["status"] == "confirmed"
    _edit(pcb, placementReview={"fixedRefs": ["J1"], "decision": legacy})
    assert profiles.review_placement(path, facts)["status"] == "pending"


def test_standalone_placement_does_not_invent_route_targets(tmp_path):
    path = _blank(tmp_path / "Orbit")
    doc = tmp_path / "DESIGN.md"
    doc.write_text("`@pcb.json`")
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "placementReview": {"fixedRefs": ["TP7"]},
            }
        )
    )
    project = Project.read(path)
    board = project.board()
    facts = {
        "target": {
            "digest": project.digest,
            "board": board.uuid,
            "pcb": board.pcb.uuid,
        },
        "outlineMm": [[0, 0], [12, 0], [12, 9], [0, 9]],
        "parts": {"TP7": [3, 2, 0, "bottom"]},
    }
    key = profiles.review_placement(path, facts)["review_id"]
    placed = profiles.review_placement(
        path, facts, delegated=key, destination=tmp_path / "chosen"
    )
    saved = profiles.load_profile(placed["output"]).data["files"]
    assert set(saved) == {"pcb"} and "ordinarySignal" not in saved["pcb"]
    assert (
        profiles.review_placement(path, facts, profile=placed["output"])["status"]
        == "delegated"
    )
