"""Synthetic path evidence, qualified branch limits, and placement demand."""

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from runpy import run_path

import pytest
from coppertoys import planning
from coppertoys.copper import CopperBoard, Trace, Via
from coppertoys.power_paths import evaluate_power_paths, power_channel
from shapely import Point, box
from test_design_planning import board as placement
from test_layout_rules import BASE

example = run_path(str(Path(__file__).parents[1] / "examples/power_paths.py"))[
    "example"
]


def test_distinct_loads_and_peak_loop_drop():
    board, paths, checks = example()
    before = deepcopy(paths)
    report = evaluate_power_paths(board, paths, kelvin=checks)
    assert report["status"] == "measured" and report["evidence"] == "supplied"
    rows = {
        r["check"] if "branch" not in r else r["branch"]: r for r in report["evaluated"]
    }
    assert rows["kelvin"]["status"] == "measured"
    assert rows["sense"]["peak_a"] == 0.002 and rows["sense"]["necks"] == []
    assert rows["force"]["peak_drop_mv"] == pytest.approx(40)
    assert paths == before
    json.dumps(report, allow_nan=False)
    paths[0]["drop"]["max_peak_mv"] = 39
    (failed,) = evaluate_power_paths(board, paths)["failed"]
    assert failed["branch"] == "force" and failed["loop_mohm"] == pytest.approx(20)


def test_track_neck_located_on_only_the_affected_path():
    board, paths, checks = example()
    board.traces[:1] = [
        Trace("P", 1, 0.5, (1, 2), (3, 2), "a"),
        Trace("P", 1, 0.4, (3, 2), (4, 2), "neck"),
        Trace("P", 1, 0.5, (4, 2), (9, 2), "b"),
    ]
    result = evaluate_power_paths(board, paths, kelvin=checks)
    (failed,) = result["failed"]
    (neck,) = failed["necks"]
    assert failed["branch"] == "force" and neck["id"] == "neck"
    assert neck["a"] == (3, 2) and neck["length_mm"] == 1
    assert neck["qualification"]["width_mm"] == 0.5


def test_wrong_kelvin_tap_on_force_track_fails_even_when_paths_exist():
    board, paths, checks = example()
    board.traces[1:2] = [
        Trace("P", 1, 0.1, (7, 2), (7, 5), "sample"),
        Trace("P", 1, 0.1, (7, 5), (9, 5), "to-adc"),
    ]
    result = evaluate_power_paths(board, paths, kelvin=checks)
    (failure,) = result["failed"]
    assert failure["check"] == "kelvin" and "feed" in failure["reason"]
    assert {r["branch"] for r in result["unresolved"]} == {"force", "sense"}


def test_distinct_shunt_sense_pin_must_match_its_path():
    board, paths, checks = example()
    board.pads.append(
        replace(
            board.pads[1],
            pin="3",
            net="M",
            center=(9, 3.5),
            copper=Point(9, 3.5).buffer(0.5),
        )
    )
    board.pads[2] = replace(board.pads[2], net="M")
    board.traces[1] = replace(board.traces[1], net="M", a=(9, 3.5))
    paths[1].update(net="M", endpoints=(("RS", "3"), ("ADC", "1")))
    assert evaluate_power_paths(board, paths, kelvin=checks)["status"] == "incomplete"
    checks[0]["sense_pin"] = ("RS", "3")
    assert evaluate_power_paths(board, paths, kelvin=checks)["status"] == "measured"


@pytest.mark.parametrize(
    "missing", ["peak_a", "rms_a", "source", "min_copper_mm", "width_mm"]
)
def test_no_guessed_ratings(missing):
    board, paths, _ = example()
    del paths[0]["widths"][0][missing]
    (row,) = evaluate_power_paths(board, paths)["unresolved"]
    assert row["branch"] == "force" and "peak_drop_mv" not in row


def test_unallocated_parallel_copper_never_qualifies():
    board, paths, _ = example()
    board.traces.extend(
        [
            Trace("P", 1, 0.5, (1, 2), (5, 1), "leg1"),
            Trace("P", 1, 0.5, (5, 1), (9, 2), "leg2"),
        ]
    )
    result = evaluate_power_paths(board, paths)
    assert result["status"] == "incomplete"
    assert all(r["other_copper"] == ["leg1", "leg2"] for r in result["unresolved"])
    board.traces = board.traces[:-2]
    board.zones.append(("N", 1, box(1, 6, 10, 7)))
    result = evaluate_power_paths(board, paths)
    assert result["status"] == "incomplete"
    assert any("pour:0" in r["other_copper"] for r in result["unresolved"])


def test_missing_stackup_clipped_track_and_thin_copper():
    board, paths, _ = example()
    no_stack = replace(board, stackup=None)
    assert (
        evaluate_power_paths(no_stack, paths, via_length=1.5)["status"] == "incomplete"
    )
    board.edge = board.edge.difference(box(5, 7.1, 6, 9))
    report = evaluate_power_paths(board, paths)
    assert any("Clipped" in r["reason"] for r in report["unresolved"])
    paths[1]["widths"][0]["min_copper_mm"] = 0.036
    (failure,) = evaluate_power_paths(board, paths)["failed"]
    assert failure["branch"] == "sense"


def _via_return(width=0.5):
    board, paths, _ = example()
    board.pads[4] = replace(board.pads[4], layers=(2,))
    board.traces[2:] = [
        Trace("N", 1, width, (1, 7), (5, 7), "before"),
        Trace("N", 2, width, (5, 7), (9, 7), "after"),
    ]
    board.vias = [Via("N", (5, 7), 0.6, 0.3, "barrel")]
    returned = paths[2]
    returned["widths"][0]["width_mm"] = width
    returned["widths"].append(dict(returned["widths"][0], layer=2))
    returned["vias"] = [
        {
            "id": "barrel",
            "drill_mm": 0.3,
            "diameter_mm": 0.6,
            "rms_a": 1,
            "peak_a": 2,
            "source": "synthetic test",
            "resistance_mohm": 0.7,
        }
    ]
    return board, paths


def test_via_geometry_and_layers_need_explicit_qualifications():
    board, paths = _via_return()
    returned = paths[2]
    result = evaluate_power_paths(board, paths)
    assert result["status"] == "measured"
    rows = {r["branch"]: r for r in result["evaluated"]}
    assert rows["force"]["peak_drop_mv"] == pytest.approx(41.4)
    assert rows["return"]["component_vias"] == ["barrel"]
    assert rows["return"]["vias"][0]["physical"] == pytest.approx(1.535)
    returned["vias"][0]["drill_mm"] = 0.4
    assert evaluate_power_paths(board, paths)["status"] == "incomplete"
    del returned["vias"]
    result = evaluate_power_paths(board, paths)
    assert any("barrel" in r["reason"] for r in result["unresolved"])
    returned["widths"].pop()
    result = evaluate_power_paths(board, paths)
    assert any("layer 2" in r["reason"] for r in result["unresolved"])


@pytest.mark.parametrize("width, cut_y", [(0.5, 7.251), (0.2, 7.151), (0.5, None)])
def test_clipped_via_land_prevents_loop_estimate(width, cut_y):
    board, paths = _via_return(width)
    if cut_y is None:
        hole = Point(5, 7.3).buffer(0.04)
        board.pads.append(
            replace(
                board.pads[0], ref="H", net="", center=(5, 7.3), copper=hole, hole=hole
            )
        )
    else:
        board.edge = board.edge.difference(box(4.9, cut_y, 5.1, 9))
    report = evaluate_power_paths(board, paths)
    unresolved = {r["branch"]: r for r in report["unresolved"]}
    assert set(unresolved) == {"force", "return"}
    assert "barrel" in unresolved["return"]["reason"]
    assert "peak_drop_mv" not in unresolved["force"]


def test_channels_consume_qualified_demands_and_reject_uncovered_loads():
    _, (feed, _, back), _ = example()
    options = {"layer": 1, "outer_mm": [0.15, 0.15], "gap_mm": 0.2}
    section = power_channel(feed, back, **options)
    section.update(id="bus", cut_mm=[(7, 2), (7, 3.4)])
    result = planning.measure_channels(placement(), sections=[section], rules=BASE)
    (row,) = result["failed"]
    assert row["required_mm"] == pytest.approx(1.5)
    assert row["margin_mm"] == pytest.approx(-0.1)
    feed["peak_a"] = back["peak_a"] = 2.1
    with pytest.raises(ValueError):
        power_channel(feed, back, **options)
    with pytest.raises(ValueError):
        evaluate_power_paths(CopperBoard.plan_geometry(placement()), [feed, back])


def test_trunk_and_load_are_declared_independently_in_each_condition():
    board, paths, _ = example()
    paths[0]["role"] = "trunk"
    paths[1]["role"] = "load"
    assert evaluate_power_paths(board, paths)["status"] == "measured"
    paths[1]["condition"] = "idle"
    result = evaluate_power_paths(board, paths)
    assert {r["branch"] for r in result["unresolved"]} == {"force", "sense"}
    paths[1]["condition"] = "pulse"
    paths[2]["net"] = "P"
    assert evaluate_power_paths(board, paths)["status"] == "incomplete"


def test_parallel_via_bank_is_not_rated_by_count():
    board, paths, _ = example()
    board.vias = [Via("N", (x, 7), 0.6, 0.3, str(x)) for x in (4, 6)]
    board.traces.append(Trace("N", 2, 0.5, (4, 7), (6, 7), "bypass"))
    result = evaluate_power_paths(board, paths)
    row = next(r for r in result["unresolved"] if r["branch"] == "return")
    assert row["component_vias"] == ["4", "6"] and "bypass" in row["other_copper"]
    assert result["status"] == "incomplete"
