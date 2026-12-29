"""Observe the public screen on a folder board, a draft and a poured connection."""

import json
from pathlib import Path
from runpy import run_path

import pytest
from coppertoys import EasyEDAPcb, Project, quality
from coppertoys._cli import main
from coppertoys.copper import CopperBoard, Trace
from coppertoys.design import Design, Pad
from coppertoys.profiles import load_profile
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
    for bad in (
        {"silkscreen": {"editableText": "yes"}},
        {"routingPreferences": {"unknown": True}},
        {"routingPreferences": {"preferCenteredPadEntry": 1}},
    ):
        write(**bad)
        with pytest.raises(ValueError, match="Invalid"):
            review_project(orbit, checks=["silk"])


def test_pour_screen_separates_a_track_from_the_thermal():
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
    rules = {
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
