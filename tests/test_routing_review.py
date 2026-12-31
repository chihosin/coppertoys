"""Small geometric cases distinguish review candidates from ordinary escapes."""

import json
from dataclasses import replace
from itertools import pairwise
from math import sqrt

import pytest

pytest.importorskip("shapely")

from coppertoys._routing_review import pad_entries, pad_side_contacts, routing_jogs
from coppertoys.copper import CopperBoard, PlanGeometry, Trace, Via
from coppertoys.design import Pad
from coppertoys.review import summarize_review
from shapely import Point, Polygon, box
from shapely.affinity import rotate


def pad(shape=None):
    g = box(-1, -1, 1, 1) if shape is None else shape
    return Pad("R1", "1", "A", (1,), (0, 0), g, g, Polygon(), False, local_id="s")


def board(*traces, pads=(), vias=()):
    return CopperBoard(list(pads), list(traces), list(vias), [], box(-5, -5, 10, 10))


def chain(points):
    return [
        Trace("A", 1, 0.2, a, b, f"L{i}") for i, (a, b) in enumerate(pairwise(points))
    ]


def test_shuffled_runs_merge_collinear_links_and_measure_both_offsets():
    path = chain([(0, 0), (1, 0), (1.1, 0.1), (2, 0.1), (3, 0.1), (3.2, 0.3), (5, 0.3)])
    b = board(*path)
    result = routing_jogs(b)
    assert result["evidence"] == "supplied"
    assert result["coverage"]["windows"] == 3
    (row,) = result["findings"]
    assert row["kind"] == "compound_jog"
    assert row["offsets_mm"] == pytest.approx([0.1, 0.2])
    assert row["xy"] == (1, 0)
    assert row["primitive_ids"] == [t.primitive_id for t in path]
    reordered = [replace(t, a=t.b, b=t.a) if i % 2 else t for i, t in enumerate(path)]
    assert routing_jogs(board(*reversed(reordered))) == result
    assert routing_jogs(b, max_offset_widths=0.4)["findings"] == []
    b.vias.append(Via("A", (2.4, 0.1), 0.3, 0.15))
    assert [hit["kind"] for hit in routing_jogs(b)["findings"]] == ["jog", "jog"]
    json.dumps(result, allow_nan=False)


def test_jogs_do_not_join_unrelated_or_bridged_geometry():
    p, q, r = chain([(0, 0), (1, 0), (1.2, 0.2), (3, 0.2)])
    b = board(p, q, r)
    assert routing_jogs(PlanGeometry([], b.traces, [], b.edge))["evidence"] == "plan"
    for alternative in [
        replace(q, layer=2),
        replace(q, net="B"),
        replace(q, width=0.1),
    ]:
        assert not routing_jogs(board(p, alternative, r))["findings"]
    for where in [(1, 0), (1.1, 0.1)]:
        branch = Trace("A", 1, 0.2, where, (1.1, 2))
        assert not routing_jogs(board(p, q, r, branch))["findings"]
        via = Via("A", where, 0.4, 0.2)
        assert not routing_jogs(board(p, q, r, vias=[via]))["findings"]
    assert not routing_jogs(board(p, q, r, pads=[pad()]))["findings"]
    assert not routing_jogs(board(replace(p, a=(0.9, 0)), q, r))["findings"]
    assert not routing_jogs(board(replace(p, a=(1.5, 0)), q, r))["findings"]
    (row,) = routing_jogs(board(p, q, r, vias=[replace(via, unused=(1,))]))["findings"]
    assert row["kind"] == "jog"
    assert row["net"] == "A" and row["layer"] == 1


def test_jog_sites_preserve_paths_at_the_same_bend():
    path = chain([(0, 0), (1, 0), (1.2, 0.2), (3, 0.2)])
    jogs = routing_jogs(board(*path))
    (row,) = jogs["findings"]
    jogs["findings"].extend(
        [
            dict(row),
            dict(row, points=[*row["points"][:-1], (4, 0.2)]),
            dict(row, primitive_ids=["A", "B", "C"]),
            dict(row, points=[]),
        ]
    )
    report = {
        "checks": {"jogs": jogs},
        "requested": ["routing"],
        "evidence": "supplied",
        "policy": {},
        "status": "review",
        "advisory": ["jogs"],
        "failures": [],
        "missing": [],
    }
    family = summarize_review(report, sites=True, examples_per_check=3)["sites"]["jogs"]
    assert family["row_count"] == 5 and family["site_count"] == 3
    assert family["unresolved"] == 1
    assert [site["rows"] for site in family["examples"]] == [2, 1, 1]
    assert family["examples"][0]["pointers"] == [
        "/checks/jogs/findings/0",
        "/checks/jogs/findings/1",
    ]


def test_entry_on_branch_inside_pad_measures_perpendicular_offset():
    branch = Trace("A", 1, 0.2, (0, 0.8), (3, 0.8), "side")
    vertical = Trace("A", 1, 0.2, (0, 0), (0, 3), "stem")
    b = board(branch, vertical, pads=[pad()])
    result = pad_entries(b)
    assert result["coverage"]["entries"] == 2
    (row,) = result["findings"]
    assert row["xy"] == pytest.approx((1, 0.8))
    assert row["primitive_ids"] == ["side"]
    assert row["ref"] == "R1" and row["pin"] == "1" and row["local_id"] == "s"
    assert row["offset_mm"] == pytest.approx(0.8)
    assert row["offset_fraction"] == pytest.approx(0.8)
    assert row["deviation_deg"] == pytest.approx(0)
    assert row["off_center"] and not row["oblique"]
    assert not pad_entries(b, max_offset_fraction=0.8)["findings"]
    json.dumps(result, allow_nan=False)


def test_rotated_layer_land_and_centered_round_entry():
    shape = rotate(box(-1, -1, 1, 1), 45)
    probe = replace(pad(), layers=(1, 2), layer_shapes=((2, shape),))
    path = Trace("A", 2, 0.2, (0, 0), (2, 0))
    (entry,) = pad_entries(board(path, pads=[probe]))["findings"]
    assert entry["xy"] == pytest.approx((sqrt(2), 0))
    assert entry["deviation_deg"] == pytest.approx(45)
    assert entry["oblique"] and not entry["off_center"]
    assert entry["offset_mm"] == pytest.approx(0)
    assert not pad_entries(board(replace(path, layer=1), pads=[probe]))["findings"]
    radial = Trace("A", 1, 0.2, (2, 1), (0, 0))
    b = board(radial, pads=[pad(Point(0, 0).buffer(1))])
    assert not pad_entries(b, max_deviation_deg=0.01)["findings"]


def test_entry_split_at_edge_and_unrelated_contacts():
    path = chain([(0, -0.5), (1, -0.5), (3, -0.5)])
    b = board(*path, pads=[pad()])
    (entry,) = pad_entries(b)["findings"]
    assert entry["primitive_ids"] == ["L1"]
    assert entry["xy"] == (1, -0.5)
    for t in (
        replace(path[1], net="B"),
        replace(path[1], layer=2),
        replace(path[1], a=(1, 1), b=(3, 1)),
        replace(path[1], a=(1, 1), b=(-1, 3)),
        path[0],
    ):
        assert pad_entries(board(t, pads=[pad()]))["coverage"]["entries"] == 0
    unresolved = pad_entries(board(*path, pads=[replace(pad(), center=(5, 5))]))
    assert not unresolved["findings"]
    assert unresolved["unresolved"][0]["reason"] == "center outside land"


def test_side_contact_survives_moving_the_axis_outside_the_land():
    probe = pad()
    trace = Trace("A", 1, 0.2, (0, 1.04), (2, 1.04), "branch")
    for start, end in [(trace.a, trace.b), (trace.b, trace.a)]:
        b = board(replace(trace, a=start, b=end), pads=[probe])
        assert not pad_entries(b)["findings"]
        (row,) = pad_side_contacts(b)["findings"]
        assert row["axis_gap_mm"] == pytest.approx(0.04)
        assert row["run_mm"] == pytest.approx(1)
        assert row["overlap_area_mm2"] == pytest.approx(0.06)
        assert row["pad"] == "R1.1" and row["primitive_ids"] == ["branch"]
        assert not pad_side_contacts(b, min_run_widths=6)["findings"]
        json.dumps(row, allow_nan=False)
    for t in [
        replace(trace, net="B"),
        replace(trace, layer=2),
        replace(trace, a=(0, 0.95), b=(2, 0.95)),
        replace(trace, a=(1.05, 0), b=(2, 0)),
        replace(trace, a=(0.9, 1.04)),
        replace(trace, a=(0, 1.1), b=(2, 1.1)),
    ]:
        assert not pad_side_contacts(board(t, pads=[probe]))["findings"]
    with pytest.raises(ValueError):
        pad_side_contacts(board(), min_run_widths=-1)


def test_arguments_are_checked():
    for fn, kwargs in [
        (routing_jogs, {"max_offset_widths": 0}),
        (routing_jogs, {"max_offset_widths": True}),
        (pad_entries, {"max_deviation_deg": 91}),
        (pad_entries, {"max_offset_fraction": 1.1}),
        (pad_entries, {"max_offset_fraction": float("nan")}),
    ]:
        with pytest.raises(ValueError):
            fn(board(), **kwargs)
    for fn in [pad_entries, routing_jogs]:
        with pytest.raises(ValueError):
            fn(board(Trace("A", 1, 0.2, (0, 0), (0, 0))))
        b = board(Trace("", 1, 0.2, (1, 1), (4, 4)), Trace("A", 7, 0.2, (0, 0), (0, 2)))
        assert len(fn(b)["unresolved"]) == 2


@pytest.mark.parametrize("scale", [0.35, 2.5])
def test_side_contact_on_scaled_bottom_land(scale):
    shape = box(2 - scale, 3 - scale, 2 + scale, 3 + scale)
    probe = Pad(
        "TP7", "A", "sense", (2,), (2, 3), shape, shape, Polygon(), False, local_id="q"
    )
    x = 2 + 1.04 * scale
    trace = Trace("sense", 2, 0.2 * scale, (x, 3), (x, 3 + 2 * scale), "stub")
    (row,) = pad_side_contacts(board(trace, pads=[probe]))["findings"]
    assert row["axis_gap_mm"] == pytest.approx(0.04 * scale)
    assert row["run_mm"] == pytest.approx(scale)
    assert row["overlap_area_mm2"] == pytest.approx(0.06 * scale**2)
