import json
from copy import deepcopy

from coppertoys.profiles import BoardExport, load_profile
from coppertoys.profiles.review import compare_profile
from test_pcb import board as make_board
from test_profile_board import sample


def test_self_and_cross_diff(tmp_path):
    source = make_board(tmp_path / "board")
    capture = sample(source)
    path = tmp_path / "rules"
    BoardExport(capture).publish(path)
    profile = load_profile(path)
    same = compare_profile(profile, sample(source, "mm"))
    assert same["changes"] == [] and same["status"] == "incomplete"
    capture.value("configuration")["config"]["Physics"]["Track"]["t"]["form"]["data"][
        "1"
    ]["defaultValue"] = 7
    diff = compare_profile(profile, capture)
    assert diff["changes"] == [
        {"field": "defaults.track_mil", "before": 7, "after": 8, "unit": "mil"}
    ]
    assert diff["protected"]["net"][0]["name"] == "PWR"
    assert diff["review_id"] != same["review_id"]
    f = path / "rules.json"
    f.write_text(f.read_text() + " ")
    assert (
        compare_profile(load_profile(path), capture)["review_id"] != diff["review_id"]
    )


def test_local_material_is_unresolved_not_a_deletion(tmp_path):
    capture = sample(make_board(tmp_path / "board"))
    capture.value("stackup")["layers"][1]["material"] = "private material"
    path = tmp_path / "export"
    BoardExport(capture).publish(path)
    result = compare_profile(load_profile(path), capture)
    assert result["status"] == "incomplete" and result["changes"] == []
    assert "stackup: unknown material" in result["unsupported"]


def test_unrouted_selector_absent_from_pro(tmp_path):
    from dataclasses import replace

    from coppertoys.profiles.capture import _unmatched_nets
    from test_pcb import row

    source = make_board(
        tmp_path / "board",
        row(
            "RULE_SELECTOR",
            (["NET", "TEST_ONLY"],),
            ruleOrder=4,
            ruleKeyValue={"TRACK": "t"},
        ),
    )
    capture = sample(source)
    capture.value("net").clear()
    missing = tuple(_unmatched_nets(source.board().pcb, []))
    assert missing[0]["name"] == "TEST_ONLY"
    assert not list(
        _unmatched_nets(source.board().pcb, [{"name": "TEST_ONLY", "type": "net"}])
    )
    capture = replace(
        capture, unmatched_nets=missing, issues=("net: 1 saved selector missing",)
    )
    path = tmp_path / "profile"
    BoardExport(capture).publish(path)
    doc = load_profile(path)
    assert doc.data["files"]["rules"]["coverage"]["net"] == "conflict"
    assert "TEST_ONLY" not in (path / "rules.json").read_text()
    report = compare_profile(doc, capture)
    assert report["protected"]["saved_only"] == list(missing)
    assert report["status"] == "incomplete"


def _rules_only(tmp_path):
    capture = sample(make_board(tmp_path / "board"))
    capture.value("net").clear()
    del capture.value("configuration")["config"]["Physics"]["Track"]["wide"]
    rules = BoardExport(capture).portable()["rules"]
    (tmp_path / "rules.json").write_text(json.dumps(rules))
    return load_profile(tmp_path), capture


def test_only_default_changed(tmp_path):
    profile, capture = _rules_only(tmp_path)
    config = capture.value("configuration")["config"]
    assert compare_profile(profile, capture)["status"] == "compliant"
    row = config["Physics"]["Track"]["t"]["form"]["data"]["1"]
    row["defaultValue"] = 7
    review = compare_profile(profile, capture)
    assert review["status"] == "different" and not review["unsupported"]
    assert [r["field"] for r in review["changes"]] == ["defaults.track_mil"]
    row["maxValue"] = 90
    assert compare_profile(profile, capture)["status"] == "incomplete"


def test_projected_values_only_in_selected_definitions(tmp_path):
    from test_layout_rules import TARGET, _settings

    profile, capture = _rules_only(tmp_path)
    target = _settings(TARGET, "mm")["configuration"]["config"]
    del target["Physics"]["Track"]["wide"]
    capture.value("configuration")["config"] = target
    before = deepcopy(target)
    review = compare_profile(profile, capture)
    assert review["status"] == "different"
    assert {
        "defaults.track_clearance_mil",
        "defaults.pth_gap_mil",
        "defaults.via_outer_mil",
    } <= {c["field"] for c in review["changes"]}
    assert target == before
    target["Spacing"]["Safe Spacing"]["safe"]["tables"]["1"]["content"][-1][0] += 0.1
    assert compare_profile(profile, capture)["status"] == "incomplete"
    target["Spacing"] = before["Spacing"]
    target["Physics"]["Track"]["custom"] = {"isSetDefault": False}
    assert compare_profile(profile, capture)["status"] == "incomplete"


def test_duplicate_targets_and_reordered_definitions(tmp_path):
    profile, target = _rules_only(tmp_path)
    config = target.value("configuration")["config"]
    target.value("configuration")["config"] = dict(reversed(config.items()))
    assert compare_profile(profile, target)["status"] == "compliant"
    rows = [{"name": "LOAD", "type": "net", "Track": x} for x in ("t", "other")]
    target.value("net").extend(rows)
    result = compare_profile(profile, target)
    assert result["status"] == "incomplete"
    assert "net: duplicate target identity" in result["unsupported"]
    assert result["protected"]["net"] == rows


def test_incompatible_inner_role_and_absent_rules(tmp_path):
    capture = sample(make_board(tmp_path / "board"))
    layers = capture.value("stackup")["layers"]
    layers[-1]["zIndex"] = 4
    layers[2:2] = [
        dict(layers[0], layerId=15, layerType="PLANE", zIndex=2),
        dict(layers[1], layerId=362, zIndex=3),
    ]
    stack = BoardExport(capture).portable()["stackup"]
    (tmp_path / "stackup.json").write_text(json.dumps(stack))
    profile = load_profile(tmp_path)
    layers[2]["layerType"] = "SIGNAL"
    report = compare_profile(profile, capture)
    assert report["scopes"] == ["stackup"] and not report["protected"]
    assert "Incompatible layer order or role" in report["unsupported"]
    assert report["changes"] == [
        {
            "field": "stackup.layers[2].layerType",
            "before": "SIGNAL",
            "after": "PLANE",
            "unit": None,
        }
    ]


def test_review_rejects_changes_during_capture(tmp_path, monkeypatch):
    import pytest
    from coppertoys.profiles import review

    profile, target = _rules_only(tmp_path)
    doc = tmp_path / "DESIGN.md"
    doc.write_text("`@rules.json`")
    manifest = target.target["path"]
    original = review.compare_profile

    def capture(path, **kwargs):
        assert path == manifest
        return target

    monkeypatch.setattr(review, "capture_board", capture)
    reports = []
    for file in (doc, tmp_path / "rules.json"):
        reports.append(review.review_profile(doc, manifest))

        def change(path, file=file, **kwargs):
            file.write_text(
                file.read_text() + ("\n<!-- review -->" if file == doc else " ")
            )
            return capture(path, **kwargs)

        monkeypatch.setattr(review, "capture_board", change)
        with pytest.raises(ValueError, match="Stale profile"):
            review.review_profile(doc, manifest)
        monkeypatch.setattr(review, "capture_board", capture)
    reports.append(review.review_profile(doc, manifest))
    assert len({r["review_id"] for r in reports}) == 3

    def drift(*args):
        report = original(*args)
        (tmp_path / "board" / "new-file").touch()
        return report

    monkeypatch.setattr(review, "compare_profile", drift)
    with pytest.raises(ValueError, match="Stale target"):
        review.review_profile(profile.path, manifest)
