"""Shared centerline semantics for measurement, review and planning."""

from dataclasses import replace
from itertools import product

import pytest

pytest.importorskip("shapely")

from coppertoys._routing_review import routing_jogs
from coppertoys.copper import Trace
from coppertoys.geometry import track_details
from coppertoys.planning._space import Space
from coppertoys.quality import routing_profile
from test_design_planning import board
from test_routing_review import board as copper_board


def pair(a, b, c, d):
    return Trace("P", 1, 0.2, a, b, "left"), Trace("P", 1, 0.2, c, d, "right")


def permutations(first, second):
    for flip, reverse_a, reverse_b in product((False, True), repeat=3):
        a = replace(first, a=first.b, b=first.a) if reverse_a else first
        b = replace(second, a=second.b, b=second.a) if reverse_b else second
        yield (b, a) if flip else (a, b)


@pytest.mark.parametrize(
    "lines",
    [
        pair((-1, -1), (0.254e-6, 1.27e-6), (0, 0), (1, 0)),
        pair((-1, -1), (0.508e-6, 1.016e-6), (0, 0), (1, 0)),
        pair((-1, 0), (0, 0), (1.27e-6, -0.254e-6), (1, -1)),
        pair((-1, 0), (0, 0), (0.7e-6, 1.03e-6), (1, 1)),
        pair((-1, 0), (1.2e-6, 0), (0.4e-6, 0.9e-6), (1, 1)),
    ],
)
def test_isolated_rounded_endpoints_form_one_symmetric_bend(lines):
    locations = set()
    for traces in permutations(*lines):
        details = track_details(traces, shorter_than=0)
        assert [(s["a"], s["b"]) for s in details["segments"]] == [
            (t.a, t.b) for t in traces
        ]
        (hit,) = details["junctions"]
        assert hit["degree"] == 2
        assert hit["angle"] == pytest.approx(135, abs=0.001)
        assert not routing_profile(traces, shorter_than=0)["acute_junctions"]
        locations.add(hit["xy"])
    assert len(locations) == 1


@pytest.mark.parametrize("gap", [0, 0.6e-6])
def test_short_passing_arm_still_has_a_real_acute_angle(gap):
    for traces in permutations(*pair((-1, 0), (1.5e-6, 0), (0, gap), (-1, 1))):
        (hit,) = routing_profile(traces, shorter_than=0)["acute_junctions"]
        assert hit["degree"] == 3
        assert hit["angle"] == pytest.approx(45)


def test_endpoint_recovery_cannot_bridge_crowded_or_unrelated_lines():
    a, b = pair((-1, 0), (0, 0), (1.25e-6, 0), (1, 1))
    for other in (
        replace(b, layer=2),
        replace(b, net="Q"),
        replace(b, a=(1.9e-6, 0)),
        replace(b, width=2e-6),
        replace(b, b=(2e-6, 0)),
        replace(b, a=(1.25e-6, -1), b=(1.25e-6, 1)),
    ):
        assert not track_details([a, other], shorter_than=0)["junctions"]
    c = replace(b, b=(1, -1), primitive_id="third")
    details = track_details([a, b, c], shorter_than=0)
    hits = details["junctions"]
    assert len(details["unresolved"]) == 2
    assert {r["reason"] for r in details["unresolved"]} == {"competing track"}
    assert [set(h["primitive_ids"]) for h in hits] == [{"right", "third"}]


def test_recovered_bend_participates_in_jog_windows():
    a, b = pair((0, 0), (1.27, 0), (1.27 + 1.2e-6, 0), (1.47, 0.2))
    c = replace(b, a=b.b, b=(3, 0.2), primitive_id="last")
    (hit,) = routing_jogs(copper_board(a, b, c))["findings"]
    assert hit["kind"] == "jog"
    assert hit["primitive_ids"] == ["left", "right", "last"]


def test_planner_rejects_a_real_fold_across_a_rounded_contact():
    d = board()
    d.trace("P", 1, 0.2, [(3, 7.62), (5.08, 7.62)])
    space = Space(d, "P", 0.1, 0.15, None)
    start = (5.08 + 1.1e-6, 7.62 + 1.2e-6)
    assert space.track(1, [start, (6, 8.54)], 0.2)
    assert not space.track(1, [start, (4, 8.7)], 0.2)


def test_bypass_uses_both_original_lengths_without_a_synthetic_leg():
    from math import dist

    from coppertoys import quality
    from test_quality_inspection import fixture

    b = fixture()
    trace = b.traces.pop()
    gap = 1.25e-6
    a = replace(trace, b=(2.032, 3.048), primitive_id="a")
    z = replace(trace, a=(2.032, 3.048 + gap), primitive_id="z")
    request = {
        "load": ("U1", "1"),
        "supply": ("C1", "1"),
        "ground": ("C1", "2"),
        "net": "V",
        "reference": "G",
        "layer": 2,
    }
    for lines in permutations(a, z):
        b.traces[1:] = lines
        result = quality.bypass_paths(b, [request], fitted={"U1", "C1"}, via_length=1.6)
        (via,) = result["evaluated"][0]["first"]
        assert via["id"] == "far"
        assert via["length_mm"] == pytest.approx(
            dist(a.a, a.b) + dist(z.a, z.b), abs=1e-10
        )
        assert via["path"][-2:] == ("a", "z")


def test_parallel_near_contact_is_independent_of_record_order():
    lines = pair((-2, 0), (1, 0), (-1, 0.5e-6), (2, 0.5e-6))
    samples = set()
    for traces in permutations(*lines):
        hits = track_details(traces, shorter_than=0)["junctions"]
        samples.add(tuple(sorted((h["xy"], h["degree"], h["angle"]) for h in hits)))
    assert len(samples) == 1


@pytest.mark.parametrize("x", [0, 2.54, 5.08])
def test_double_rounding_tie_is_independent_of_board_origin(x):
    b = x + 1.27e-6
    for traces in permutations(*pair((x - 1, x), (x, x), (b, b), (b + 1, b + 1))):
        (hit,) = track_details(traces, shorter_than=0)["junctions"]
        assert hit["degree"] == 2 and hit["angle"] == pytest.approx(135)
    outside = b + 1e-12
    near = pair((x - 1, x), (x, x), (outside, outside), (b + 1, b + 1))
    assert not track_details(near, shorter_than=0)["junctions"]


def test_close_branches_on_an_unsplit_track_stay_distinct():
    trunk, arm = pair((0, 0), (3, 0), (1, 0), (1, 1))
    other = replace(arm, a=(1.000002, 0), b=(1.000002, -1), primitive_id="other")
    hits = track_details([trunk, arm, other], shorter_than=0)["junctions"]
    assert len(hits) == 4 and {hit["degree"] for hit in hits} == {3}
    assert {hit["xy"] for hit in hits} == {(1, 0), (1.000002, 0)}


def test_near_parallel_gap_uses_the_overlap_regardless_of_track_direction():
    from coppertoys.geometry import parallel_sections

    a, b = pair((0, 0), (2, 0), (-1, 1), (1, 1.000006))
    for peer in (b, replace(b, a=b.b, b=b.a)):
        (overlap,) = parallel_sections([a], [peer])
        assert overlap["gap"] == pytest.approx(
            1.000003 - (a.width + b.width) / 2, abs=1e-10
        )
