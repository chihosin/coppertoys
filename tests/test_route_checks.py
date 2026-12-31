from copy import deepcopy

import pytest
from coppertoys import EasyEDADesign, EasyEDAError, Project
from coppertoys.dangling import scan_dangling
from coppertoys.route_checks import compare_saved_routes, verify_route
from test_pcb import board, row


def line(net, start, end, layer=1):
    return {
        "Net": net,
        "StartX": start,
        "EndX": end,
        "StartY": 0,
        "EndY": 0,
        "Layer": layer,
        "LineWidth": 10,
        "PrimitiveLock": net == "KEEP",
        "PrimitiveId": f"{net}-{start}",
    }


def boards():
    before = {
        "pads": [
            {"PrimitiveId": n, "Net": "SIG", "Layer": 1, "X": x, "Y": 0}
            for n, x in [("a", 0), ("b", 10)]
        ],
        "components": [],
        "lines": [line("KEEP", 20, 30)],
        "vias": [
            {
                "Net": "KEEP",
                "X": 30,
                "Y": 0,
                "Diameter": 32,
                "HoleDiameter": 16,
                "ViaType": 0,
                "PrimitiveLock": True,
            }
        ],
        "stackup": {
            "layers": [
                {"kind": "copper", "layerId": 1},
                {"kind": "copper", "layerId": 2},
            ]
        },
        "outline": [
            {"Layer": 11, "path": [-50, -50, "L", -50, 50, 60, 50, 60, -50, -50, -50]}
        ],
        "rules": {"fixture": True},
        "unsupported": {},
        "ratlines": [{"net": "SIG", "startId": "a", "endId": "b"}],
        "drc": {
            "state": "failed",
            "totalCount": 1,
            "failedItems": 0,
            "violations": [{"rule": "airwire"}],
            "groups": [
                {"name": g}
                for g in (
                    "Connection Error",
                    "Clearance Error",
                    "Netlist Error",
                    "Physical Error",
                )
            ],
        },
    }
    after = deepcopy(before)
    after["lines"].extend([line("SIG", 0, 4), line("SIG", 4, 10)])
    after["ratlines"] = []
    after["drc"].update(state="passed", totalCount=0, violations=[])
    return before, after


def test_reopened_route_with_connected_editable_copper():
    before, after = boards()
    proof = verify_route(before, after, "SIG")
    assert proof["pads"] == ["a", "b"] and len(proof["added_lines"]) == 2


@pytest.mark.parametrize(
    "damage",
    [
        "gap",
        "missing_lock",
        "stacked_via",
        "partial_drc",
        "lost_group",
        "altered_rules",
        "collapsed_outline",
    ],
)
def test_zero_ratlines_cannot_mask_damage(damage):
    before, after = boards()
    if damage == "gap":
        after["lines"][-1]["StartX"] = 5
    elif damage == "missing_lock":
        after["lines"][0]["PrimitiveLock"] = False
    elif damage == "stacked_via":
        after["vias"].append({**after["vias"][0], "Diameter": 24, "HoleDiameter": 12})
    elif damage == "partial_drc":
        after["drc"]["failedItems"] = 1
    elif damage == "lost_group":
        after["drc"]["groups"].pop()
    elif damage == "collapsed_outline":
        before["outline"] = after["outline"] = [
            {"Layer": 11, "path": [0, 0, "L", 50, 50, 0, 0]}
        ]
    else:
        after["rules"] = {}
    with pytest.raises(EasyEDAError):
        verify_route(before, after, "SIG")


def test_dangling_tee_ignores_a_duplicate_and_wrong_net_or_layer():
    _, board = boards()
    leg = {
        **line("SIG", 4, 4),
        "EndY": 25,
        "PrimitiveId": "leg",
    }
    board["lines"] = [
        line("SIG", 0, 10),
        leg,
        {**leg, "StartY": 25, "EndY": 0, "PrimitiveId": "leg-copy"},
        {**line("OTHER", 4, 12), "StartY": 25, "EndY": 25},
        {**line("SIG", 4, 12, 2), "StartY": 25, "EndY": 25},
    ]
    for pad in board["pads"]:
        pad.update(Pad=["ELLIPSE", 4, 4], Rotation=0)
    result = scan_dangling(board)
    assert result["status"] == "complete" and result["checked_lines"] == 5
    assert [i for i in result["issues"] if i["net"] == "SIG" and i["layer"] == 1] == [
        {
            "primitive_id": "leg",
            "net": "SIG",
            "layer": 1,
            "length_mm": 0.635,
            "open_ends_mil": [[4, 25]],
            "locked": False,
        }
    ]


def test_track_end_contacts_pad_barrel_via_and_filled_copper_but_not_pour_cutout():
    _, board = boards()
    board["lines"] = [
        line("SIG", 20, 45, 2),
        {**line("SIG", 60, 100), "StartY": 30, "EndY": 30},
        {**line("SIG", 60, 100, 2), "StartY": 30, "EndY": 30},
    ]
    board["pads"] = [
        {
            "PrimitiveId": "th",
            "Net": "SIG",
            "Layer": 12,
            "X": 15,
            "Y": 0,
            "Pad": ["RECT", 4, 14, 0],
            "Rotation": 90,
            "Metallization": True,
            "Hole": ["ROUND", 2],
        },
        {
            "PrimitiveId": "land",
            "Net": "SIG",
            "Layer": 12,
            "X": 60,
            "Y": 30,
            "Pad": ["OVAL", 8, 8],
            "Rotation": 0,
            "Metallization": True,
            "Hole": ["ROUND", 2],
        },
    ]
    board["vias"] = [
        {
            "PrimitiveId": "via",
            "Net": "SIG",
            "ViaType": 0,
            "X": 45,
            "Y": 0,
            "Diameter": 14,
        }
    ]
    outer = [9, 1, "L", 12, 1, 12, 5, 9, 5, 9, 1]
    cutout = [9.3, 2.3, "L", 9.3, 3.7, 10.7, 3.7, 10.7, 2.3, 9.3, 2.3]
    board["pours"] = [
        {"PrimitiveId": "top", "Layer": 1, "Net": "SIG"},
        {"PrimitiveId": "bottom", "Layer": 2, "Net": "SIG"},
    ]
    board["poured"] = [
        {
            "PourPrimitiveId": name,
            "Layer": layer,
            "fills": [
                {"fill": True, "width": 0, "path": paths},
            ],
        }
        for name, layer, paths in [("top", 1, [outer]), ("bottom", 2, [outer, cutout])]
    ]
    result = scan_dangling(board)
    assert result["status"] == "complete"
    assert [(i["layer"], i["open_ends_mil"]) for i in result["issues"]] == [
        (2, [[100, 30]])
    ]
    board["poured"].pop()
    result = scan_dangling(board)
    assert result["status"] == "partial" and result["checked_lines"] == 1
    assert result["uncertain_groups"] == [
        {"layer": 2, "net": "SIG", "primitive_ids": ["bottom"]}
    ]


def test_partial_reverse_copy_has_one_native_open_end():
    _, board = boards()
    for pad, x in zip(board["pads"], [0, 200], strict=True):
        pad.update(X=x, Pad=["ELLIPSE", 10, 10], Rotation=0)
    trunk = line("SIG", 0, 200)
    leg = dict(line("SIG", 100, 100), EndY=100, PrimitiveId="full")
    copy = dict(leg, StartY=100, EndY=50, LineWidth=8, PrimitiveId="partial")
    for tracks in [[trunk, leg], [copy, leg, trunk], [trunk, leg, copy]]:
        board["lines"] = tracks
        result = scan_dangling(board)
        assert result["status"] == "complete"
        assert result["checked_lines"] == len(tracks)
        assert [issue["open_ends_mil"] for issue in result["issues"]] == [[[100, 100]]]


@pytest.mark.parametrize("split", [True, False])
@pytest.mark.parametrize("end", [0, 50])
def test_scanner_matches_tip_on_two_layer_tee_and_flags_unsupported_stack(split, end):
    _, board = boards()
    for x, target in zip((0, 200), board["pads"], strict=True):
        target.update(X=x, Pad=["ELLIPSE", 8, 8], Rotation=0)
    trunk = (
        [line("SIG", 0, 100), line("SIG", 100, 200)] if split else [line("SIG", 0, 200)]
    )
    leg = dict(line("SIG", 100, 100), EndY=-100, PrimitiveId="leg")
    copy = dict(leg, StartY=-100, EndY=-end, LineWidth=6, PrimitiveId="rev")
    for extras in ([], [copy], [dict(copy, Layer=2)]):
        board["lines"] = trunk + [leg, *extras]
        before = deepcopy(board)
        r = scan_dangling(board)
        assert r["status"] == "complete"
        assert [x["open_ends_mil"] for x in r["issues"] if x["layer"] == 1] == [
            [[100, -100]]
        ]
        assert board == before
    board["stackup"]["layers"] = [
        {"kind": "copper", "layerId": k} for k in (1, 15, 16, 2)
    ]
    result = scan_dangling(board)
    assert result["status"] == "partial"
    assert result["unsupported"]["copper_layers"] == [1, 15, 16, 2]


def segment(start=0, end=100, **overrides):
    return {
        "netName": "D+",
        "layerId": 1,
        "width": 10,
        "startX": start,
        "endX": end,
        "startY": 0,
        "endY": 0,
        **overrides,
    }


def trace_preview(project):
    with EasyEDADesign.from_file(project.manifest) as design:
        design.pcb.authorize(nets=["D+"])
        design.pcb.trace("D+", "F.Cu", 0.254, [(0, 0), (2.54, 0)])
        return design.preview()


def test_compare_partial_edit_carries_existing_routes_and_duplicates(tmp_path):
    keep = row("LINE", "stay", **segment(netName="D-"))
    before = board(tmp_path / "before", keep, row("LINE", "old", **segment()))
    preview = trace_preview(before)
    reverse = row("LINE", "other", **segment(100, 0))
    saved = board(tmp_path / "saved", keep, reverse)
    result = compare_saved_routes(before, saved, preview=preview)
    assert result["status"] == "failed"
    assert result["lines"] == {"expected": 3, "saved": 2, "missing": 1, "extra": 0}
    assert result["nets"] == ["D+"]
    assert result["disconnected_nets"] is result["reopen"] is None
    assert result["examples"][0]["ends"] == [[0, 0], [100, 0]]
    saved = board(tmp_path / "both", keep, reverse, row("LINE", "third", **segment()))
    assert compare_saved_routes(before, saved, preview=preview)["status"] == "passed"
    saved = board(tmp_path / "without_keep", reverse, row("LINE", "third", **segment()))
    result = compare_saved_routes(before, saved, preview=preview, examples=0)
    assert result["nets"] == ["D-"] and result["examples"] == []


@pytest.mark.parametrize(
    "change",
    [
        {"endY": 1},
        {"startX": -1},
        {"layerId": 2},
        {"width": 12},
        {"netName": "D-"},
    ],
)
def test_compare_equal_counts_require_equal_geometry(tmp_path, change):
    before = board(tmp_path / "before")
    saved = board(tmp_path / "saved", row("LINE", "em1", **segment(**change)))
    result = compare_saved_routes(before, saved, preview=trace_preview(before))
    assert result["lines"] == {"expected": 1, "saved": 1, "missing": 1, "extra": 1}
    assert result["status"] == "failed"
    assert [x["difference"] for x in result["examples"]] == ["missing", "extra"]
    assert result["changed_nets"] == (2 if "netName" in change else 1)


@pytest.mark.parametrize(
    "change",
    [
        {"holeDiameter": 8},
        {"viaDiameter": 21},
        {"centerX": 8},
        {"netName": "D-"},
        {"endLayerId": 15},
        {"viaType": "BLIND"},
        {"unusedInnerLayers": [15]},
        {"unusedInnerLayers": False},
    ],
)
def test_compare_via_dimensions_and_span(tmp_path, change):
    via = {
        "netName": "D+",
        "viaDiameter": 20,
        "holeDiameter": 10,
        "centerX": 0,
        "centerY": 2,
        "viaType": "NORMAL",
    }
    before = board(tmp_path / "before", row("VIA", "v", **via))
    saved = board(tmp_path / "saved", row("VIA", "copy", **(via | change)))
    preview = EasyEDADesign.from_file(before.manifest).preview()
    result = compare_saved_routes(before, saved, preview=preview)
    if "endLayerId" in change or "viaType" in change or "unusedInnerLayers" in change:
        assert result["status"] == "unsupported" and result["reason"]
    else:
        assert result["status"] == "failed"
        assert result["vias"] == {"expected": 1, "saved": 1, "missing": 1, "extra": 1}
        assert result["examples"][0]["Layers"] == [1, 2]


@pytest.mark.parametrize(
    "end,status",
    [(100.000049999, "passed"), (100.00005, "unsupported"), (100.000050001, "failed")],
)
def test_explicit_input_grid_preserves_raw_discrepancy(tmp_path, end, status):
    before = board(tmp_path / "before")
    saved = board(tmp_path / "saved", row("LINE", "new", **segment()))
    preview = trace_preview(before)
    preview["actions"][0]["value"]["endX"] = end
    strict = compare_saved_routes(before, saved, preview=preview)
    assert strict["status"] == "failed"
    adapted = compare_saved_routes(
        before, saved, preview=preview, input_grid_mil=0.0001
    )
    assert adapted["status"] == status
    assert adapted["raw"]["lines"] == strict["lines"]
    assert preview["actions"][0]["value"]["endX"] == end


def test_grid_cannot_round_unchanged_or_saved_rows_or_hide_collisions(tmp_path):
    before = board(tmp_path / "before", row("LINE", "old", **segment(end=100.00001)))
    saved = board(tmp_path / "saved", row("LINE", "new", **segment()))
    unchanged = EasyEDADesign.from_file(before.manifest).preview()
    for a, b in [(before, saved), (saved, before)]:
        result = compare_saved_routes(
            a, b, preview=dict(unchanged, baseline=a.digest), input_grid_mil=0.0001
        )
        assert result["status"] == "failed"
    preview = trace_preview(saved)
    preview["actions"][0]["value"]["endX"] = 100.00002
    result = compare_saved_routes(saved, saved, preview=preview, input_grid_mil=0.0001)
    assert result["status"] == "unsupported" and "collision" in result["reason"]


def test_compare_replacements_removals_and_stale_expected_values(tmp_path):
    from coppertoys.eprj3 import compact

    before = board(
        tmp_path / "before",
        row("LINE", "old", **segment()),
        row("LINE", "remove", **segment(100, 200)),
    )
    saved = board(tmp_path / "saved", row("LINE", "new", **segment(0, 200)))
    old, removed = before.board().pcb.of("LINE")
    preview = {
        "baseline": before.digest,
        "status": "planned",
        "actions": [
            dict(old.location(), expected=deepcopy(old.body), value=segment(0, 200)),
            dict(removed.location(), expected=removed.body, value=None),
        ],
    }

    def serialized():
        return compact(
            [
                preview,
                before.streams["b.epcb2"].documents(),
                saved.streams["b.epcb2"].documents(),
            ]
        )

    original = serialized()
    assert compare_saved_routes(before, saved, preview=preview)["status"] == "passed"
    assert serialized() == original
    no_edit = EasyEDADesign.from_file(before.manifest).preview()
    merged = compare_saved_routes(before, saved, preview=no_edit)
    assert merged["lines"] == {"expected": 2, "saved": 1, "missing": 2, "extra": 1}
    preview["actions"][0]["expected"]["width"] = 11
    with pytest.raises(ValueError):
        compare_saved_routes(before, saved, preview=preview)


def test_compare_limits_scope_and_checks_source_addresses(tmp_path):
    before = board(tmp_path / "before")
    preview = trace_preview(before)
    (action,) = preview["actions"]
    for target in ["path", "document", "expected"]:
        with pytest.raises(ValueError):
            compare_saved_routes(
                before,
                before,
                preview=dict(preview, actions=[dict(action, **{target: "stale"})]),
            )
    with pytest.raises(ValueError):
        compare_saved_routes(
            before, before, preview=dict(preview, actions=[action, action])
        )
    for options in [
        {"actions": [dict(action, type="ARC")]},
        {"project_actions": [{}]},
        {"schematic_actions": [{}]},
        {"actions": [dict(action, value=segment(layerId=3))]},
    ]:
        result = compare_saved_routes(before, before, preview=preview | options)
        assert result["status"] == "unsupported"
    with pytest.raises(ValueError):
        compare_saved_routes(before, before, preview=preview, input_grid_mil=0)
    with pytest.raises(ValueError):
        compare_saved_routes(before, before, preview=preview, examples=-1)


def test_input_grid_uses_the_generator_step_and_binds_the_whole_preview(tmp_path):
    import hashlib
    import json

    before = board(tmp_path / "before")
    saved = board(tmp_path / "saved", row("LINE", "new", **segment()))
    preview = trace_preview(before)
    preview["actions"][0]["value"]["endX"] = 99.91
    encoded = json.dumps(preview, sort_keys=True, separators=(",", ":")).encode()
    delta = compare_saved_routes(before, saved, preview=preview, input_grid_mil=0.25)
    assert delta["status"] == "passed"
    assert delta["preview_sha256"] == hashlib.sha256(encoded).hexdigest()
    assert delta["raw"]["lines"]["missing"] == 1
    assert json.loads(encoded) == preview
    preview["actions"][0]["value"]["endX"] = 0.01
    delta = compare_saved_routes(before, saved, preview=preview, input_grid_mil=0.25)
    assert delta["status"] == "unsupported" and "collapses" in delta["reason"]


def test_route_comparison_rejects_real_non_route_previews(tmp_path):
    before = board(tmp_path / "before")
    with EasyEDADesign.from_file(before.manifest) as design:
        design.project.set_text_variable("Title", "Trial")
        delta = compare_saved_routes(before, before, preview=design.preview())
        assert delta["status"] == "unsupported" and "project_actions" in delta["reason"]
    with EasyEDADesign.from_file(before.manifest) as design:
        design.pcb.footprints[0].upsert_property("Note", "new")
        delta = compare_saved_routes(before, before, preview=design.preview())
        assert delta["status"] == "unsupported" and "ATTR" in delta["reason"]


@pytest.mark.parametrize(
    ("start", "end", "angle", "status"),
    [
        (0, 100, 90, "passed"),
        (100, 0, -90, "passed"),
        (0, 100, -90, "failed"),
        (0, 100, -270, "failed"),
        (0, 100, 89.9999, "failed"),
        (0, 100, 360, "unsupported"),
    ],
)
def test_saved_arc_orientation_and_precision(tmp_path, start, end, angle, status):
    def arc(a, b, sweep):
        return row("ARC", "curve", **segment(a, b, angle=sweep, arcType="DOT"))

    before = board(tmp_path / "before", arc(0, 100, 90))
    saved = board(tmp_path / "saved", arc(start, end, angle))
    preview = {"baseline": before.digest, "status": "no_changes", "actions": []}
    assert "arcs" not in compare_saved_routes(before, saved, preview=preview)
    result = compare_saved_routes(
        before, saved, preview=preview, include_arcs=True, input_grid_mil=1
    )
    assert result["status"] == status
    if status == "failed":
        assert result["arcs"]["missing"] == result["arcs"]["extra"] == 1


def test_added_arc_grid_multiplicity_and_unsupported_encoding(tmp_path):
    before = board(tmp_path / "base")
    preview = trace_preview(before)
    (a,) = preview["actions"]
    a.update(type="ARC", value=segment(0, 100.001, angle=90.001, arcType="DOT"))

    def compare(folder, **body):
        saved = board(tmp_path / folder, row("ARC", "c", **body))
        return compare_saved_routes(
            before, saved, preview=preview, include_arcs=True, input_grid_mil=0.1
        )

    assert (
        compare("a", **segment(100, 0, angle=-90.001, arcType="DOT"))["status"]
        == "passed"
    )
    assert compare("b", **segment(angle=90, arcType="DOT"))["status"] == "failed"
    assert (
        compare("c", **segment(angle=90, arcType="CENTER"))["status"] == "unsupported"
    )
    assert (
        compare_saved_routes(before, before, preview=preview)["status"] == "unsupported"
    )
    preview["actions"].append(dict(a, id="second"))
    assert compare("d", **segment(angle=90.001, arcType="DOT"))["arcs"]["missing"] == 1


def test_changed_arc_precision_is_not_an_input_grid(tmp_path):
    source = segment(0, 100.04, angle=-86.5742, arcType="DOT")
    before = board(
        tmp_path / "before",
        row("ARC", "a", **source),
        row("ARC", "b", **dict(source, layerId=2)),
    )
    edit, remove = before.board().pcb.of("ARC")
    target = dict(source, width=9.6)
    preview = {
        "baseline": before.digest,
        "status": "planned",
        "actions": [
            dict(edit.location(), expected=edit.body, value=target),
            dict(remove.location(), expected=remove.body, value=None),
        ],
    }

    def compare(name, **changes):
        saved = board(tmp_path / name, row("ARC", "out", **(target | changes)))
        return compare_saved_routes(
            before, saved, preview=preview, include_arcs=True, input_grid_mil=0.1
        )

    assert compare("exact")["status"] == "passed"
    for name, change in (
        ("endpoint", {"endX": 100}),
        ("sweep", {"angle": -86.6}),
        ("width", {"width": 10}),
        ("layer", {"layerId": 2}),
        ("net", {"netName": "D-"}),
    ):
        result = compare(name, **change)
        assert result["status"] == "failed"
        assert (
            result["arcs"]
            == result["raw"]["arcs"]
            == {"expected": 1, "saved": 1, "missing": 1, "extra": 1}
        )
    preview["actions"][0]["expected"] = {}
    with pytest.raises(ValueError, match="Stale"):
        compare("stale")


@pytest.mark.parametrize("layer", [-1, 999])
def test_unknown_saved_layer_cannot_look_like_an_empty_delta(tmp_path, layer):
    before = board(tmp_path / "before")
    after = board(tmp_path / "after", row("LINE", "unknown", **segment(layerId=layer)))
    preview = {"baseline": before.digest, "status": "no_changes", "actions": []}
    result = compare_saved_routes(before, after, preview=preview)
    assert result["status"] == "unsupported"
    graphic = board(tmp_path / "silk", row("LINE", "label", **segment(layerId=3)))
    assert compare_saved_routes(before, graphic, preview=preview)["status"] == "passed"


def test_degenerate_line_does_not_pass_as_supported_geometry(tmp_path):
    before = board(tmp_path / "before")
    after = board(tmp_path / "after", row("LINE", "dot", **segment(end=0)))
    preview = trace_preview(before)
    preview["actions"][0]["value"]["endX"] = 0
    result = compare_saved_routes(before, after, preview=preview)
    assert result["status"] == "unsupported"


def test_disabled_outer_layers_cannot_pass_as_legacy_two_layer_stack(tmp_path):
    from test_circuit_requirements import circuit

    def project(folder, enabled):
        return Project.read(
            circuit(
                tmp_path / folder,
                row("LAYER", (1,), layerType="TOP", use=enabled),
                row("LAYER", (2,), layerType="BOTTOM", use=enabled),
            )
        )

    before = project("before", True)
    saved = project("saved", False)
    preview = EasyEDADesign.from_file(before.manifest).preview()
    assert compare_saved_routes(before, before, preview=preview)["status"] == "passed"
    result = compare_saved_routes(before, saved, preview=preview)
    assert result["status"] == "unsupported"
