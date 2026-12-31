"""Read-only board views retain scale and the copper model's physical layers."""

from dataclasses import replace
from xml.etree.ElementTree import fromstring

import pytest

pytest.importorskip("shapely")
from coppertoys.copper import CopperBoard, CopperEvidenceError, PlanGeometry, Trace, Via
from coppertoys.design import Pad
from coppertoys.quality import review_svg
from coppertoys.stackup import Stackup
from shapely import box


@pytest.fixture
def board():
    land = box(2, 2, 3, 3)
    pad = Pad(
        "J",
        "A",
        "V&<5>",
        (1, 2),
        (2.5, 2.5),
        land,
        land,
        box(2.35, 2.35, 2.65, 2.65),
        True,
        ((2, box(2.1, 2.1, 2.9, 2.9)),),
        "p1",
    )
    return CopperBoard(
        [pad],
        [
            Trace(pad.net, 1, 0.2, pad.center, (4, 2.5), 't"1'),
            Trace("B", 1, 0.2, (0, 1), (8, 1), "neighbor"),
            Trace("B", 1, 0.2, (7, 5), (8, 5), "distant"),
        ],
        [Via(pad.net, (4, 2.5), 0.5, 0.2, "v")],
        [(pad.net, 1, box(0, 2, 8, 6).difference(box(3, 3, 4, 4)))],
        box(0, 0, 9, 7),
    )


def _paths(svg):
    return {
        (e.get("data-kind"), e.get("data-source")): e
        for e in svg.findall(".//{*}path[@data-kind]")
    }


def test_crop_with_and_without_zones_keeps_the_same_geometry(board):
    a = fromstring(review_svg(board, layer=1, focus="J.A"))
    b = fromstring(review_svg(board, layer=1, xy=[2.5, 2.5], net="V&<5>", pours=False))
    assert a.find("{*}g").get("transform") == b.find("{*}g").get("transform")
    on, off = _paths(a), _paths(b)
    assert on.pop(("pour", "pour:0")).get("d").count("M") == 2
    assert (
        set(on)
        == set(off)
        == {
            ("pad", "J.A"),
            ("hole", "J.A"),
            ("track", 't"1'),
            ("track", "neighbor"),
            ("via", "v"),
            ("hole", "v"),
        }
    )
    assert all(on[key].attrib == off[key].attrib for key in on)
    track = on["track", 't"1']
    assert track.get("data-net") == "V&<5>"
    assert track.get("fill") != on["track", "neighbor"].get("fill")
    assert "0.5 1.1" in on["track", "neighbor"].get("d")
    assert "4.5 1.1" in on["track", "neighbor"].get("d")


def test_plan_layer_specific_pad_and_no_reference_plane(board):
    plan = PlanGeometry(board.pads, board.traces, board.vias, board.edge)
    svg = fromstring(review_svg(plan, layer=2, focus="J.A#p1", span_mm=2))
    assert svg.get("data-evidence") == "plan"
    assert svg.get("data-layer") == "2"
    assert "Unfilled plan" in svg.find("{*}title").text
    paths = _paths(svg)
    assert set(paths) == {("pad", "J.A"), ("hole", "J.A")}
    assert "2.1 2.9" in paths["pad", "J.A"].get("d")


def test_board_edge_clips_copper_without_recentering_the_view(board):
    board.traces.append(Trace("B", 2, 0.2, (-1, 1), (1, 1), "bottom"))
    views = [
        fromstring(review_svg(board, layer=layer, xy=(0, 1), span_mm=4))
        for layer in (1, 2)
    ]
    assert {view.find("{*}g").get("transform") for view in views} == {
        "translate(0 64) scale(240.0) translate(2.0 1.0)"
    }
    copper = _paths(views[1])["track", "bottom"].get("d")
    assert "0 1.1" in copper and "1.1 1" in copper and "-" not in copper


def test_automatic_frame_and_ambiguous_terminal(board):
    view = fromstring(review_svg(board, layer=1))
    assert float(view.get("data-span-mm")) > 9
    net = fromstring(review_svg(board, layer=1, net="V&<5>", pours=False))
    assert 8 < float(net.get("data-span-mm")) < 9
    board.pads.append(replace(board.pads[0], local_id="p2"))
    with pytest.raises(ValueError, match="ambiguous"):
        review_svg(board, layer=1, focus="J.A")
    assert "J.A#p2" in review_svg(board, layer=1, focus="J.A#p2")


def test_removed_inner_lands_preserve_through_drills_and_stale_checks(board):
    board.stackup = Stackup(
        (1, 15, 16, 2),
        ("TOP", "PLANE", "SIGNAL", "BOTTOM"),
        (0.035,) * 4,
        (0.2, 1, 0.2),
        "supplied",
    )
    board.vias[0] = replace(board.vias[0], unused=(15,))
    board.zones.append(("B", 15, box(0.4, 0.4, 6, 5)))
    board._binding = ("saved", board._snapshot())
    inner = _paths(fromstring(review_svg(board, layer=15)))
    assert set(inner) == {("hole", "J.A"), ("hole", "v"), ("pour", "pour:1")}
    assert ("via", "v") in _paths(fromstring(review_svg(board, layer=16)))
    board.zones.pop()
    with pytest.raises(CopperEvidenceError, match="Stale"):
        review_svg(board, layer=15, pours=False)


@pytest.mark.parametrize(
    "params",
    [
        {"layer": True},
        {"layer": 3},
        {"net": "unknown"},
        {"focus": "J.2"},
        {"focus": "J.A", "xy": (1, 1)},
        {"xy": (float("nan"), 3)},
        {"xy": (42, 50)},
        {"pours": 1},
        {"span_mm": 0},
        {"span_mm": float("inf")},
    ],
)
def test_invalid_view_rejected(board, params):
    with pytest.raises(ValueError):
        review_svg(board, **({"layer": 1} | params))
