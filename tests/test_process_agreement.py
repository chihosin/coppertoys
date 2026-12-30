"""Synthetic process selections and sealed readbacks. No Pro session or films."""

import json
from copy import deepcopy

import pytest
from coppertoys import Project, profiles
from coppertoys._assessment import digest
from coppertoys.native import seal
from test_assembly import saved
from test_layout_rules import BASE, _settings, _source
from test_pcb import row


@pytest.fixture
def order(tmp_path):
    project = saved(tmp_path)
    path = project.manifest.parent / "b.epcb2"
    rows = [
        line
        for line in path.read_text().splitlines(True)
        if '"type":"LAYER"' not in line
    ]
    physical = []
    for z, (layer, kind) in enumerate(
        (
            (1, "TOP"),
            (361, "SUBSTRATE"),
            (19, "SIGNAL"),
            (362, "SUBSTRATE"),
            (15, "SIGNAL"),
            (363, "SUBSTRATE"),
            (2, "BOTTOM"),
        )
    ):
        copper = kind != "SUBSTRATE"
        attrs = {"zIndex": z, "thickness": 1 if copper else 20}
        rows.append(row("LAYER", (layer,), layerType=kind, use=copper))
        rows.append(row("LAYER_PHYS", (layer,), **attrs))
        physical.append(
            dict(
                attrs,
                layerId=layer,
                layerType=kind,
                kind="copper" if copper else "dielectric",
            )
        )
    for header, data in _source()[1:]:
        rows.append(row("RULE", header["id"], **data))
    path.write_text("".join(rows))
    project = Project.read(project.manifest)
    rules = _settings(BASE, "mm")
    rules["net"] = [{"type": "net", "name": net} for net in ("D+", "D-")]
    report = {
        "project_sha256": project.digest,
        "board": "A",
        "pcb": "P",
        "sheets": {},
        "ruleSet": rules,
        "stackup": {"unit": "mil", "layers": physical},
    }
    check = tmp_path / "check.json"
    check.write_text(
        json.dumps(
            seal(
                {
                    "schema": "native-check/2",
                    "summary": {"status": "warnings"},
                    "report": report,
                    "files": project.files,
                }
            )
        )
    )
    profile = profiles.init_profile(tmp_path / "profile", layers=4)
    stack = profile.parent / "easyeda/stackup.json"
    stack.write_text(
        json.dumps(dict(json.loads(stack.read_bytes()), copperOz=[1, 0.5, 1, 2]))
    )
    process = {
        "id": "synthetic",
        "vendor": "JLC",
        "service": "rigid",
        "units": "mm",
        "revision": "1",
        "source": "https://example.org/spec",
        "finish": "OSP",
        "mask": "green",
        "routing": "mill",
        "material": "FR-4",
        "layers": {
            "1": {"role": "outer", "oz": 1},
            "15": {"role": "inner", "oz": 1},
            "19": {"role": "inner", "oz": 0.5},
            "2": {"role": "outer", "oz": 2},
        },
        "rules": [
            {
                "layer": 19,
                "check": "gap",
                "relation": "different",
                "pair": ["via", "track"],
                "minimum": 0.1,
            },
            {
                "layer": 2,
                "check": "width",
                "relation": "same",
                "pair": ["track", "track"],
                "minimum": 0.1,
            },
            {"layer": 1, "check": "finished", "minimum": 0.2},
        ],
    }
    return {
        "profile_path": profile,
        "manifest": project.manifest,
        "check": check,
        "process": process,
        "variant": {"name": "alt", "parts": {"U1": {"fit": "manual", "lcsc": "C123"}}},
    }


def _rows(result, name):
    return [r for r in result["evaluated"] if r["check"] == name]


def _update_check(order, **changes):
    check = order["check"]
    proof = json.loads(check.read_bytes())
    proof.pop("sha256")
    project = Project.read(order["manifest"])
    proof["files"] = project.files
    proof["report"]["project_sha256"] = project.digest
    proof["report"].update(changes)
    check.write_text(json.dumps(seal(proof)))


def test_readback_and_layer_order(order, monkeypatch):
    from coppertoys import dfm
    from coppertoys.profiles import capture

    def unexpected(*args, **kwargs):
        pytest.fail("Agreement needs no native capture or DFM measurement")

    monkeypatch.setattr(dfm, "inspect_layers", unexpected)
    monkeypatch.setattr(capture, "capture_board", unexpected)
    result = profiles.compare_process(**order)
    json.dumps(result, allow_nan=False)
    assert result["status"] == "incomplete" and not result["failed"]
    evidence = result["evidence"]
    assert evidence["layers"] == (1, 19, 15, 2)
    assert evidence["native_status"] == "warnings"
    assert evidence["check_sha256"] == json.loads(order["check"].read_bytes())["sha256"]
    assert evidence["profile_sha256"] == digest(order["process"])
    assert evidence["variant_sha256"] == digest(order["variant"])
    assert (
        evidence["design_profile_sha256"]
        == profiles.load_profile(order["profile_path"]).digest
    )
    assert evidence["fit"] == {"U1": "manual"}
    assert {r["layer"]: r["desired"] for r in _rows(result, "copperOz")} == {
        1: 1,
        19: 0.5,
        15: 1,
        2: 2,
    }
    assert all(r["status"] == "measured" for r in _rows(result, "copperOz"))
    for r in _rows(result, "copperMm"):
        assert r["native"] == r["saved"] == 0.0254
        assert r["supplier"] is None and r["status"] == "unresolved"
    assert {"service", "finished", "stackId"} <= {
        r["check"] for r in result["unresolved"]
    }
    for name, desired, observed in (("gap", 0.1524, 0.1524), ("width", 0.127, 0.1016)):
        rows = _rows(result, name)
        assert {r["net"] for r in rows} == {"D+", "D-"}
        for r in rows:
            assert r["status"] == "measured" and r["units"] == "mm"
            assert r["desired"] == pytest.approx(desired)
            assert r["native"] == r["saved"] == pytest.approx(observed)
            assert r["supplier"] == 0.1 and r["saved_source"]["id"]


def test_same_labels_do_not_hide_a_different_order_or_variant(order):
    baseline = profiles.compare_process(**order)
    process = order["process"]
    process["vendor"] = "other"
    process["layers"]["19"]["oz"] = 1
    process["rules"][0]["minimum"] = 0.16
    process["exceptions"] = [
        {"check": "gap", "layer": 19, "objects": ["a", "b"], "reason": "reviewed neck"}
    ]
    order["variant"]["parts"]["U1"]["fit"] = "dnp"
    result = profiles.compare_process(**order)
    assert result["status"] == "failed"
    assert {(r["check"], r["layer"]) for r in result["failed"]} == {
        ("manufacturer", None),
        ("copperOz", 19),
        ("gap", 19),
    }
    assert result["excluded"] == process["exceptions"]
    assert result["evidence"]["fit"] == {"U1": "dnp"}
    for key in ("variant_sha256", "profile_sha256"):
        assert result["evidence"][key] != baseline["evidence"][key]
    order["variant"]["parts"]["U1"]["lcsc"] = "C999"
    with pytest.raises(ValueError):
        profiles.compare_process(**order)


def test_uncertainty_missing_rules_and_unmapped_scopes(order):
    gap = order["process"]["rules"][0]
    gap.update(minimum=0.16, uncertainty=0.01)
    result = profiles.compare_process(**order)
    assert all(r["status"] == "unresolved" for r in _rows(result, "gap"))
    gap["relation"] = "same"
    _update_check(order, ruleSet={})
    result = profiles.compare_process(**order)
    assert {"gap", "width"} <= {r["check"] for r in result["unresolved"]}
    assert all(
        r["saved"] == pytest.approx(0.1016) and r["native"] is None
        for r in _rows(result, "width")
    )
    order["process"]["rules"][1]["minimum"] = 0.15
    assert {r["check"] for r in profiles.compare_process(**order)["failed"]} == {
        "width"
    }


@pytest.mark.parametrize(
    ("minimum", "status"), [(0.08, "failed"), (0.12, "unresolved")]
)
def test_disabled_saved_width_preserves_native_limit(order, minimum, status):
    path = order["manifest"].parent / "b.epcb2"
    path.write_text(
        path.read_text().replace('"track":{"isOpen":true', '"track":{"isOpen":false')
    )
    rules = json.loads(order["check"].read_bytes())["report"]["ruleSet"]
    track = rules["configuration"]["config"]["Physics"]["Track"]["t"]
    track["form"]["data"]["1"]["minValue"] = minimum
    _update_check(order, ruleSet=rules)
    result = profiles.compare_process(**order)
    widths = [r for r in result[status] if r["check"] == "width"]
    assert {r["net"] for r in widths} == {"D+", "D-"}
    for r in widths:
        assert r["saved"] is None and r["native"] == minimum and r["supplier"] == 0.1


def test_saved_dielectric_conflict_without_native_stack(order):
    path = order["profile_path"].parent / "easyeda/stackup.json"
    target = json.loads(path.read_bytes())
    target["dielectrics"] = [{"thicknessMm": mm, "er": 4} for mm in (0.508, 0.4, 0.508)]
    path.write_text(json.dumps(target))
    _update_check(order, stackup=None)
    result = profiles.compare_process(**order)
    (conflict,) = result["failed"]
    assert conflict["check"] == "dielectricMm" and conflict["layer"] == 19
    assert conflict["saved"] == 0.508 and conflict["desired"] == 0.4
    assert conflict["native"] is None and conflict["supplier"] is None


@pytest.mark.parametrize("scope", [["NET_BY_NET", "D+", "D-"], ["REGION", "RF"]])
def test_spacing_selector_keeps_independent_width_conflict(order, scope):
    path = order["manifest"].parent / "b.epcb2"
    rules = json.loads(order["check"].read_bytes())["report"]["ruleSet"]
    with path.open("a") as stream:
        if scope[0] == "REGION":
            stream.write(row("REGION", "RF", name="RF", layerId=19))
            rules["region"] = [{"name": "RF", "Safe Spacing": "safe"}]
        else:
            rules["net_by_net"]["Safe Spacing"] = [{"name": "safe"}]
        stream.write(
            row("RULE_SELECTOR", (scope,), ruleOrder=4, ruleKeyValue={"SAFE": "safe"})
        )
    _update_check(order, ruleSet=rules)
    order["process"]["rules"][1]["minimum"] = 0.11
    result = profiles.compare_process(**order)
    assert {r["net"] for r in result["failed"]} == {"D+", "D-"}
    for r in result["failed"]:
        assert r["check"] == "width"
        assert r["saved"] == r["native"] == pytest.approx(0.1016)
    assert "gap" in {r["check"] for r in result["unresolved"]}


def test_region_width_needs_region_membership(order):
    path = order["manifest"].parent / "b.epcb2"
    with path.open("a") as stream:
        stream.write(row("REGION", "RF", name="RF", layerId=2))
        stream.write(
            row(
                "RULE_SELECTOR",
                (["REGION", "RF"],),
                ruleOrder=4,
                ruleKeyValue={"TRACK": "wide"},
            )
        )
    rules = json.loads(order["check"].read_bytes())["report"]["ruleSet"]
    rules["region"] = [{"name": "RF", "Track": "wide"}]
    _update_check(order, ruleSet=rules)
    order["process"]["rules"][1]["minimum"] = 0.11
    result = profiles.compare_process(**order)
    assert not result["failed"]
    assert "width" in {r["check"] for r in result["unresolved"]}
    assert {r["status"] for r in _rows(result, "gap")} == {"measured"}


def test_conflicting_mil_readback_and_explicit_service(order):
    rules = _settings(BASE, "mil")
    rules["net"] = [{"type": "net", "name": net} for net in ("D+", "D-")]
    table = rules["configuration"]["config"]["Spacing"]["Safe Spacing"]["safe"]
    table["tables"]["1"]["content"][2][0] = 7
    _update_check(order, ruleSet=rules)
    path = order["profile_path"].parent / "easyeda/stackup.json"
    path.write_text(json.dumps(dict(json.loads(path.read_bytes()), service="rigid")))
    result = profiles.compare_process(**order)
    assert _rows(result, "service")[0]["status"] == "measured"
    assert {r["net"] for r in result["failed"]} == {"D+", "D-"}
    for r in result["failed"]:
        assert r["check"] == "gap"
        assert r["saved"] == pytest.approx(0.1524)
        assert r["native"] == pytest.approx(0.1778)


def test_no_physical_order_does_not_assign_inner_weights(order):
    path = order["manifest"].parent / "b.epcb2"
    path.write_text(
        "".join(
            line
            for line in path.read_text().splitlines(True)
            if '"type":"LAYER_PHYS"' not in line
        )
    )
    _update_check(order, stackup=None)
    result = profiles.compare_process(**order)
    (copper,) = _rows(result, "copperOz")
    assert copper["status"] == "unresolved" and copper["layer"] is None
    assert result["evidence"]["layers"] is None


def test_stale_checks_and_mismatched_stack(order):
    proof = json.loads(order["check"].read_bytes())
    stack = proof["report"]["stackup"]
    stack["layers"][2]["thickness"] = 2
    _update_check(order, stackup=stack)
    with pytest.raises(ValueError):
        profiles.compare_process(**order)
    _update_check(order, pcb="unrelated", stackup=None)
    with pytest.raises(ValueError):
        profiles.compare_process(**order)


@pytest.mark.parametrize("source", ["local", "https://", "https:// has spaces", 42])
def test_reject_invalid_process_source(order, source):
    order["process"]["source"] = source
    with pytest.raises(ValueError):
        profiles.compare_process(**order)


def test_agreement_is_read_only(order):
    path = order["profile_path"]
    before = {p: p.read_bytes() for p in path.parent.rglob("*") if p.is_file()}
    args = deepcopy(order)
    review = profiles.plan_pcb(order["manifest"], profile=path)
    profiles.compare_process(**order)
    assert order == args
    assert before == {p: p.read_bytes() for p in path.parent.rglob("*") if p.is_file()}
    assert (
        review["review_id"]
        == profiles.plan_pcb(order["manifest"], profile=path)["review_id"]
    )
