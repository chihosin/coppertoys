"""A local step and the path that contains it can have different constraints."""

import json
from dataclasses import replace

import pytest

pytest.importorskip("shapely")

from coppertoys._routing_review import routing_jogs
from coppertoys.copper import Trace, Via
from coppertoys.route_alternatives import review_route_alternatives
from coppertoys.stackup import Stackup
from shapely import box
from test_routing_review import board, chain, pad


def test_expand_past_a_jog_and_locate_an_intersection_outside_the_window():
    path = chain([(0, 0), (2, 0), (2.2, 0.2), (4, 0.2), (5, 1.2)])
    path[2] = replace(path[2], a=path[2].b, b=path[2].a)
    feed = Trace("RF", 2, 0.1, (4.11, -1), (4.11, 2), "feed")
    b = board(
        feed, *reversed(path), pads=[pad()], vias=[Via("A", (5, 1.2), 0.4, 0.2, "v")]
    )
    b.stackup = Stackup(
        (1, 17, 15, 2),
        ("TOP", "SIGNAL", "PLANE", "BOTTOM"),
        (0.03,) * 4,
        (0.2,) * 3,
        "test",
    )
    b.zones = [("GND", 15, box(3, -1, 6, 2))]
    (jog,) = routing_jogs(b)["findings"]
    opts = {
        "minimum_mm": 0.1,
        "reference_nets": ("GND",),
        "protected_nets": {"RF": "preferred"},
    }
    report = review_route_alternatives(b, jog["primitive_ids"], **opts)
    assert report["window_ids"] == ["L0", "L1", "L2"]
    assert [a["kind"] for a in report["anchors"]] == ["pad", "via"]
    original, direct, diagonal, axial = report["candidates"]
    assert original["points_mm"] == [(0, 0), (2, 0), (2.2, 0.2), (4, 0.2), (5, 1.2)]
    hit, crossing = original["projections"]
    assert (
        hit["in_window"] and hit["overlap_mm2"] > 0 and not hit["centerline_intersects"]
    )
    assert not crossing["in_window"] and crossing["centerline_intersects"]
    assert crossing["primitive_id"] == "L3"
    assert crossing["intervening_layers"] == (17, 15)
    assert [r["covers_centerline"] for r in crossing["references"]] == [False, True]
    assert original["warnings"] == ["preferred projection avoidance"]
    assert not original["rejections"]
    assert not direct["axial_or_45"]
    assert diagonal["axial_or_45"] and axial["axial_or_45"]
    assert diagonal["points_mm"][1] == (1.2, 1.2)
    assert axial["points_mm"][1] == (3.8, 0)
    assert diagonal["length_mm"] == pytest.approx(axial["length_mm"])
    opts["protected_nets"] = {"RF": "required"}
    local = review_route_alternatives(b, jog["primitive_ids"], expand=False, **opts)
    assert local["primitive_ids"] == jog["primitive_ids"]
    assert len(local["candidates"][0]["projections"]) == 1
    assert local["candidates"][0]["rejections"] == ["required projection avoidance"]
    assert routing_jogs(b)["findings"] == [jog]
    json.dumps(report, allow_nan=False)


def test_report_clearance_and_drill_evidence_even_when_direct_is_shortest():
    path = chain([(0, 0), (1, 1), (3, 1), (4, 0)])
    b = board(
        *path,
        Trace("B", 1, 0.2, (1, -0.25), (3, -0.25), "other"),
        vias=[Via("C", (2, 0), 0.4, 0.2, "drilled", (1,))],
    )
    b.zones = [("GND", 1, box(0, -0.2, 4, -0.15))]
    b.pour_ids = ("z",)
    b.dynamic_pours = frozenset({(1, "z")})
    result = review_route_alternatives(
        b, ["L1"], minimum_mm=0.1, paths={"manual": [(0, 0), (2, 0), (4, 0)]}
    )
    original, direct, manual = result["candidates"]
    assert direct["length_mm"] < original["length_mm"]
    assert direct["clearance_mm"] == pytest.approx(0.05)
    assert direct["limiting_feature"]["name"] == "other"
    assert direct["limiting_drill"]["name"] == "drilled" and direct["drill_mm"] == 0
    assert direct["rejections"] == ["fixed copper clearance", "foreign drill"]
    assert manual["warnings"] == ["corner inside drill"]
    assert manual["drill_contacts"][0]["vertices"] == [1]
    assert not original["rejections"]


def test_stop_at_locked_segment_and_branch_in_seed_order():
    b = board(
        *chain([(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)]),
        Trace("A", 1, 0.2, (3, 0), (3, 1), "branch"),
    )
    opts = {"minimum_mm": 0.1, "locked_ids": ("L0",)}
    report = review_route_alternatives(b, ["L2", "L1"], **opts)
    assert report["primitive_ids"] == ["L2", "L1"]
    assert [a["kind"] for a in report["anchors"]] == ["branch", "locked"]
    assert report["anchors"][0]["tracks"] == ["L3", "branch"]
    assert report["candidates"][0]["points_mm"] == [(3, 0), (2, 0), (1, 0)]
    for seed in (["L0"], ["L2", "branch"], ["L1", "L3"]):
        blocked = review_route_alternatives(b, seed, **opts)
        assert blocked["status"] == "unresolved" and not blocked["candidates"]


def test_stop_on_interior_anchors_cycles_or_uncertain_identity():
    line = chain([(0, 0), (2, 0)])
    for b in (
        board(*line, Trace("A", 1, 0.2, (1, 0), (1, 1), "branch")),
        board(*line, vias=[Via("A", (1, 0), 0.4, 0.2, "v")]),
        board(*line, pads=[pad(box(0.8, -0.2, 1.2, 0.2))]),
        board(*chain([(0, 0), (2, 0), (1, 1), (0, 0)])),
    ):
        report = review_route_alternatives(b, ["L0"], minimum_mm=0)
        assert report["status"] == "unresolved"
        assert report["unresolved"] and not report["candidates"]
    with pytest.raises(ValueError):
        review_route_alternatives(board(*line, *line), ["L0"], minimum_mm=0.1)


@pytest.mark.parametrize(
    "opts",
    [
        {"paths": {"wrong start": [(1, 0), (2, 0)]}},
        {"paths": {"bad point": [(0, 0), (float("nan"), 0), (2, 0)]}},
        {"locked_ids": ["missing"]},
        {"protected_nets": {"A": "required"}},
        {"protected_nets": {"missing": "preferred"}},
        {"protected_nets": {"A": "typo"}},
    ],
)
def test_reject_unbound_inputs(opts):
    with pytest.raises(ValueError):
        review_route_alternatives(
            board(*chain([(0, 0), (2, 0)])), ["L0"], minimum_mm=0.1, **opts
        )


def test_plan_checks_fixed_envelopes_but_never_claims_reference_coverage():
    from coppertoys.copper import PlanGeometry
    from coppertoys.geometry import features

    traces = [
        *chain([(0, 0), (2, 0)]),
        Trace("RF", 2, 0.2, (1, -1), (1, 1), "feed"),
        Trace("B", 1, 0.2, (0, 0.25), (2, 0.25), "neighbor"),
    ]
    plan = PlanGeometry([], traces, [], box(-5, -5, 5, 5))
    opts = {
        "minimum_mm": 0.1,
        "protected_nets": {"RF": "preferred"},
        "reference_nets": ["GND"],
    }
    report = review_route_alternatives(plan, ["L0"], plan_layers=(1, 17, 15, 2), **opts)
    direct = report["candidates"][1]
    assert direct["clearance_mm"] == pytest.approx(0.05)
    assert direct["rejections"] == ["fixed copper clearance"]
    assert report["evidence"] == "plan"
    assert "reference copper coverage" in report["unverified"]
    (hit,) = direct["projections"]
    assert hit["intervening_layers"] == (17, 15)
    assert hit["references"] == []
    inferred = review_route_alternatives(plan, ["L0"], **opts)
    assert inferred["candidates"][1]["projections"][0]["intervening_layers"] is None
    with pytest.raises(ValueError):
        list(features(plan))


def test_copper_only_branch_and_new_same_net_contact_are_visible():
    path = chain([(0, 0), (1, 1), (3, 1), (4, 0)])
    side = Trace("A", 1, 0.2, (2, -0.14), (2, -1), "spur")
    report = review_route_alternatives(board(*path, side), ["L1"], minimum_mm=0)
    assert report["candidates"][1]["new_contacts"] == ["spur"]
    assert "new same-net contact" in report["candidates"][1]["warnings"]
    ambiguous = review_route_alternatives(
        board(*chain([(0, 0), (4, 0)]), side), ["L0"], minimum_mm=0
    )
    assert ambiguous["status"] == "unresolved"
    assert ambiguous["unresolved"][0]["objects"] == ["spur"]


def test_contact_at_anchor_does_not_exempt_rest_of_locked_trace():
    route = board(*chain([(0, 0), (0, 2), (4, 2), (4, 0), (2, 0)]))
    report = review_route_alternatives(route, ["L1"], locked_ids=["L3"], minimum_mm=0)
    old, direct = report["candidates"][:2]
    assert not old["new_contacts"]
    assert direct["new_contacts"] == ["L3"]
    assert "new same-net contact" in direct["warnings"]


def test_repeated_pin_uses_the_physical_land_at_the_anchor():
    path = chain([(0, 0), (2, 0), (2.4, 0.4), (4, 0.4)])
    start = pad(box(-0.5, -0.5, 0.5, 0.5))
    other = replace(pad(box(5, 5, 6, 6)), center=(5.5, 5.5), local_id="other")
    for pads in ([start, other], [other, start]):
        report = review_route_alternatives(
            board(*path, pads=pads), ["L1"], minimum_mm=0
        )
        diagonal = report["candidates"][2]
        end = diagonal["appearance"]["ends"][0]
        assert end["visible_deg"] == pytest.approx(0)
        assert end["offset_mm"] == pytest.approx(0.4)
        assert report["anchors"][0]["lands"] == ["R1.1#s"]


def test_duplicate_via_id_cannot_hide_a_foreign_drill():
    near = Via("C", (1, 0), 0.4, 0.2, "drilled")
    far = replace(near, at=(8, 8))
    b = board(*chain([(0, 0), (2, 0)]), vias=[near, far])
    with pytest.raises(ValueError):
        review_route_alternatives(b, ["L0"], minimum_mm=0.1)
