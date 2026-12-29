"""Observe the public screen on a folder board, a draft and a poured connection."""

import json
from dataclasses import replace
from pathlib import Path
from runpy import run_path

import pytest
from coppertoys import EasyEDAPcb, Project, quality
from coppertoys._cli import main
from coppertoys.copper import CopperBoard, Trace
from coppertoys.design import Design, Pad
from coppertoys.native import encode_documents
from coppertoys.profiles import check_intent, load_profile
from coppertoys.review import review_plan, review_project
from shapely import Point, box

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def orbit(tmp_path):
    return run_path(str(EXAMPLES / "orbit.py"))["make_project"](tmp_path / "orbit")


def test_review_read_only_and_scoped(orbit):
    p = Project.read(orbit)
    with EasyEDAPcb(orbit) as pcb:
        report = pcb.review()
        assert report["digest"] == p.digest
        assert report["evidence"] == "saved"
        assert report["missing"] == ["power", "expectedLabels"]
        assert report["checks"]["routing"]["segments"] == 152
        assert "track_coverage" in report["checks"]
        assert pcb.review(checks=["copper"], plan=True)["missing"] == ["copper"]
        assert pcb.review(checks=["power"], plan=True)["missing"] == ["power"]
        with pytest.raises(ValueError, match="physical"):
            pcb.review(evidence={}, plan=True)
    assert Project.read(orbit).files == p.files
    with pytest.raises(ValueError, match="Board"):
        review_project(p, evidence={"board": "other"})
    with pytest.raises(ValueError, match="Select"):
        review_project(p, checks=[])
    with pytest.raises(ValueError, match="silk"):
        review_project(p, checks=["routing"], labels=[])
    (orbit.parent / "new-file").write_text("changed")
    with pytest.raises(ValueError, match="Stale"):
        review_project(p, checks=["silk"])


def test_expected_board_text_and_cli(orbit, tmp_path, capsys):
    args = ["pcb", "review", "--path", str(orbit), "--only", "silk"]
    labels = tmp_path / "labels.json"

    def check(expected, status):
        labels.write_text(json.dumps(expected))
        assert main(args + ["--labels", str(labels)]) == status
        return json.loads(capsys.readouterr().out)

    top = {"layer": 3, "text": "ORBIT"}
    bottom = {"layer": 4, "text": "ORBIT"}
    assert main(args) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "incomplete"
    assert check([top], 0)["status"] == "measured"
    result = check([top, top, bottom], 3)
    assert result["failures"] == ["editableText"]
    assert result["checks"]["silk"]["missing"] == [top, bottom]
    assert check([dict(top, layer=1)], 1)["error"]["code"] == "INVALID_PROJECT"
    assert check(None, 1)["error"]["code"] == "INVALID_PROJECT"


def test_draft_graphics_are_not_board_text(orbit):
    p = Project.read(orbit)
    d = Design(p.streams["orbit.epcb2"].documents())
    d.doc[:] = [(h, r) for h, r in d.doc if h["type"] != "STRING"]
    result = review_plan(d, checks=["silk"])
    assert result["advisory"] == ["graphicsWithoutBoardText"]
    label = {"layer": 4, "text": "9"}
    assert review_plan(d, labels=[label])["failures"] == ["editableText"]
    d.add_silk_text("9", (2, 2), layer=4)
    assert quality.silk_inventory(d, expected=[label])["missing"] == []


def test_project_preferences_and_validation(orbit, tmp_path):
    folder = tmp_path / "orbit.design"
    folder.mkdir()
    md = folder / "DESIGN.md"
    md.write_text("`@pcb.json`")

    def write(**profile):
        (folder / "pcb.json").write_text(
            json.dumps(
                dict(
                    {
                        "format": "easyeda.pcb-intent.v1",
                        "ordinarySignal": {"preferredWidthMil": 6, "escapeWidthMil": 5},
                    },
                    **profile,
                )
            )
        )

    write(
        silkscreen={"editableText": False},
        routingPreferences={"avoidUnnecessaryBends": False},
    )
    result = review_project(orbit, checks=["silk"])
    assert result["profile"] == load_profile(md).digest and result["missing"] == []
    assert result["policy"]["routingPreferences"]["preferCenteredPadEntry"]
    assert not result["policy"]["routingPreferences"]["avoidUnnecessaryBends"]
    with EasyEDAPcb(orbit) as pcb:
        pcb.authorize(nets=["GND"])
        pcb.trace("GND", "B.Cu", 0.1, [(-1.3716, 1.3716), (-1.3716, -1.3716)])
        with pytest.raises(ValueError, match="plan"):
            pcb.review(plan="no")
        draft = pcb.review(
            plan=True, checks=["silk"], labels=[{"layer": 4, "text": "ABC"}]
        )
        assert draft["profile"] == result["profile"]
        assert draft["policy"] == result["policy"]
        assert draft["status"] == "measured"
    for bad in (
        {"silkscreen": {"editableText": "yes"}},
        {"routingPreferences": {"unknown": True}},
        {"routingPreferences": {"preferCenteredPadEntry": 1}},
    ):
        write(**bad)
        with pytest.raises(ValueError, match="Invalid"):
            review_project(orbit, checks=["silk"])


@pytest.mark.parametrize("kind", ["RULE", "RULE_SELECTOR", "REGION"])
def test_review_binds_raw_native_inputs(orbit, kind):
    doc = run_path(str(Path(__file__).with_name("test_stackup.py")))["source"]()
    doc[0][1]["uuid"] = "p"
    stack = [
        dict(
            doc[i + 1][1],
            layerId=json.loads(doc[i][0]["id"])[1],
            layerType=doc[i][1]["layerType"],
        )
        for i in range(1, 15, 2)
    ]
    path = orbit.parent / "orbit.epcb2"

    def save():
        for index, (head, _) in enumerate(doc):
            head["ticket"] = index + 1
        path.write_text(encode_documents({"p": doc}))

    save()
    raw = {
        "board": "Orbit",
        "pcb": "p",
        "source": path.read_text(),
        "stackup": {"unit": "mil", "layers": stack},
        "components": [],
        "copper": [],
    }
    doc.append(
        (
            {"type": "STRING", "id": "label"},
            {"layerId": 3, "text": "X", "x": 10, "y": 15},
        )
    )
    save()
    labels = [{"layer": 3, "text": "X"}]
    with pytest.raises(ValueError, match="Stale board text"):
        review_project(orbit, checks=["silk"], evidence=raw, labels=labels)
    raw["source"] = path.read_text()
    assert (
        review_project(orbit, checks=["silk"], evidence=raw, labels=labels)["evidence"]
        == "records"
    )
    if kind == "RULE_SELECTOR":
        selector = {"type": kind, "id": json.dumps([kind, ["NET", "sense"]])}
        row = {
            "ruleOrder": 4,
            "copperValue": {},
            "ruleKeyValue": {"NET_LENGTH_TOLERANCE": ["default", None]},
        }
        doc.append((selector, row))
        save()
        assert review_project(orbit, checks=["power"], evidence=raw)["missing"] == [
            "power"
        ]
        row["copperValue"] = {"COPPER": "local"}
    elif kind == "REGION":
        doc.append(
            (
                {"type": kind, "id": "keep"},
                {
                    "regionType": "PROHIBIT",
                    "layerId": 1,
                    "prohibitType": ["TRACK"],
                    "path": [[0, 0, "L", 10, 0, 10, 10, 0, 10, 0, 0]],
                },
            )
        )
    else:
        doc.append(
            (
                {"type": kind, "id": json.dumps([kind, "SAFE", "safeClearance"])},
                {"ruleState": "DEFAULT"},
            )
        )
    save()
    with pytest.raises(ValueError, match=f"Stale {kind}"):
        review_project(orbit, checks=["power"], evidence=raw)


def test_review_includes_existing_connectivity_checks(orbit):
    path = orbit.parent / "orbit.epcb2"
    docs = Project.read(orbit).streams["orbit.epcb2"].documents()
    doc = docs["p"]
    head, row = next((h, r) for h, r in doc if h["type"] == "LINE")
    doc.append((dict(head, id="short"), dict(row, netName="OTHER")))
    path.write_text(encode_documents(docs))
    report = review_project(orbit, checks=["copper"])
    assert "shorts" in report["failures"]
    assert report["checks"]["connectivity"]["shorts"]


@pytest.fixture
def thermal_rules():
    return {
        "net": [],
        "region": [],
        "configuration": {
            "config": {
                "Plane": {
                    "Copper Zone": {
                        "r": {
                            "isSetDefault": True,
                            "unit": "mm",
                            "form": {
                                "multiLayerPadModel": {
                                    "status": 1,
                                    "data": {
                                        "1": {
                                            "connectMode": 0,
                                            "lineClearance": 0.2,
                                            "lineWidth": 0.3,
                                        }
                                    },
                                }
                            },
                        }
                    }
                }
            }
        },
    }


def test_long_standalone_land_and_partial_feed(thermal_rules):
    land = box(1, 3.5, 7, 4.5)
    pad = Pad(
        "",
        "1",
        "V",
        (1, 2),
        (4, 4),
        land,
        land,
        Point(4, 4).buffer(0.2),
        True,
        local_id="p",
    )
    board = CopperBoard(
        [pad], [], [], [("V", 2, box(6.5, 3.85, 10, 4.15))], box(0, 0, 11, 8)
    )
    for window in (2, 5):
        result = quality.pour_connections(board, thermal_rules, window_mm=window)
        assert result["coverage"]["evaluated"] == 1
        assert not result["unresolved"] and not result["findings"]
    board.zones = [("V", 2, box(6.5, 2, 10, 6))]
    for overrides in ({}, {("", "p"): {"connectMode": "DIRECT"}}):
        result = quality.pour_connections(board, thermal_rules, pad_bodies=overrides)
        assert result["unresolved"][0]["attachment"] == "ambiguous"
        assert not result["findings"]


def test_pour_screen_separates_a_track_from_the_thermal(thermal_rules):
    land = box(1, 1, 2, 2)
    pad = Pad(
        "P",
        "1",
        "V",
        (1, 2),
        (1.5, 1.5),
        land,
        land,
        Point(1.5, 1.5).buffer(0.2),
        True,
        local_id="p",
    )
    board = CopperBoard(
        [pad],
        [Trace("V", 2, 0.3, (1.5, 1.5), (4, 1.5), "t")],
        [],
        [("V", 2, box(2.2, 0, 5, 3))],
        box(0, 0, 6, 4),
    )
    rules = thermal_rules
    fixed = replace(board, pour_ids=("fill",), dynamic_pours=frozenset())
    assert quality.pour_connections(fixed, rules)["coverage"]["requested"] == 0
    mixed = replace(
        board,
        zones=[*board.zones, ("V", 2, box(0, 0, 4, 3))],
        pour_ids=("zone", "fill"),
        dynamic_pours=frozenset({(2, "zone")}),
    )
    (finding,) = quality.pour_connections(mixed, rules)["findings"]
    assert finding["attachment"] == "isolated"
    assert finding["pours"] == ["zone"] and finding["area_mm2"] > 7
    r = quality.pour_connections(board, rules)
    assert r["coverage"]["evaluated"] == 1 and not r["unresolved"]
    assert r["findings"][0]["attachment"] == "isolated"
    assert r["findings"][0]["tracks"] == [("t", 0.3)]
    overrides = {("P", "p"): {"connectMode": "NON_CONNECT"}}
    assert (
        quality.pour_connections(board, rules, pad_bodies=overrides)["findings"] == []
    )
    assert quality.pour_connections(board, {})["unresolved"]
    rules["region"] = [{"Copper Zone": "special"}]
    assert quality.pour_connections(board, rules)["unresolved"]


def test_installed_review_example(tmp_path):
    out = tmp_path / "screen"
    run_path(str(EXAMPLES / "review_board.py"))["example"](out)
    result = json.loads((out / "review.json").read_text())
    assert result["checks"]["silk"]["expected"] == 3
    assert not result["failures"] and not result["missing"]
    for file in ("objects.svg", "zones.svg"):
        assert 'data-evidence="saved"' in (out / file).read_text()


def test_review_only_preferences_need_no_routing_rules(orbit, tmp_path):
    doc = tmp_path / "DESIGN.md"
    doc.write_text("`@pcb.json`")
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "routingPreferences": {
                    "avoidUnnecessaryBends": False,
                    "avoidAcuteCopperCorners": False,
                },
                "silkscreen": {"editableText": False},
            }
        )
    )
    pcb = Design(Project.read(orbit).streams["orbit.epcb2"].documents())
    pcb.trace("GND", 2, 0.2, [(1, 2), (2, 2), (2.1, 2.1), (3, 2.1)])
    pcb.trace("GND", 2, 0.2, [(3, 1), (4, 1), (3.5, 0.5)])
    before = review_plan(pcb, checks=["routing"])
    after = review_plan(pcb, profile=doc, checks=["routing"])
    assert before["checks"] == after["checks"]
    for key in ("jogs", "acute_junctions"):
        assert key in before["advisory"] and key not in after["advisory"]
    with pytest.raises(ValueError, match="ordinarySignal"):
        check_intent(doc, orbit, {})
