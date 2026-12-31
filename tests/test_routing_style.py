import json
import math

import pytest
from coppertoys.review import review_plan, summarize_review
from test_design_planning import board


def style(d, request="orthogonal-45", **kwargs):
    result = review_plan(d, checks=["routing"], routing_style=request, **kwargs)
    return result["checks"]["routing_style"]


def test_source_axes_and_roundoff():
    d = board()
    for i in range(8):
        a = math.radians(45 * i)
        d.trace("P", 1, 0.1, [(6, 7), (6 + math.cos(a), 7 + math.sin(a))])
    d.trace("P", 1, 0.1, [(7, 8), (9, 8.1)])
    d.trace("P", 2, 0.1, [(9, 8.1), (7, 8)])
    result = style(d)
    assert result["coverage"]["lines"] == 10
    assert result["coverage"]["branches"] == 1
    assert not result["bends"]
    for r in result["findings"]:
        assert r["kind"] == "off_axis"
        assert r["deviation_deg"] == pytest.approx(2.862405, abs=1e-6)
        assert r["transverse_mm"] == pytest.approx(0.1)
    assert len(result["findings"]) == 2


def test_junctions_separate_anchors_branches_and_turns():
    d = board()
    d.trace("P", 1, 0.1, [(3, 6), (4, 6), (4, 7), (5, 8), (7, 8)])
    d.trace("P", 1, 0.1, [(6, 8), (6, 9)])
    r = style(d)
    assert r["coverage"]["branches"] == 1
    assert [a["change_deg"] for a in r["bends"]] == pytest.approx([90, 45, 45])
    assert [a["kind"] for a in r["findings"]] == ["sharp_turn"]
    d.via("P", 4, 6, 0.5, 0.25)
    assert not style(d)["findings"]


def test_arcs_have_only_source_vertices():
    d = board()
    d.arc("P", 1, 0.1, (4, 7), (5, 8), -90)
    r = style(d)
    assert r["coverage"]["lines"] == 0
    assert r["coverage"]["arcs"] == 1
    assert not r["bends"]
    assert [f["kind"] for f in r["findings"]] == ["unexpected_arc"]
    assert r["arcs"][0]["radius_mm"] == pytest.approx(1)
    assert r["arcs"][0]["length_mm"] == pytest.approx(math.pi / 2)


def test_tolerance_is_explicit_and_perpendicular():
    d = board()
    d.trace("P", 1, 0.1, [(4, 7), (5, 8.0019)])
    d.trace("N", 1, 0.1, [(4, 9), (5, 9.0011)])
    assert len(style(d)["findings"]) == 2
    s = style(d, {"inputGridMm": 0.001})
    assert s["lines"][0]["transverse_mm"] == pytest.approx(0.0019 / math.sqrt(2))
    assert s["lines"][0]["grid_compatible"]
    assert len(s["findings"]) == 1
    d.trace("P", 1, 0.1, [(7, 8), (7.0005, 8)])
    assert (
        style(d, {"inputGridMm": 0.001})["unresolved"][0]["reason"]
        == "uncertain_heading"
    )


def test_opt_in_preferences_and_scope(tmp_path):
    d = board()
    d.trace("P", 1, 0.1, [(3, 6), (4, 6), (5, 7)])
    d.trace("N", 1, 0.1, [(3, 7), (4, 7), (5, 8)])
    md = tmp_path / "DESIGN.md"
    md.write_text("`@pcb.json`")

    def profile(**prefs):
        (tmp_path / "pcb.json").write_text(
            json.dumps({"format": "easyeda.pcb-intent.v1", "routingPreferences": prefs})
        )
        return review_plan(d, checks=["routing"], profile=md)

    assert "routing_style" not in profile(preferCenteredPadEntry=False)["checks"]
    report = profile(style="orthogonal-45", netStyles={"P": "rounded-45-90"})
    assert [r["net"] for r in report["checks"]["routing_style"]["findings"]] == ["P"]
    with pytest.raises(ValueError):
        style(d, "rounded-45-90", profile=md)
    assert "routing_style" not in review_plan(d, checks=["silk"], profile=md)["checks"]
    with pytest.raises(ValueError):
        review_plan(d, checks=["silk"], routing_style="default")
    for bad in (
        {"style": "free-angle-rounded"},
        {"netStyles": {}},
        {"style": True},
        {"style": "orthogonal-45", "minimumRadiusMm": True},
        {"preferCenteredPadEntry": 1},
    ):
        with pytest.raises(ValueError):
            profile(**bad)
    assert (
        profile(style="orthogonal-45", netStyles={"UNKNOWN": "rounded-45-90"})["status"]
        == "incomplete"
    )


def test_bound_exceptions_never_hide_a_hard_corner():
    d = board()
    ids = d.trace("P", 1, 0.1, [(3, 6), (4, 6.1), (5, 7)])
    rev = style(d)["revision"]
    path = {
        "revision": rev,
        "net": "P",
        "layer": 1,
        "primitive_ids": ids,
        "reason": "Declared taper",
    }
    req = {"paths": [path]}
    result = style(d, req)
    assert [f["kind"] for f in result["findings"]] == [
        "unrounded_exception",
        "non_tangent",
    ]
    assert result["lines"][0]["reason"] == path["reason"]
    for invalid in (
        [path, path],
        [dict(path, net="N")],
        [dict(path, reason="")],
        [dict(path, layer=True)],
    ):
        with pytest.raises(ValueError):
            style(d, {"paths": invalid})
    d.trace("N", 1, 0.1, [(3, 7), (4, 8)])
    with pytest.raises(ValueError):
        style(d, req)


@pytest.mark.parametrize(
    "end", [(10.17, 4.13, 0), (10.17, 4, 0), (10, 4, 0), (10.2, 3.8, 0)]
)
def test_planner_checks_off_grid_end_without_changing_legacy(end):
    from coppertoys import planning
    from test_design_planning import GRID

    d = board()
    d.place({"B": end}, movable={"B"})
    saved = json.dumps(d.docs)

    def route(**kw):
        return planning.route(d, "A.1", "B.1", **GRID, **kw)

    old = route()
    if end[1] == 4.13:
        assert any(row["kind"] == "off_axis" for row in style(old.design)["findings"])
    new = route(routing_style="orthogonal-45")
    assert new.legs == route(routing_style="orthogonal-45").legs
    assert new.legs[0][1][-1] == pytest.approx(end[:2])
    assert not style(new.design)["findings"]
    assert route().legs == old.legs
    with pytest.raises(ValueError):
        route(routing_style="rounded-45-90")
    with pytest.raises(ValueError):
        route(routing_style="orthogonal-45", max_nodes=1)
    assert json.dumps(d.docs) == saved


def test_short_step_has_context_and_is_retained():
    d = board()
    d.place({"B": (10.17, 4.13, 0)}, movable={"B"})
    ids = d.trace("P", 1, 0.2, ["A.1", (9.5, 4), (9.63, 4.13), "B.1"])
    result = style(d)
    assert not result["findings"]
    (step,) = result["steps"]
    assert step["advice"] == "retain_over_oblique_shortcut"
    assert all(row["step_indices"] == [0] for row in result["exits"])
    assert step["step_lengths_mm"] == pytest.approx([0.13 * math.sqrt(2)])
    assert {r["pad"] for r in result["exits"]} == {"A.1", "B.1"}
    assert all(r["termination"] == "land" for r in result["exits"])
    d.via("P", 9.5, 4, 0.5, 0.2)
    changed = style(d)
    first = next(r for r in changed["exits"] if r["pad"] == "A.1")
    assert first["termination"] == "via"
    assert first["primitive_ids"] == ids[:1]
    assert first["endpoint_in_drill"]


@pytest.mark.parametrize("sign", [-1, 1])
def test_rounded_join_is_analytic_and_reversible(sign):
    d = board()
    y = 7 + sign
    d.trace("P", 1, 0.1, [(3, 7), (4, 7)])
    d.arc("P", 1, 0.1, (5, y), (4, 7), sign * 90)
    d.trace("P", 1, 0.1, [(5, y), (5, y + sign)])
    result = style(d, "rounded-45-90")
    assert not result["findings"]
    assert len(result["bends"]) == 2
    assert [r["tangent_error_deg"] for r in result["bends"]] == pytest.approx(
        [0, 0], abs=1e-8
    )
    req = {"style": "rounded-45-90", "minimumRadiusMm": 1.1}
    assert [r["kind"] for r in style(d, req)["findings"]] == ["small_radius"]


def test_smooth_composite_and_wrong_total_sweep():
    d = board()
    middle = (4 + math.sqrt(0.5), 8 - math.sqrt(0.5))
    d.arc("P", 1, 0.1, (4, 7), middle, -45)
    d.arc("P", 1, 0.1, middle, (5, 8), -45)
    result = style(d, "rounded-45-90")
    assert not result["findings"]
    assert result["arcs"][0]["bend_sweep_deg"] == pytest.approx(90)
    d.arc("P", 1, 0.1, (6, 7), (7, 8), 270)
    assert "unexpected_sweep" in [
        r["kind"] for r in style(d, "rounded-45-90")["findings"]
    ]


def test_free_angle_curves_require_valid_boundary_joins():
    d = board()
    a = d.trace("P", 1, 0.1, [(3, 6), (4, 6.1)])
    b = d.arc("P", 1, 0.1, (4, 6.1), (5, 7), -38)
    path = {
        "revision": style(d)["revision"],
        "net": "P",
        "layer": 1,
        "primitive_ids": a + [b],
        "reason": "Custom launch",
    }
    assert [r["kind"] for r in style(d, {"paths": [path]})["findings"]] == [
        "non_tangent"
    ]
    path.update(primitive_ids=a)
    assert "unrounded_exception" in {
        r["kind"] for r in style(d, {"paths": [path]})["findings"]
    }


def test_no_routes_are_incomplete_and_summaries_preserve_reasons():
    d = board()
    report = review_plan(d, checks=["routing"], routing_style="default")
    assert report["status"] == "incomplete"
    brief = summarize_review(report, sites=True, examples_per_check=0)
    assert not brief["unmapped"]
    assert brief["groups"]["routing_style"]["unresolved_reasons"] == {
        "empty_selection": 1
    }
    assert not brief["sites"]["routing_style"]["examples"]


def test_declared_pair_needs_consistent_settings():
    d = board()
    for i, n in enumerate(("P", "N")):
        d.doc.append(
            ({"type": "NET", "id": json.dumps(["NET", n])}, {"differentialName": "X"})
        )
        d.trace(n, 1, 0.1, [(5, 7 + i), (7, 7 + i)])
    req = {"netStyles": {"P": "rounded-45-90"}}
    assert style(d, req)["unresolved"][0]["reason"] == "conflicting_pair_styles"
    req["netStyles"]["N"] = "rounded-45-90"
    assert not style(d, req)["unresolved"]


def test_unresolved_copper_preserves_authored_geometry_only_when_requested():
    from coppertoys.copper import UnsupportedCopper

    d = board()
    d.trace("P", 1, 0.1, [(3, 7), (5, 7.5)])
    d.doc.append(
        (
            {"type": "TEARDROP", "id": "unknown"},
            {"layerId": 1, "netName": "P", "path": [["R", 0, 0, 1, 1, 0, 0]]},
        )
    )
    for opts in (
        {"checks": ["routing"]},
        {"checks": ["routing", "copper"], "routing_style": "default"},
    ):
        with pytest.raises(UnsupportedCopper):
            review_plan(d, **opts)
    report = review_plan(d, checks=["routing"], routing_style="default")
    result = report["checks"]["routing_style"]
    assert report["status"] == "incomplete" and result["unresolved"]
    assert result["coverage"]["lines"] == 1
    assert result["coverage"]["bends"] is None and result["coverage"]["exits"] is None
    assert result["findings"][0]["kind"] == "off_axis"
    assert not summarize_review(report, sites=True)["unmapped"]


def test_off_axis_tangent_path_keeps_the_request_and_scope():
    d = board()
    delta = (math.cos(math.pi / 6), math.sin(math.pi / 6))
    a = (4, 7)
    b = (4 + delta[0] - delta[1], 7 + delta[0] + delta[1])
    ids = d.trace("P", 1, 0.1, [(4 - delta[0], 7 - delta[1]), a])
    ids.append(d.arc("P", 1, 0.1, a, b, -90))
    ids.extend(d.trace("P", 1, 0.1, [b, (b[0] - delta[1], b[1] + delta[0])]))
    rev = style(d)["revision"]
    req = {
        "paths": [
            {
                "net": "P",
                "layer": 1,
                "revision": rev,
                "primitive_ids": ids,
                "reason": "Launch",
            }
        ]
    }
    result = style(d, req)
    assert not result["findings"] and len(result["bends"]) == 2
    ids.pop(1)
    assert len(result["options"]["paths"][0]["primitive_ids"]) == 3
    with pytest.raises(ValueError):
        style(d, req)


def test_ordinary_route_reaches_bottom_pad_through_permitted_via():
    from coppertoys import planning
    from shapely import box
    from test_design_planning import GRID, VIA

    d = board(back=True)
    d.prohibit(2, box(0, 0, 5, 12).exterior.coords, ["VIA"])
    d.prohibit(1, box(8, 0, 14, 12).exterior.coords, ["VIA"])
    options = dict(
        GRID,
        layers=(1, 2),
        max_vias=1,
        via=VIA,
        via_cost=1,
        routing_style="orthogonal-45",
    )
    route = planning.route(d, "A.1", "B.1", **options)
    assert [layer for layer, _ in route.legs] == [1, 2]
    result = style(route.design)
    assert not result["findings"]
    assert {row["layer"] for row in result["exits"]} == {1, 2}
    assert all(row["termination"] == "via" for row in result["exits"])


@pytest.mark.parametrize("blocked_y", [4, 4.5])
def test_off_grid_route_checks_both_orders_and_bounds(blocked_y):
    from coppertoys import planning
    from shapely import LineString, box
    from test_design_planning import GRID

    d = board()
    d.place({"B": (10.17, 4.5, 0)}, movable={"B"})
    obstacle = box(5, blocked_y - 0.03, 7, blocked_y + 0.03)
    options = dict(GRID, routing_style="orthogonal-45", bounds=(2, 4, 10.18, 4.51))
    route = planning.route(d, "A.1", "B.1", reserved={1: obstacle}, **options)
    path = LineString(route.legs[0][1])
    assert path.distance(obstacle) > GRID["width"] / 2
    assert len(path.coords) == 3
    assert not style(route.design)["findings"]
    with pytest.raises(ValueError, match="No route"):
        planning.route(d, "A.1", "B.1", reserved={1: box(5, 3.9, 7, 4.6)}, **options)


@pytest.mark.parametrize("sign", [-1, 1])
def test_s_bend_uses_separate_analytic_arcs(sign):
    d = board()
    a = (4, 7)
    x = math.sqrt(0.5)
    b = (4 + x, 7 + sign * (1 - x))
    c = (4 + 3 * x, 7 + sign * 3 * (1 - x))
    d.arc("P", 1, 0.1, a, b, -sign * 45)
    d.arc("P", 1, 0.1, b, c, sign * 45)
    r = style(d, "rounded-45-90")
    assert not r["findings"]
    assert [arc["radius_mm"] for arc in r["arcs"]] == pytest.approx([1, 2])
    assert [arc["bend_sweep_deg"] for arc in r["arcs"]] == [45, 45]


def test_tied_axis_reflection_long_drift_and_graphics():
    d = board()
    for y in (3, 7):
        d.trace("G", 1, 0.1, [(5, y), (6, y + math.tan(math.pi / 8))])
    d.trace("G", 2, 0.1, [(6, 8 - math.tan(math.pi / 8)), (5, 8)])
    d.trace("N", 1, 0.1, [(2, 10), (12, 10.001)])
    d.doc.append(({"type": "ARC", "id": "symbol"}, {"layerId": 3}))
    result = style(d)
    assert result["coverage"]["excluded"] == 1
    assert len(result["findings"]) == 4
    for r in result["lines"][:3]:
        assert r["deviation_deg"] == pytest.approx(22.5)
        assert r["transverse_mm"] == pytest.approx(math.tan(math.pi / 8))
    assert result["lines"][3]["transverse_mm"] == pytest.approx(0.001)


def test_same_width_or_width_change_is_not_a_branch():
    d = board()
    d.trace("P", 1, 0.1, [(3, 6), (4, 6), (5, 6)])
    d.trace("P", 1, 0.2, [(5, 6), (6, 7)])
    d.trace("P", 2, 0.2, [(5, 6), (5, 7)])
    d.trace("N", 1, 0.2, [(5, 6), (6, 6)])
    d.trace("P", 1, 0.1, [(5, 8), (7, 8)])
    d.trace("P", 1, 0.1, [(6, 7.5), (6, 8.5)])
    result = style(d)
    assert result["coverage"]["branches"] == 1
    assert sorted(b["change_deg"] for b in result["bends"]) == pytest.approx([0, 45])
    assert not result["findings"]


def test_denser_arc_sampling_preserves_authored_geometry(monkeypatch):
    from coppertoys import copper

    d = board()
    d.trace("P", 1, 0.1, [(3, 7), (4, 7)])
    d.arc("P", 1, 0.1, (4, 7), (5, 8), -90)
    d.trace("P", 1, 0.1, [(5, 8), (5, 9)])
    expected = style(d, "rounded-45-90")

    def sample(_):
        return [
            (4 + math.sin(i * math.pi / 128), 8 - math.cos(i * math.pi / 128))
            for i in range(65)
        ]

    monkeypatch.setattr(copper, "route_points", sample)
    result = review_plan(d, checks=["routing"], routing_style="rounded-45-90")
    assert result["checks"]["routing"]["segments"] == 66
    assert result["checks"]["routing_style"] == expected


@pytest.mark.parametrize("angle", [0, 360, float("nan"), True])
def test_unusable_source_arcs_do_not_claim_measurement(angle):
    d = board()
    d.arc("P", 1, 0.1, (4, 7), (5, 8), 90)
    d.doc[-1][1]["angle"] = angle
    with pytest.raises(ValueError):
        style(d)


@pytest.mark.parametrize(
    "side,shape,angle,reach",
    [
        (1, "ELLIPSE", 0, 30),
        (2, "RECT", 0, 30),
        (1, "RECT", 90, 20),
        (2, "RECT", 45, 20 * math.sqrt(2)),
        (2, "POLYGON", 90, 25),
    ],
)
def test_exit_uses_the_actual_land_boundary(side, shape, angle, reach):
    from coppertoys.design import MIL, Design
    from test_converted import geometry_doc, land

    doc = geometry_doc()
    outline = {
        "padType": shape,
        "width": 60,
        "height": 60 if shape == "ELLIPSE" else 40,
    }
    if shape == "POLYGON":
        outline = {
            "padType": shape,
            "path": [80, -80, "L", 125, -80, 125, -110, 80, -120, 80, -80],
        }
    doc.append(
        (
            {"type": "PAD", "id": "pad"},
            dict(land(100, side, "N"), padAngle=angle, defaultPad=outline),
        )
    )
    d = Design({"p": doc})
    d.trace("N", side, 6 * MIL, [(100 * MIL, 100 * MIL), (250 * MIL, 100 * MIL)])
    (row,) = style(d)["exits"]
    assert row["xy"] == pytest.approx(((100 + reach) * MIL, 100 * MIL))
    assert row["layer"] == side and row["termination"] == "end"
    assert row["distance_mm"] == pytest.approx((150 - reach) * MIL)


def test_exits_on_one_line_stop_at_the_next_land_and_ignore_flank_contact():
    from coppertoys.design import MIL, Design
    from test_converted import geometry_doc, land

    doc = geometry_doc()
    for x in [100, 200, 300]:
        doc.append(({"type": "PAD", "id": str(x)}, land(x, 1, "N")))
    flank = dict(
        land(200, 1, "N"),
        centerY=-152,
        defaultPad={"padType": "RECT", "width": 100, "height": 100},
    )
    doc.append(({"type": "PAD", "id": "EP"}, flank))
    d = Design({"p": doc})
    ids = d.trace("N", 1, 6 * MIL, [(100 * MIL, 100 * MIL), (300 * MIL, 100 * MIL)])
    checks = review_plan(d, checks=["routing"], routing_style="default")["checks"]
    rows = sorted(checks["routing_style"]["exits"], key=lambda r: r["xy"])
    assert [r["xy"][0] / MIL for r in rows] == pytest.approx([130, 170, 230, 270])
    for r in rows:
        assert r["primitive_ids"] == ids and r["termination"] == "land"
        assert r["distance_mm"] == pytest.approx(40 * MIL)
    assert len(checks["pad_side_contacts"]["findings"]) == 1


@pytest.mark.parametrize("layer", [1, 15, 16, 2])
def test_through_pad_exit_and_via_contact_on_used_layers(layer):
    from coppertoys.copper import CopperBoard
    from coppertoys.design import MIL, Design
    from shapely import Point
    from test_converted import land
    from test_stackup import source

    doc = source()
    doc.append(({"type": "PAD", "id": "p"}, land(100, 12, "N", plated=True)))
    doc.append(
        (
            {"type": "VIA", "id": "v"},
            {
                "viaType": "NORMAL",
                "netName": "N",
                "centerX": 200,
                "centerY": -100,
                "viaDiameter": 26,
                "holeDiameter": 12,
                "unusedInnerLayers": [15],
                "ruleName": "",
            },
        )
    )
    d = Design({"pcb": doc})
    d.trace("N", layer, 6 * MIL, [(100 * MIL, 100 * MIL), (200 * MIL, 100 * MIL)])
    (row,) = style(d)["exits"]
    assert row["xy"] == pytest.approx((130 * MIL, 100 * MIL))
    assert row["termination"] == ("end" if layer == 15 else "via")
    if layer != 15:
        assert row["via"] == "v" and row["endpoint_in_drill"]
        assert row["distance_mm"] == pytest.approx(57 * MIL)
    b = CopperBoard.from_design(d, [])
    metal = [g for _, l, g, _, _ in b.conductors() if l == layer]

    def covered(x):
        return any(g.covers(Point(x * MIL, 100 * MIL)) for g in metal)

    assert not covered(100) and covered(122) and covered(190) and not covered(200)
    assert any(g.covers(Point(200 * MIL, 110 * MIL)) for g in metal) == (layer != 15)


def test_exposed_pad_with_via_in_pad_and_a_missing_center():
    from coppertoys.copper import CopperBoard
    from coppertoys.design import MIL, Design, records
    from shapely import Point
    from test_converted import geometry_doc, land

    doc = geometry_doc()
    pad = dict(
        land(100, 1, "N"), defaultPad={"padType": "RECT", "width": 120, "height": 120}
    )
    doc.append(({"type": "PAD", "id": "EP"}, pad))
    d = Design({"p": doc})
    at = (100 * MIL, 100 * MIL)
    d.via("N", *at, 0.6, 0.3)
    d.trace("N", 1, 0.15, [at, (200 * MIL, 100 * MIL)])
    (row,) = style(d)["exits"]
    assert row["xy"] == pytest.approx((160 * MIL, 100 * MIL))
    assert row["termination"] == "end"
    metal = [
        g for _, l, g, _, _ in CopperBoard.from_design(d, []).conductors() if l == 1
    ]
    assert not any(g.covers(Point(at)) for g in metal)
    assert any(g.covers(Point(at[0] + 0.2, at[1])) for g in metal)

    records(d.doc, "PAD")[0][1]["defaultPad"] = {
        "padType": "POLYGON",
        "path": [130, -80, "L", 160, -80, 160, -120, 130, -120, 130, -80],
    }
    report = review_plan(Design(d.docs), checks=["routing"], routing_style="default")
    assert report["status"] == "incomplete"
    assert not report["checks"]["routing_style"]["exits"]
    assert {r["reason"] for r in report["checks"]["pad_entries"]["unresolved"]} == {
        "center outside land"
    }


def test_step_scope_breaks_at_branches_and_width_changes():
    d = board()
    a, b, c, z = (4, 7), (5, 7), (5.2, 7.2), (7, 7.2)
    d.trace("P", 1, 0.2, [a, b, c, z])
    result = style(d)
    (step,) = result["steps"]
    assert step["advice"] == "retain_over_oblique_shortcut"
    alternative = [a, (4.2, 7.2), z]
    length = math.dist(a, b) + math.dist(b, c) + math.dist(c, z)
    assert math.dist(a, z) < length
    assert length == pytest.approx(
        math.dist(a, alternative[1]) + math.dist(alternative[1], z)
    )
    d.trace("P", 1, 0.2, [b, (5, 6)])
    assert not style(d)["steps"]
    d = board()
    d.trace("P", 1, 0.2, [a, b])
    d.trace("P", 1, 0.15, [b, c, z])
    assert not style(d)["steps"]


def test_legal_shortcut_can_lose_clearance_pair_length_and_reference():
    from coppertoys import geometry
    from coppertoys.copper import CopperBoard, Trace
    from shapely import LineString

    d = board()
    for net in ("P", "N"):
        d.doc.append(
            (
                {"type": "NET", "id": json.dumps(["NET", net])},
                {"differentialName": "pair"},
            )
        )
    path = [(4, 7), (5, 7), (5.3, 7.3), (6.3, 7.3), (6.6, 7), (8, 7)]
    d.trace("P", 1, 0.2, path)
    length = LineString(path).length
    d.trace("N", 1, 0.2, [(4, 8), (4 + length, 8)])
    d.trace("G", 1, 0.1, [(5.6, 6.5), (5.6, 7)])
    checks = review_plan(d, checks=["routing"], routing_style="default")["checks"]
    (step,) = checks["routing_style"]["steps"]
    assert step["advice"] == "compare_constraints"
    assert step["kind"] == "compound_jog"
    assert step["direct_transverse_mm"] == pytest.approx(0)
    assert checks["jogs"]["findings"][0]["primitive_ids"] == step["primitive_ids"]

    b = CopperBoard.from_design(d, [])
    original = [t for t in b.traces if t.net == "P"]
    (peer,) = [t for t in b.traces if t.net == "N"]
    (obstacle,) = [t for t in b.traces if t.net == "G"]
    direct = Trace("P", 1, 0.2, path[0], path[-1])
    assert math.dist(peer.a, peer.b) == pytest.approx(length)
    assert math.dist(direct.a, direct.b) < length
    assert geometry.envelope(original)[1].distance(geometry.stroke(obstacle)) > 0.1
    assert geometry.stroke(direct).intersects(geometry.stroke(obstacle))
    b.zones.append(("G", 2, LineString(path).buffer(0.15)))
    assert geometry.reference_coverage(b, original, "G")[1]["missing_length"] == 0
    assert geometry.reference_coverage(b, [direct], "G")[1]["missing_length"] > 1


def test_branch_behind_exit_does_not_hide_via():
    for pts in ([(1, 4), (9, 4)], [(9, 4), (1, 4)]):
        d = board()
        d.trace("P", 1, 0.1, pts)
        d.trace("P", 1, 0.1, [(1, 3), (1, 4), (1, 5)])
        d.via("P", 6, 4, 0.5, 0.25)
        exits = style(d)["exits"]
        right = next(e for e in exits if e["xy"][0] > 2)
        assert right["termination"] == "via"
        assert right["distance_mm"] == pytest.approx(6 - 0.25 - 2.2)
        d.trace("P", 1, 0.1, [(8, 3), (8, 4), (8, 5)])
        right = next(e for e in style(d)["exits"] if e["xy"][0] > 2)
        assert right["termination"] == "via"
        d.trace("P", 1, 0.1, [(5.75, 3), (5.75, 4), (5.75, 5)])
        right = next(e for e in style(d)["exits"] if e["xy"][0] > 2)
        assert right["termination"] == "ambiguous_anchor"
        d.trace("P", 1, 0.1, [(5, 3), (5, 4), (5, 5)])
        right = next(e for e in style(d)["exits"] if e["xy"][0] > 2)
        assert right["termination"] == "branch_or_loop"
        assert right["distance_mm"] == pytest.approx(5 - 2.2)


def test_step_beyond_next_pad_is_not_on_this_exit():
    d = board()
    d.place({"B": (4, 4, 0)}, movable={"B"})
    d.trace("P", 1, 0.2, ["A.1", (7, 4), (7.2, 4.2), (9, 4.2)])
    s = style(d)
    assert len(s["steps"]) == 1
    far = next(e for e in s["exits"] if e["xy"][0] > 4)
    assert far["step_indices"] == [0]
    first = next(e for e in s["exits"] if e["pad"] == "A.1")
    assert first["next_pad"] == "B.1"
    assert not first.get("step_indices")
    back = next(e for e in s["exits"] if e.get("next_pad") == "A.1")
    assert not back.get("step_indices")


def test_step_and_direct_route_use_the_same_grid():
    pts = [(3, 7), (4, 7), (4.1, 7.1), (5, 7.1), (5.0995, 7.0005), (8, 7.0005)]
    options = {"inputGridMm": 0.001}
    direct = board()
    direct.trace("P", 1, 0.2, [pts[0], pts[-1]])
    assert style(direct, options)["lines"][0]["grid_compatible"]
    actual = board()
    actual.trace("P", 1, 0.2, pts)
    result = style(actual, options)
    assert not result["unresolved"]
    assert result["steps"][0]["advice"] == "compare_constraints"
    square = board()
    square.trace("P", 1, 0.2, [(3, 7), (4, 7), (4, 7.2), (6, 7.2)])
    result = style(square, options)
    assert sum(f["kind"] == "sharp_turn" for f in result["findings"]) == 2
    assert result["steps"][0]["advice"] == "compare_constraints"
