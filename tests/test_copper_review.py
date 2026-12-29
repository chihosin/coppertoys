"""Synthetic conductor unions and independent film contours in board mm."""

import json
from dataclasses import replace
from math import sqrt

import pytest

pytest.importorskip("shapely")
from coppertoys import quality
from coppertoys.copper import CopperBoard, CopperEvidenceError, PlanGeometry, Trace, Via
from shapely import LineString, Point, Polygon, box
from shapely.affinity import translate


def coupon():
    return CopperBoard(
        [],
        [Trace("S", 1, 0.2, (-1, -1), (1, 1), "diag")],
        [],
        [("S", 1, box(-2, -2, 0, 2))],
        box(-3, -3, 3, 3),
        pour_ids=("plane",),
    )


def test_diag_against_fill_has_one_void_with_no_centerline_or_pad_candidates():
    board = coupon()
    assert not quality.routing_profile(board.traces, shorter_than=0)["acute_junctions"]
    assert not quality.pad_notches(board)["exposed"]
    report = quality.copper_notches(board)
    json.dumps(report, allow_nan=False)
    (hit,) = report["findings"]
    assert hit["net"] == "S" and hit["layer"] == 1
    assert hit["angle"] == pytest.approx(45)
    assert hit["probe_angle"] == pytest.approx(45)
    assert hit["xy"] == pytest.approx((0, sqrt(2) * 0.1))
    assert hit["primitive_ids"] == ["diag", "plane"]
    assert not report["unresolved"]
    assert not quality.copper_notches(board, layer=2)["findings"]
    cover = box(-0.5, -0.5, 1.5, 1.5)
    board.zones.extend([("S", 2, cover), ("P", 1, cover)])
    board.pour_ids += ("bottom", "power")
    assert quality.copper_notches(board)["findings"] == [hit]
    board.zones.append(("S", 1, cover))
    board.pour_ids += ("bridge",)
    assert not quality.copper_notches(board)["findings"]


def test_via_attribution_and_radial_approach():
    board = coupon()
    via = Via("S", (0, 0), 0.8, 0.3, "via")
    board = replace(board, zones=[], pour_ids=(), vias=[via])
    assert not quality.copper_notches(board)["findings"]
    board.traces = [Trace("S", 1, 0.2, (-1, 0.4), (0, 0.4), "offset")]
    (hit,) = quality.copper_notches(board)["findings"]
    assert hit["primitive_ids"] == ["offset", "via"]
    assert hit["angle"] == pytest.approx(41.41, abs=0.1)


def test_hole_winding_distinguishes_empty_wedges_from_outward_tips():
    board = coupon()
    triangle = Polygon([(0, 0), (1, 0), (1, 1), (1, 1)])
    board.traces.clear()
    board.zones = [("S", 1, triangle)]
    assert not quality.copper_notches(board)["intrinsic"]
    board.zones = [("S", 1, box(-2, -2, 2, 2).difference(triangle))]
    report = quality.copper_notches(board)
    assert not report["findings"]
    (group,) = report["intrinsic"]
    assert group["count"] == report["coverage"]["intrinsic"] == 2
    assert group["angle"] == pytest.approx(45)


def test_small_facets_require_support_at_the_chosen_scale():
    board = coupon()
    board.traces.clear()
    nick = Polygon([(0, 0), (1, 0), (0.99, 0.01), (1, 0.01), (1, 1), (0, 1)])
    board.zones = [("S", 1, nick)]
    assert not quality.copper_notches(board)["intrinsic"]
    report = quality.copper_notches(board, probe_mm=0.005)
    assert report["intrinsic"][0]["angle"] == pytest.approx(45)


def test_film_reads_own_contour_and_reports_uncertain_attribution():
    board = coupon()
    image = board.zones[0][2].union(
        LineString([(-1, -1), (1, 1)]).buffer(0.1, quad_segs=64)
    )
    image = translate(image, xoff=0.001)
    (hit,) = quality.copper_notches(board, layer=1, image=image)["findings"]
    assert hit["xy"] == pytest.approx((0.001, sqrt(2) * 0.1))
    assert hit["primitive_ids"] == ["diag", "plane"]
    assert not quality.copper_notches(
        board, layer=1, image=image.union(box(-1, -2, 2, 2))
    )["findings"]
    unknown = quality.copper_notches(board, layer=2, image=image)
    assert not unknown["findings"] and len(unknown["unresolved"]) == 1
    board.traces.append(replace(board.traces[0], net="G", primitive_id="foreign"))
    conflict = quality.copper_notches(board, layer=1, image=image)
    assert not conflict["findings"] and conflict["unresolved"][0]["net"] is None


def test_registered_gerber_uses_actual_clear_and_dark_exposures():
    pytest.importorskip("gerbonara")
    from coppertoys.artwork import gerber_geometry
    from gerbonara import GerberFile

    source = """G04 Flood*
%FSLAX45Y45*%
%MOMM*%
%ADD10R,2X4*%
%ADD11C,0.2*%
%ADD12R,1X2*%
D10*
X-100000Y0D03*
D11*
X-100000Y100000D02*
X100000Y-100000D01*
"""

    def inspect(extra):
        image = gerber_geometry(GerberFile.from_string(source + extra + "M02*\n"))
        return quality.copper_notches(coupon(), layer=1, image=image)

    (hit,) = inspect("")["findings"]
    assert hit["angle"] == pytest.approx(45)
    assert hit["primitive_ids"] == ["diag", "plane"]
    assert not inspect("D12*\nX0Y0D03*\n")["findings"]
    cut = inspect("%LPC*%\nD12*\nX0Y0D03*\n")
    assert not cut["findings"] and not cut["unresolved"]


def test_coverage_requires_same_net_layer_width_and_both_round_caps():
    board = coupon()
    trace = board.traces[0]
    board.traces.extend([replace(trace, net="", primitive_id="unnamed")])
    board.pour_ids = ()
    board.zones.extend(
        [("S", 2, board.edge), ("G", 1, board.edge), ("", 1, board.edge)]
    )
    board.zones.append(("S", 1, box(0, -1, 1, 1)))
    result = quality.track_coverage(board)
    assert not result["findings"]
    assert result["coverage"]["by_layer_net"][0]["partial"] == 1
    assert result["unresolved"][0]["primitive_ids"] == ["unnamed"]
    board.zones.append(("S", 1, box(0, -2, 2, 2)))
    result = quality.track_coverage(board)
    json.dumps(result, allow_nan=False)
    assert result["coverage"]["covered"] == 1
    (hit,) = result["findings"]
    assert hit["primitive_ids"] == ["diag"]
    assert hit["xy"] == (0, 0)
    assert board.traces[0] == trace


@pytest.mark.parametrize("check", [quality.track_coverage, quality.copper_notches])
def test_stale_and_planned_copper_rejected(check):
    board = coupon()
    with pytest.raises(ValueError, match="physical"):
        check(PlanGeometry(board.pads, board.traces, board.vias, board.edge))
    board._binding = ("saved", board._snapshot())
    board.traces.clear()
    with pytest.raises(CopperEvidenceError, match="Stale"):
        check(board)


@pytest.mark.parametrize(
    "options",
    [
        {"probe_mm": 0},
        {"angle_tolerance_deg": 45},
        {"match_tolerance_mm": float("nan")},
        {"layer": True},
        {"layer": 15},
        {"image": box(0, 0, 1, 1)},
        {"layer": 1, "image": Point(0, 0)},
        {"layer": 2, "image": Polygon()},
    ],
)
def test_invalid_scales_layers_and_artwork_rejected(options):
    with pytest.raises(ValueError):
        quality.copper_notches(coupon(), **options)
