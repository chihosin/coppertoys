"""Section measurements on a detached board in top-view millimetres."""

import json
from copy import deepcopy
from dataclasses import replace
from math import sqrt

import pytest
from coppertoys import planning
from coppertoys.design import MIL
from shapely import box
from test_design_planning import board
from test_layout_rules import BASE


def section(name="slot", **changes):
    return {
        "id": name,
        "layer": 1,
        "cut_mm": [(2, 3.7), (2, 5.3)],
        "kind": "ordinary",
        "nets": ["P", "N"],
        **changes,
    }


def measure(d, *sections, **kwargs):
    return planning.measure_channels(d, sections=sections, rules=BASE, **kwargs)


def test_disjoint_openings_are_never_added_even_for_omitted_parts():
    d = board()
    before = deepcopy(d.docs)
    result = measure(d, section(), section("back", layer=2))
    top, back = result["evaluated"]
    assert result["status"] == "failed" and result["failed"] == [top]
    assert result["evidence"] == "plan" and result["unit"] == "mm"
    assert top["required_mm"] == BASE.signal_channel_mm(2)
    assert top["minimum_mm"] == pytest.approx((4 * 2 + 6 * 3) * MIL)
    assert top["largest_mm"] == pytest.approx(0.6)
    assert top["margin_mm"] == pytest.approx(-0.2636)
    assert [i["width_mm"] for i in top["intervals"]] == pytest.approx([0.1, 0.6, 0.1])
    assert top["limits"] == ["A.1", "C.1"]
    assert top["points"] == [(2, 4.2), (2, 4.8)]
    assert top["source"] == "LayoutRules"
    assert back["status"] == "measured" and back["largest_mm"] == pytest.approx(1.6)
    assert d.docs == before
    json.dumps(result, allow_nan=False)


def test_cutouts_setback_and_nested_obstacles_keep_endpoint_identities():
    d = board()
    d.doc.append(
        (
            {"type": "POLY", "id": "slot"},
            {"layerId": 11, "path": ["R", 6 / MIL, -5 / MIL, 2 / MIL, 1 / MIL, 0, 0]},
        )
    )
    uid = d.prohibit(1, box(6, 1, 8, 3).exterior.coords, ["TRACK"])
    d.prohibit(1, box(6, 1.5, 8, 2).exterior.coords, ["COPPER"])
    d.prohibit(1, box(6, 3, 8, 12).exterior.coords, ["VIA", "COMPONENT"])
    report = measure(
        d,
        section(cut_mm=[(7, -1), (7, 13)]),
        reserved={1: box(6, 7, 8, 10)},
        edge_mm=0.2,
    )
    (row,) = report["evaluated"]
    assert [i["width_mm"] for i in row["intervals"]] == pytest.approx(
        [0.8, 1.8, 0.8, 1.8]
    )
    assert row["intervals"][1]["limits"] == [uid, "edge"]
    assert row["intervals"][2]["limits"] == ["edge", "reserved:1"]
    assert row["intervals"][-1]["points"] == [(7, 10), (7, 11.8)]
    assert report["edge_mm"] == 0.2


def test_rotation_and_single_point_tangency_split_a_cut():
    d = board()
    d.place({"A": (2, 4, 45)}, movable={"A"}, local=True)
    d.prohibit(1, [(6, 3), (7, 4), (6, 5)], ["TRACK"])
    by_name = {
        r["section"]: r
        for r in measure(
            d,
            section("pad", cut_mm=[(2, 3), (2, 4)]),
            section("point", cut_mm=[(7, 3), (7, 5)]),
        )["evaluated"]
    }
    assert by_name["pad"]["largest_mm"] == pytest.approx(1 - 0.2 * sqrt(2))
    assert [i["width_mm"] for i in by_name["point"]["intervals"]] == pytest.approx(
        [1, 1]
    )


def test_pair_uses_ordered_outer_clearances_and_measures_at_tolerance():
    pair = section(
        kind="pair",
        widths_mm=[0.17, 0.21],
        gap_mm=0.12,
        outer_mm=[0.10, 0.2],
        source="connector drawing B",
    )
    report = measure(
        board(),
        *[
            dict(pair, id=str(i), cut_mm=[(6, 1), (6, 1.8 - delta)])
            for i, delta in enumerate((0, 5e-10, 2e-9))
        ],
    )
    ordered = sorted(report["evaluated"], key=lambda row: row["section"])
    assert [r["status"] for r in ordered] == [
        "measured",
        "measured",
        "failed",
    ]
    row = ordered[0]
    assert row["required_mm"] == pytest.approx(0.8)
    assert row["source"] == pair["source"] and row["outer_mm"] == pair["outer_mm"]
    assert row["nets"] == ["P", "N"]
    assert len(report["failed"]) == 1


def test_rule_boundaries_do_not_fall_back_to_a_default_or_choose_a_winner():
    regions = [
        {
            "id": "left",
            "layer": 1,
            "area": box(3, 1, 8, 9),
            "rules": replace(BASE, track_mil=10),
        },
        {"id": "right", "layer": 1, "area": box(6, 1, 11, 9), "rules": BASE},
    ]
    report = measure(
        board(),
        section("crossing", cut_mm=[(2, 2), (4, 2)]),
        section("ambiguous", cut_mm=[(7, 2), (7, 6)]),
        section("local", cut_mm=[(4, 2), (4, 6)]),
        regions=regions,
    )
    assert report["status"] == "incomplete"
    assert {r["section"] for r in report["unresolved"]} == {"crossing", "ambiguous"}
    for row in report["unresolved"]:
        assert row["margin_mm"] is None and row["intervals"] and row["reason"]
    local = next(r for r in report["evaluated"] if r["section"] == "local")
    assert local["regions"] == ["left"]
    assert local["required_mm"] == pytest.approx(38 * MIL)


def test_unknown_demands_and_preferred_shortfall_are_distinct():
    d = board()
    report = measure(
        d,
        section("preferred", cut_mm=[(6, 2), (6, 2.7)]),
        section("pair", kind="pair"),
        section("missing", nets=[]),
        section("unsupported", kind="power"),
    )
    assert len(report["unresolved"]) == 3 and not report["failed"]
    (row,) = report["advisory"]
    assert row["margin_mm"] < 0 and row["minimum_mm"] < row["largest_mm"]
    assert all(r["required_mm"] is None for r in report["unresolved"])
    (blocked,) = measure(d, section(), reserved={1: box(1, 2, 3, 6)})["failed"]
    assert blocked["largest_mm"] == 0 and not blocked["intervals"]
    assert "reserved:1" in blocked["limits"]


@pytest.mark.parametrize(
    "changes",
    [
        {"layer": 18},
        {"nets": ["P", "P"]},
        {"cut_mm": [(2, 1), (2, 1)]},
        {"cut_mm": [(2, 1), (2, 2), (3, 3)]},
        {"cut_mm": [(2, 1), (2, float("nan"))]},
        {
            "kind": "pair",
            "widths_mm": [0.1, -1],
            "gap_mm": 0.2,
            "outer_mm": [0.1, 0.1],
            "source": "x",
        },
    ],
)
def test_malformed_requests_rejected(changes):
    with pytest.raises(ValueError):
        measure(board(), section(**changes))


def test_scoped_saved_overrides_do_not_inherit_uniform_margins():
    d = board()
    for scope in (["NET", "P"], ["NET_TO_NET", "N", "P"]):
        d.doc.append(
            (
                {"type": "RULE_SELECTOR", "id": json.dumps(["RULE_SELECTOR", scope])},
                {"ruleKeyValue": {"TRACK": "local"}},
            )
        )
    report = measure(d, section("affected"), section("other", nets=["G"]))
    (row,) = report["unresolved"]
    assert row["section"] == "affected" and len(row["selectors"]) == 2
    assert row["margin_mm"] is None and row["largest_mm"] == pytest.approx(0.6)
    assert report["evaluated"][1]["status"] == "measured"


def test_selected_geometry_is_bound_and_reproducible():
    d = board()
    args = {"reserved": {1: box(1, 3.8, 3, 4.2)}}
    result = measure(d, section(), **args)
    assert result == measure(d, section(), **args)
    assert result["settings_sha256"] != measure(d, section())["settings_sha256"]
    d.place({"A": (3, 4, 0)}, movable={"A"}, local=True)
    assert (
        result["candidate_sha256"] != measure(d, section(), **args)["candidate_sha256"]
    )
    with pytest.raises(ValueError):
        measure(d, section(), section())
    with pytest.raises(ValueError):
        measure(d, section(), reserved={8: box(1, 2, 3, 4)})


@pytest.fixture
def example():
    import runpy
    from pathlib import Path

    return runpy.run_path(
        str(Path(__file__).parents[1] / "examples" / "placement_channels.py")
    )


def test_pair_space_competes_with_insertion_clearance_without_a_winner(example):
    candidates, result = example["compare"]()
    assert result["frontier"] == ["south", "north"]
    assert result["dominated_by"]["rotated"] == ["south"]
    assert result["excluded"]["no height"]["missing"] == ["unknown fixture height"]
    assert candidates["no height"]["access"] is None
    assert candidates["south"]["metrics"] == pytest.approx(
        {"data": 1.32, "control": 3.5682, "plug": 1.2}
    )
    assert candidates["north"]["metrics"] == pytest.approx(
        {"data": 2.02, "control": 3.5682, "plug": 0.5}
    )
    assert all(row["parts"]["J1"] == (4, 1, 0) for row in candidates.values())
    assert (candidates, result) == example["compare"]()


def test_shared_and_missing_demands_are_ineligible(example):
    pair, ordinary = example["SECTIONS"]
    options = {"one": {"pose": (4, 4, 0)}}
    for sections, reason in [
        ([pair], "incomplete demand set"),
        (
            [pair, dict(ordinary, cut_mm=list(reversed(pair["cut_mm"])))],
            "shared opening needs a joint allocation",
        ),
    ]:
        rows, result = example["compare"](options, sections)
        assert not result["frontier"]
        assert rows["one"]["missing"] == [reason]
        assert not rows["one"]["failed"]


def test_access_requires_the_fitted_inventory_and_enclosure(example):
    options = {
        "missing": {"pose": (4, 4, 0), "enclosure": None},
        "population": {"pose": (4, 4, 0), "fitted": ["J1"]},
        "blocked": {"pose": (4, 3, 0)},
    }
    rows, result = example["compare"](options)
    assert result["frontier"] == []
    assert rows["missing"]["missing"] == ["unconfirmed enclosure"]
    assert rows["population"]["missing"] == ["incomplete population"]
    assert "power" in rows["blocked"]["failed"] and "plug" in rows["blocked"]["failed"]
    for name in ("missing", "population"):
        assert not rows[name]["failed"] and rows[name]["access"] is None
        assert "plug" not in rows[name]["metrics"]


def test_unrouted_comparison_preserves_the_placement_review_id(example, tmp_path):
    from coppertoys import profiles
    from test_pcb_planning import _blank

    path = _blank(tmp_path / "fixture")
    plan = profiles.plan_pcb(path)
    profiles.plan_pcb(
        path, destination=tmp_path / "Orbit.design", approved=plan["review_id"]
    )

    def facts():
        rows, _ = example["compare"]()
        return {
            "target": plan["target"],
            "outlineMm": [[0, 0], [10, 0], [10, 10], [0, 10]],
            "parts": {
                ref: [*pose, "top"] for ref, pose in rows["south"]["parts"].items()
            },
            "adjustableMm": {"R1": 0.1},
        }

    before = profiles.review_placement(path, facts())
    after = profiles.review_placement(path, facts())
    assert before == after and after["status"] == "pending" and after["review_id"]
    assert after["adjustableMm"] == {"R1": 0.1} and after["fixedRefs"] == ["J1"]


def test_coincident_reservation_and_pad_limit_both_directions():
    cut = [(2, 3), (2, 4.6)]
    result = measure(
        board(),
        section("down", cut_mm=cut),
        section("up", cut_mm=cut[::-1]),
        reserved={1: box(1, 3.8, 3, 4.2)},
    )
    for row in result["evaluated"]:
        assert {"A.1", "reserved:1"} <= set(row["limits"])
        assert row["largest_mm"] == pytest.approx(0.8)


@pytest.mark.parametrize("field", ["copperValue", "innerPlaneValue"])
def test_additional_spacing_assignments_cannot_hide_behind_default_track(field):
    d = board()
    scope = ["NET", "P"]
    d.doc.append(
        (
            {"type": "RULE_SELECTOR", "id": json.dumps(["RULE_SELECTOR", scope])},
            {"ruleKeyValue": {"TRACK": "default"}, field: {"SAFE": "tighter"}},
        )
    )
    result = measure(d, section(cut_mm=[(7, 1), (7, 2)]))
    assert result["status"] == "incomplete"
    (row,) = result["unresolved"]
    assert row["selectors"] == [scope] and row["margin_mm"] is None


def test_off_board_placements_cannot_dominate_real_options(example):
    rows, result = example["compare"](
        {
            "outside": {"pose": (30, 4, 0)},
            "straddling": {"pose": (9.55, 4, 0)},
            "south": {"pose": (4, 4.4, 0)},
        }
    )
    assert result["frontier"] == ["south"]
    for name in ("outside", "straddling"):
        assert "board edge" in rows[name]["failed"]


def test_insertion_checks_the_swept_area_in_both_axes(example):
    rows, result = example["compare"](
        {
            "clear": {"pose": (1, 1, 0)},
            "too close": {"pose": (1.3, 1, 0)},
            "inside": {"pose": (5, 1, 0)},
        }
    )
    assert result["frontier"] == ["clear"]
    assert rows["clear"]["metrics"]["plug"] == pytest.approx(0.4)
    assert rows["too close"]["metrics"]["plug"] == pytest.approx(0.1)
    assert rows["inside"]["metrics"]["plug"] == 0
    for name in ("inside", "too close"):
        assert "plug" in rows[name]["failed"]


def test_native_stack_order_binds_mirrored_footprint_keepout_to_candidate():
    from coppertoys.design import Design, native_loop

    d = board(back=True)
    kinds = {
        1: "TOP",
        15: "SIGNAL",
        16: "SIGNAL",
        17: "SIGNAL",
        18: "SIGNAL",
        2: "BOTTOM",
    }
    for layer, kind in kinds.items():
        d.doc.append(
            (
                {"type": "LAYER", "id": json.dumps(["LAYER", layer])},
                {"layerType": kind, "use": True},
            )
        )
    d.docs["f"].append(
        (
            {"type": "REGION", "id": "slot"},
            {
                "layerId": 15,
                "regionType": "PROHIBIT",
                "prohibitType": ["TRACK"],
                "path": native_loop(box(-0.5, -0.5, 0.5, 0.5).exterior.coords),
            },
        )
    )

    def inspect(order):
        layers = []
        for index, layer in enumerate(order):
            if index:
                layers.append(
                    {
                        "layerId": 360 + index,
                        "layerType": "SUBSTRATE",
                        "zIndex": 2 * index - 1,
                        "thickness": 10,
                    }
                )
            layers.append(
                {
                    "layerId": layer,
                    "layerType": kinds[layer],
                    "zIndex": 2 * index,
                    "thickness": 1,
                }
            )
        candidate = Design(d.docs, stackup={"unit": "mil", "layers": layers})
        return measure(candidate, section(layer=18, cut_mm=[(10.17, 3), (10.17, 5)]))

    first = inspect([1, 15, 16, 17, 18, 2])
    second = inspect([1, 15, 16, 18, 17, 2])
    assert first["evaluated"][0]["largest_mm"] == pytest.approx(0.5)
    assert second["evaluated"][0]["largest_mm"] == pytest.approx(2)
    assert first["candidate_sha256"] != second["candidate_sha256"]


def test_same_section_id_cannot_hide_substituted_net(example):
    pair, control = example["SECTIONS"]
    rows, result = example["compare"](
        {"south": {"pose": (4, 4.4, 0)}}, [pair, dict(control, nets=["P"])]
    )
    assert not result["frontier"]
    assert rows["south"]["missing"] == ["incomplete demand set"]


def test_keepout_touch_survives_native_unit_rounding_and_still_distinguishes_clearance():
    d = board()
    uid = d.prohibit(1, box(7, 3, 8, 5).exterior.coords, ["TRACK"])
    rows = {
        row["section"]: row
        for row in measure(
            d,
            *[
                section(name, cut_mm=[(x, 3.1), (x, 4.9)])
                for name, x in [("edge", 7), ("near", 7 - 0.5e-9), ("clear", 7 - 2e-9)]
            ],
        )["evaluated"]
    }
    for name in ("edge", "near"):
        assert rows[name]["status"] == "failed"
        assert rows[name]["blockers"] == [uid] and rows[name]["largest_mm"] == 0
    assert rows["clear"]["status"] == "measured"
    assert rows["clear"]["largest_mm"] == pytest.approx(1.8)
