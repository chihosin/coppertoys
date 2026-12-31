"""Compare independent geometric constraints with visible routing preferences."""

import json
from copy import deepcopy
from dataclasses import replace
from math import cos, dist, pi, sin

import pytest

pytest.importorskip("shapely")

from coppertoys.copper import Trace, Via
from coppertoys.review import review_plan, summarize_review
from coppertoys.route_alternatives import review_route_alternatives
from shapely import box
from test_design_planning import board as draft
from test_routing_review import board, chain, pad

POINTS = [(0, 0), (2, 0), (2.4, 0.4), (4, 0.4)]
LEFT = Trace("A", 1, 0.2, (-1, 1), POINTS[0], "before")
RIGHT = Trace("A", 1, 0.2, POINTS[-1], (5, 1.4), "after")
WINDOW = ["L0", "L1", "L2"]
STYLE = {"detours": {"minimumMm": 0.1, "parallelRangeMm": 1}}


def compare(*peers, points=POINTS, pads=(), vias=(), ids=WINDOW, **options):
    settings = {
        "minimum_mm": 0.1,
        "expand": False,
        "parallel_range_mm": 1,
        "track_keepouts": [],
    }
    return review_route_alternatives(
        board(*chain(points), *peers, pads=pads, vias=vias), ids, **(settings | options)
    )


def test_equal_length_replacement_includes_both_external_turns():
    r = compare(LEFT, RIGHT)
    original, direct, diagonal, axial = r["candidates"]
    assert r["decision"] == "simplify" and r["alternatives"] == ["axial_first"]
    assert direct["length_mm"] < original["length_mm"]
    assert direct["blockers"] == ["off axis"]
    assert diagonal["blockers"] == ["sharp turn"]
    assert max(diagonal["appearance"]["turns_deg"]) == pytest.approx(90)
    assert axial["length_saved_mm"] == pytest.approx(0)
    assert axial["bends_saved"] == 2
    assert not axial["blockers"] and not axial["tradeoffs"]
    json.dumps(r, allow_nan=False)


def test_reverse_seed_and_reverse_retained_traces_find_same_geometry():
    other = compare(replace(RIGHT, a=RIGHT.b, b=RIGHT.a), LEFT, ids=WINDOW[::-1])
    assert other["alternatives"] == ["diagonal_first"]
    assert (
        other["candidates"][2]["points_mm"][::-1]
        == compare(LEFT, RIGHT)["candidates"][3]["points_mm"]
    )


def test_equal_spacing_is_distinct_from_minimum_clearance():
    parallel = Trace("B", 1, 0.2, (2.5, 0.9), (3.5, 0.9), "parallel")
    r = compare(LEFT, RIGHT, parallel)
    original, _, _, axial = r["candidates"]
    assert axial["clearance_mm"] > original["clearance_mm"]
    assert axial["tradeoffs"] == ["existing uniform parallel spacing changed"]
    assert not axial["blockers"] and r["decision"] == "retain"
    assert (
        compare(LEFT, RIGHT, parallel, parallel_range_mm=0.2)["decision"] == "simplify"
    )
    assert compare(LEFT, RIGHT, replace(parallel, layer=2))["decision"] == "simplify"


def test_parallel_variation_and_run_length_survive_a_split_neighbor():
    left = Trace("B", 1, 0.2, (0.2, -0.4), (2, -0.4), "B1")
    right = replace(left, a=(3.4, -0.4), primitive_id="B2")
    r = compare(LEFT, RIGHT, left, right)
    old, _, _, new = r["candidates"]
    (before,) = old["appearance"]["parallel"]
    (after,) = new["appearance"]["parallel"]
    assert before["maximum_mm"] - before["minimum_mm"] == pytest.approx(0.4)
    assert after["maximum_mm"] == pytest.approx(after["minimum_mm"])
    assert after["length_mm"] == pytest.approx(3.2)
    assert r["decision"] == "simplify"


def test_pad_exit_offset_visible_even_when_first_bend_is_inside():
    pts = [(0, 0), (1, 0), (1.15, 0.15), (4, 0.15)]
    r = compare(
        replace(RIGHT, a=pts[-1], b=(5, -0.85)),
        points=pts,
        pads=[pad(box(-0.4, -0.4, 0.4, 0.4))],
    )
    _, _, diag, _ = r["candidates"]
    end = diag["appearance"]["ends"][0]
    assert end["visible_deg"] == pytest.approx(0)
    assert end["offset_mm"] == pytest.approx(0.15)
    assert "pad approach moved off axis" in diag["tradeoffs"]
    assert r["decision"] == "retain"


def test_via_approach_changes_only_when_the_bend_is_outside():
    def via(diameter):
        return compare(LEFT, vias=[Via("A", POINTS[-1], diameter, 0.2, "via")])

    exposed = via(0.5)
    assert exposed["decision"] == "retain"
    assert exposed["candidates"][3]["tradeoffs"] == ["via approach changed"]
    hidden = via(1.4)
    assert hidden["decision"] == "simplify"
    assert hidden["candidates"][3]["appearance"]["ends"][1][
        "visible_deg"
    ] == pytest.approx(180)


def test_branch_preserves_a_patch_beyond_a_short_link_but_not_a_displaced_one():
    short = replace(LEFT, a=(0, -0.13))
    top = replace(LEFT, a=(0, 1), primitive_id="other")
    side = replace(LEFT, a=(-0.5, -0.63), b=short.a, primitive_id="side")
    r = compare(short, top, side, RIGHT)
    original, direct, diagonal, axial = r["candidates"]
    assert r["anchors"][0]["kind"] == "branch"
    assert original["preserved_contacts"] == axial["preserved_contacts"] == ["side"]
    assert not axial["new_contacts"] and not axial["lost_contacts"]
    assert r["alternatives"] == ["axial_first"]
    assert "branch direction changed" in diagonal["blockers"]
    assert diagonal["lost_contacts"] == ["side"]
    assert direct["new_contacts"] == direct["lost_contacts"] == ["side"]


def test_copper_in_a_joint_disk_but_outside_connected_copper_is_ambiguous():
    spur = Trace("A", 1, 0.05, (0.15, 0.09), (0.15, 0.4), "spur")
    r = compare(LEFT, RIGHT, spur)
    assert r["decision"] == "unresolved" and not r["candidates"]
    assert r["unresolved"][0]["objects"] == ["spur"]


def test_manual_path_cannot_leave_and_reenter_terminal_or_cross_itself():
    r = compare(
        RIGHT,
        pads=[pad(box(-0.3, -0.3, 0.3, 0.3))],
        paths={"loop": [(0, 0), (1, 0), (1, 1), (0.1, 0.1), (1, -0.8), POINTS[-1]]},
    )
    loop = r["candidates"][-1]
    assert loop["new_contacts"] and "new same-net contact" in loop["blockers"]
    assert "self intersection" in loop["blockers"]


def test_legal_headings_do_not_override_keepouts_or_unconnected_holes():
    r = compare(LEFT, RIGHT, track_keepouts=[box(3, -0.2, 3.1, -0.09)])
    assert r["decision"] == "retain"
    assert "track keepout" in r["candidates"][3]["blockers"]
    unused = Via("A", (3, 0), 0.3, 0.15, "hidden", (1,))
    r = compare(LEFT, RIGHT, vias=[unused])
    assert "nonterminal drill" in r["candidates"][3]["blockers"]
    assert r["decision"] == "retain"


def test_round_caps_measure_clearance_between_polygon_vertices():
    a = pi / 128
    center = (-0.39999 * cos(a), 0.39999 * sin(a))
    v = Via("B", center, 0.4, 0.1, "v")
    r = compare(vias=[v])
    direct = r["candidates"][1]
    assert direct["clearance_mm"] == pytest.approx(0.09999)
    assert direct["clearance_margin_mm"] == pytest.approx(-0.00001)
    assert dist(*direct["limiting_feature"]["points_mm"]) == pytest.approx(0.09999)
    assert "fixed copper clearance" in direct["blockers"]


def test_missing_context_defers_positive_advice():
    for r in (
        compare(LEFT, RIGHT, parallel_range_mm=None),
        compare(LEFT, RIGHT, track_keepouts=None),
        compare(),
    ):
        assert r["decision"] == "review"
        assert r["alternatives"]


def step_design():
    d = draft()
    d.trace("P", 1, 0.2, [(2, 8), (3, 7), (5, 7), (5.4, 7.4), (7, 7.4), (8, 8.4)])
    return d


def review(d, options=STYLE):
    return review_plan(d, checks=["routing"], routing_style=options)


def step(report):
    (row,) = report["checks"]["routing_style"]["steps"]
    return row


def test_review_retains_raw_jogs_and_binds_comparison_to_settings():
    d = step_design()
    initial = deepcopy(d.docs)
    plain = review(d, "default")
    r = review(d)
    assert d.docs == initial
    assert r["checks"]["jogs"] == plain["checks"]["jogs"]
    assert "comparison" not in step(plain)
    assert step(r)["shortcut_advice"] == step(plain)["advice"]
    assert step(r)["advice"] == "simplify"
    assert (
        r["checks"]["routing_style"]["options_sha256"]
        != plain["checks"]["routing_style"]["options_sha256"]
    )
    assert "simplify" in json.dumps(summarize_review(r), allow_nan=False)
    d.prohibit(1, [(6, 6.9), (6.2, 6.9), (6.2, 7.1), (6, 7.1)], ["TRACK"])
    assert step(review(d))["advice"] == "retain"


def test_review_respects_pair_rounded_and_locked_paths():
    d = step_design()
    assert step(review(d, {"style": "rounded-45-90", **STYLE}))["advice"] == "review"
    for net in ("P", "N"):
        d.doc.append(
            (
                {"type": "NET", "id": json.dumps(["NET", net])},
                {"differentialName": "pair"},
            )
        )
    assert step(review(d))["advice"] == "review"
    d = step_design()
    uid = step(review(d))["primitive_ids"][1]
    next(r for h, r in d.doc if h.get("id") == uid)["locked"] = True
    locked = review(d)
    assert step(locked)["advice"] == "unresolved"
    assert "routing_style" in locked["missing"]


@pytest.mark.parametrize(
    "value",
    [
        None,
        {},
        {"minimumMm": 0.1, "parallelRangeMm": True},
        {"minimumMm": 0.1, "parallelRangeMm": float("nan")},
    ],
)
def test_review_rejects_incomplete_or_invalid_comparison_options(value):
    with pytest.raises(ValueError):
        review(step_design(), {"detours": value})


def test_opposing_gap_balance_uses_only_the_common_run_and_nearest_edges():
    top = Trace("B", 1, 0.2, (2.5, 1.2), (3.5, 1.2), "above")
    bottom = Trace("C", 1, 0.2, (3.7, -0.4), (3, -0.4), "below")
    far = Trace("G", 1, 0.2, (2.5, 1.35), (3.5, 1.35), "far")
    original, _, _, axial = compare(LEFT, RIGHT, top, bottom, far, parallel_range_mm=2)[
        "candidates"
    ]
    before = original["appearance"]["opposing_gaps"]
    assert before["length_mm"] == pytest.approx(0.5)
    assert before["mean_difference_mm"] == pytest.approx(0)
    assert axial["appearance"]["opposing_gaps"]["mean_difference_mm"] == pytest.approx(
        0.8
    )
    assert "less balanced opposing gaps" in axial["tradeoffs"]


def test_shorter_path_needs_length_review_even_when_direct_is_clear():
    pts = [(0, 0), (1, 1), (3, 1), (4, 0)]
    left = replace(LEFT, a=(-1, 0))
    right = replace(RIGHT, a=(4, 0), b=(5, 0))
    r = compare(left, right, points=pts)
    assert r["decision"] == "review" and not r["alternatives"]
    assert r["shorter_paths"] == ["direct"]


def test_protected_projection_blocks_a_geometrically_clear_replacement():
    feed = Trace("RF", 2, 0.1, (3, -1), (3, 0.05), "feed")
    for policy in ("required", "preferred"):
        r = compare(LEFT, RIGHT, feed, protected_nets={"RF": policy})
        assert r["decision"] == "retain"
        row = r["candidates"][3]
        assert row["clearance_mm"] is None
        field = "blockers" if policy == "required" else "tradeoffs"
        assert f"{policy} projection avoidance" in row[field]


def test_near_parallel_neighbor_at_range_limit_survives_reversal():
    t = Trace("B", 1, 0.2, (2.5, 0.9), (3.5, 0.900005), "neighbor")
    for peer in (t, replace(t, a=t.b, b=t.a)):
        r = compare(LEFT, RIGHT, peer, parallel_range_mm=0.300001)
        assert r["decision"] == "retain"
        (run,) = r["candidates"][0]["appearance"]["parallel"]
        assert run["minimum_mm"] == pytest.approx(0.3)
