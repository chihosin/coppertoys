"""Saved circuit bindings and measurements on synthetic copper."""

import json
from pathlib import Path
from runpy import run_path

import pytest
from coppertoys import Project, quality
from coppertoys.profiles import resolve_requirements
from test_schematic import FIRST, SECOND, attr, component, doc, line, symbol, wire


def circuit(root, *extra, rename="U1"):
    root.mkdir()
    profile = {
        "boards": {"board": {"uuid": "board", "title": "example"}},
        "schematics": {"sch": {"uuid": "sch", "name": "top", "board": "board"}},
        "sheets": {"top": {"uuid": "top", "title": "Top", "schematic_uuid": "sch"}},
        "pcbs": {"pcb": {"uuid": "pcb", "board": "board"}},
    }
    manifest = root / "test.eprj3"
    manifest.write_text(json.dumps({"profile": profile}))
    (root / "config.ecfg").write_text(doc("SCH", "sch"))
    page = doc("SCH_PAGE", "top")
    pcb = doc("PCB", "pcb") + line("CANVAS", "CANVAS", originX=0, originY=0, unit="mm")
    pcb += line(
        "POLY",
        "edge",
        layerId=11,
        path=[-50, -150, "L", 200, -150, 200, 50, -50, 50, -50, -150],
    )
    footprint = doc("FOOTPRINT", "fp") + line("META", "META", title="test")
    for uid, ref, x in [("load", rename, 0), ("cap", "C1", 100)]:
        page += component(uid, x, "part", Designator=ref, **{"Unique ID": uid})
        pcb += line(
            "COMPONENT", uid, layerId=1, angle=0, x=x, y=0, attrs={"Unique ID": uid}
        )
        pcb += attr(uid, "Designator", ref) + attr(uid, "Footprint", "fp")
        for i, net in enumerate(("P", "N"), 1):
            pos = x + 20 * (i - 1)
            page += wire(uid + net, pos, pos + 5, net)
            pcb += line(
                "PAD_NET",
                json.dumps(["PAD_NET", uid, str(i), net], separators=(",", ":")),
                padNet=net,
            )
    for i, net in enumerate(("P", "N")):
        pcb += line(
            "NET",
            json.dumps(["NET", net], separators=(",", ":")),
            differentialName="test",
            isPositiveNet=i == 0,
        )
        pcb += track("track-" + net, net, 0, -40 * i, 100, -40 * i)
        footprint += line(
            "PAD",
            net,
            num=str(i + 1),
            centerX=0,
            centerY=-40 * i,
            layerId=1,
            plated=True,
            padAngle=0,
            hole=None,
            specialPad=[],
            defaultPad={"padType": "RECT", "width": 10, "height": 10},
        )
    (root / "page.esch2").write_text(page + symbol("part", 2, [("A", 0), ("B", 20)]))
    (root / "board.epcb2").write_text(pcb + "".join(extra) + footprint)
    return manifest


def track(uid, net, x, y, end, bottom, layer=1):
    return line(
        "LINE",
        uid,
        netName=net,
        layerId=layer,
        startX=x,
        startY=y,
        endX=end,
        endY=bottom,
        width=5,
    )


def request(uid="path", **changes):
    return {
        "id": uid,
        "kind": "path",
        "roles": {"start": "U1.1", "end": "C1.1"},
        "limit": {"metric": "length_mm", "maximum": 3},
        "strength": "required",
        "source": "Drawing A",
        **changes,
    }


def pair(uid="pair", **changes):
    return request(
        uid,
        kind="differential",
        roles={
            "positive_start": "U1.1",
            "positive_end": "C1.1",
            "negative_start": "U1.2",
            "negative_end": "C1.2",
        },
        **{"limit": {"metric": "skew_mm", "maximum": 0.1}, **changes},
    )


def test_occurrence_pad_alias_and_nc(tmp_path):
    sample = run_path(
        str(Path(__file__).parent / "sdk_parity/test_sdk06_connections.py")
    )
    manifest = sample["project"](tmp_path).project.project_path
    explicit = {"instance": FIRST, "component": "A", "pin": "1", "pad": "a"}
    other = {"instance": SECOND, "component": "B", "pin": "2"}
    bound = resolve_requirements(
        manifest,
        [
            request("ambiguous", roles={"start": "R1.1", "end": other}),
            request(
                "nc",
                roles={"start": {**explicit, "pin": "3", "pad": "d"}, "end": other},
            ),
            request(
                "duplicate",
                roles={"start": {"component": "A", "pin": "1"}, "end": other},
            ),
            request("alias", roles={"start": explicit, "end": other}),
            request(
                "ground", roles={"start": {"component": "A", "pin": "2"}, "end": other}
            ),
        ],
    )
    assert [item["id"] for item in bound["unresolved"]] == [
        "ambiguous",
        "nc",
        "duplicate",
        "alias",
    ]
    assert "NC" in bound["unresolved"][1]["reason"]
    start = bound["requirements"][3]["endpoints"]["start"]
    assert start["net"] == "ALIAS" and "A" in start["aliases"] and start["pad"] == "a"
    assert bound["requirements"][4]["endpoints"]["end"]["instance"] == SECOND


def test_rename_conflicts_and_unsupported_quantities(tmp_path):
    manifest = circuit(tmp_path / "test", rename="U9")
    roles = {"start": {"component": "load", "pin": "1"}, "end": "C1.1"}
    bound = resolve_requirements(
        manifest,
        [
            request("old"),
            request("upper", roles=roles),
            request("lower", roles=roles, limit={"metric": "length_mm", "minimum": 4}),
            request("wish", roles=roles, strength="preferred"),
            request(
                "unknown", roles=roles, limit={"metric": "impedance_ohm", "maximum": 50}
            ),
        ],
    )
    issues = {item["id"]: item["reason"] for item in bound["unresolved"]}
    assert set(issues) == {"old", "upper", "lower", "unknown"}
    assert "conflict" in issues["lower"] and "unsupported" in issues["unknown"]
    assert bound["requirements"][1]["endpoints"]["start"]["ref"] == "U9"


def test_variant_pair_and_optional_links(tmp_path):
    manifest = circuit(tmp_path / "test")
    variant = {
        "name": "no cap",
        "parts": {"U1": {"fit": "manual"}, "C1": {"fit": "dnp"}},
    }
    bound = resolve_requirements(
        manifest, [pair(), request("link", links=["C1"])], variant=variant
    )
    assert len(bound["unresolved"]) == 2
    assert bound["requirements"][0]["endpoints"]["positive_end"]["fit"] == "dnp"
    variant["parts"]["C1"] = {"fit": "manual", "lcsc": "C123"}
    with pytest.raises(ValueError, match="stale"):
        resolve_requirements(manifest, [pair()], variant=variant)
    contradictory = pair()
    contradictory["roles"]["negative_end"] = "C1.1"
    bound = resolve_requirements(manifest, [contradictory, pair("ok")])
    assert [x["id"] for x in bound["unresolved"]] == ["pair"]


def test_profile_and_rule_context(tmp_path):
    manifest = circuit(tmp_path / "b")
    profile = tmp_path / "DESIGN.md"
    profile.write_text("`@pcb.json`")
    target = {"kind": "rf", "impedanceOhm": 50}
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "ordinarySignal": {"preferredWidthMil": 10, "escapeWidthMil": 6},
                "specialNets": {"P": target},
            }
        )
    )
    bound = resolve_requirements(
        manifest,
        iter(
            [request(), request("other"), request("mode", conditions={"switch": None})]
        ),
        profile=profile,
    )
    assert len(bound["rules"]) == 1
    assert bound["requirements"][0]["specialNets"] == {"P": target}
    assert [item["id"] for item in bound["unresolved"]] == ["mode"]
    assert bound["evidence"]["profile_sha256"]


def stack():
    result = ""
    for i, (uid, kind) in enumerate(((1, "TOP"), (360, "SUBSTRATE"), (2, "BOTTOM"))):
        result += line("LAYER", f'["LAYER",{uid}]', layerType=kind, use=uid != 360)
        result += line(
            "LAYER_PHYS",
            f'["LAYER_PHYS",{uid}]',
            zIndex=i,
            thickness=60 if uid == 360 else 1,
        )
    return result


def measure(manifest, rows, **options):
    bound = resolve_requirements(manifest, rows, **options)
    result = quality.measure_requirements(Project.read(manifest), bound)
    return json.loads(json.dumps(result, allow_nan=False))


def test_actuals_preference_and_assertion_are_separate(tmp_path):
    path = circuit(tmp_path / "b", stack())
    report = measure(
        path,
        [
            request(),
            request("width", limit={"metric": "min_width_mm", "minimum": 0.2}),
            request(
                "shorter",
                limit={"metric": "length_mm", "maximum": 2},
                strength="preferred",
            ),
            request(
                "unknown",
                limit={"metric": "impedance_ohm", "maximum": 50},
                verified=True,
            ),
            request("ref", limit={"metric": "unreferenced_mm", "maximum": 0}),
        ],
    )
    assert report["status"] == "failed"
    assert [r["id"] for r in report["failed"]] == ["width"]
    assert report["failed"][0]["value"] == pytest.approx(0.127)
    assert [r["id"] for r in report["advisory"]] == ["shorter"]
    assert {r["id"] for r in report["unresolved"]} == {"ref", "unknown"}
    actual = next(x for x in report["evaluated"] if x["id"] == "path")
    assert actual["value"] == pytest.approx(2.54)
    assert actual["paths"]["path"]["segments"][0]["id"] == "track-P"
    assert report["evidence"]["copper"] == "saved"


def test_pair_geometry_and_reference_gap(tmp_path):
    path = circuit(
        tmp_path / "b", stack(), plane("one", -10, 40), plane("two", 60, 110)
    )
    report = measure(
        path,
        [
            pair(),
            pair(
                "geometry",
                limit={"metric": "parallel_fraction", "minimum": 0.8},
                settings={"width_mm": 0.127, "gap_mm": 0.889, "band_mm": 0.01},
            ),
            request(
                "gap",
                limit={"metric": "unreferenced_mm", "maximum": 0},
                settings={"reference": "N"},
            ),
        ],
    )
    by_id = {x["id"]: x for x in report["evaluated"]}
    assert by_id["pair"]["value"] == 0
    assert by_id["geometry"]["value"] == pytest.approx(1.0)
    assert by_id["gap"]["status"] == "failed"
    assert by_id["gap"]["value"] == pytest.approx(0.508)


def plane(uid, x, end):
    return line(
        "FILL",
        uid,
        netName="N",
        layerId=2,
        fillStyle="SOLID",
        path=[x, -130, "L", end, -130, end, 10, x, 10, x, -130],
    )


def via(uid, x, y, net="N"):
    return line(
        "VIA",
        uid,
        netName=net,
        viaType="NORMAL",
        centerX=x,
        centerY=y,
        viaDiameter=12,
        holeDiameter=6,
    )


def bypass(uid, **changes):
    return request(
        uid,
        kind="bypass",
        roles={"load": "U1.1", "supply": "C1.1", "return": "C1.2"},
        **{"limit": {"metric": "supply_length_mm", "maximum": 3}, **changes},
    )


def test_bypass_return_keeps_disconnected_nearest_via_separate(tmp_path):
    path = circuit(
        tmp_path / "b",
        stack(),
        plane("plane", -10, 160),
        via("near", 120, -40),
        via("far", 100, -120),
        track("exit", "N", 100, -40, 100, -120),
    )
    report = measure(
        path,
        [
            bypass("b"),
            bypass(
                "ret",
                limit={"metric": "return_length_mm", "maximum": 2},
                settings={"return_layer": 2},
            ),
        ],
    )
    assert report["failed"][0]["id"] == "ret"
    assert report["failed"][0]["value"] == pytest.approx(2.032)
    assert report["failed"][0]["return"]["first"][0]["id"] == "far"
    assert any(r["id"] == "b" and "return" in r["reason"] for r in report["unresolved"])
    assert any(
        r["id"] == "b" and r["value"] == pytest.approx(2.54)
        for r in report["evaluated"]
    )


@pytest.mark.parametrize(
    "extra",
    [
        track("stub", "P", 50, 0, 50, 20),
        track("other", "P", 0, 0, 50, 20) + track("join", "P", 50, 20, 100, 0),
    ],
)
def test_off_path_copper_is_not_a_unique_route(tmp_path, extra):
    path = circuit(tmp_path / "b", stack(), extra)
    report = measure(path, [request(), pair()])
    assert report["status"] == "incomplete"
    assert {r["id"] for r in report["unresolved"]} == {"path", "pair"}
    assert all(r["off_path"] for r in report["unresolved"])


def test_stale_inputs_and_dnp_do_not_authorize_measurement(tmp_path):
    path = circuit(tmp_path / "b", stack())
    original = Project.read(path)
    variant = {
        "name": "empty",
        "parts": {"C1": {"fit": "dnp"}, "U1": {"fit": "manual"}},
    }
    report = measure(path, [bypass("b")], variant=variant)
    assert report["status"] == "incomplete" and report["unresolved"][0]["value"] is None
    bound = resolve_requirements(path, [request()])
    with pytest.raises(ValueError):
        quality.measure_requirements(original, bound, evidence={"verified": True})
    bound["requirements"][0]["source"] = "changed"
    with pytest.raises(ValueError):
        quality.measure_requirements(original, bound)
    bound = resolve_requirements(path, [request()])
    path.write_text(path.read_text() + " ")
    with pytest.raises(ValueError):
        quality.measure_requirements(original, bound)
    with pytest.raises(ValueError):
        quality.measure_requirements(Project.read(path), bound)


@pytest.mark.parametrize("dimensioned", [False, True])
def test_caller_via_cost_is_not_physical_depth(tmp_path, dimensioned):
    path = circuit(
        tmp_path / "b",
        stack() if dimensioned else "",
        via("one", 20, 0, "P"),
        via("two", 80, 0, "P"),
        track("middle", "P", 20, 0, 80, 0, 2),
        track("end", "P", 80, 0, 100, 0),
    )
    file = path.parent / "board.epcb2"
    file.write_text(
        file.read_text().replace(
            track("track-P", "P", 0, 0, 100, 0).strip(),
            track("track-P", "P", 0, 0, 20, 0).strip(),
        )
    )
    report = measure(path, [request(settings={"via_length_mm": 1.6})])
    if dimensioned:
        assert report["status"] == "failed"
        assert report["failed"][0]["value"] == pytest.approx((100 + 2 * 61) * 0.0254)
        assert not report["unresolved"]
    else:
        assert report["status"] == "incomplete"
        assert "via_separation" in report["unresolved"][0]["reason"]


def test_explicit_profile_pair_cannot_override_contradictory_pcb(tmp_path):
    profile = tmp_path / "DESIGN.md"
    profile.write_text("`@pcb.json`")
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "ordinarySignal": {"preferredWidthMil": 10, "escapeWidthMil": 6},
                "specialNets": {net: {"kind": "differential"} for net in ("P", "N")},
            }
        )
    )
    manifest = circuit(tmp_path / "test", stack())
    board = manifest.parent / "board.epcb2"
    board.write_text(
        board.read_text().replace('"differentialName":"test"', '"differentialName":""')
    )
    assert resolve_requirements(manifest, [pair()])["unresolved"]
    result = measure(manifest, [pair()], profile=profile)
    assert result["evaluated"][0]["pair_source"] == "profile and request"
    board.write_text(
        board.read_text().replace(
            '"differentialName":""', '"differentialName":"test"', 1
        )
    )
    assert resolve_requirements(manifest, [pair()], profile=profile)["unresolved"]


def test_segment_inside_destination_pad_is_not_a_stub(tmp_path):
    manifest = circuit(tmp_path / "test", stack(), track("under", "P", 96, 0, 100, 0))
    board = manifest.parent / "board.epcb2"
    board.write_text(
        board.read_text().replace(
            track("track-P", "P", 0, 0, 100, 0).strip(),
            track("track-P", "P", 0, 0, 96, 0).strip(),
        )
    )
    result = measure(manifest, [request()])
    assert result["status"] == "measured"
    assert result["evaluated"][0]["value"] == pytest.approx(2.54)


def test_missing_fill_never_becomes_a_clear_measurement(tmp_path):
    manifest = circuit(
        tmp_path / "test",
        stack(),
        line(
            "POUR",
            "missing",
            layerId=2,
            netName="N",
            pourType={"pourType": "SOLID", "fineness": 2},
        ),
    )
    result = measure(manifest, [request()])
    assert result["status"] == "incomplete"
    assert "missing" in result["unresolved"][0]["reason"].lower()


def test_stale_profile_and_invalid_settings(tmp_path):
    manifest = circuit(tmp_path / "test", stack())
    profile = tmp_path / "DESIGN.md"
    profile.write_text("`@pcb.json`")
    pcb = tmp_path / "pcb.json"
    pcb.write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "ordinarySignal": {"preferredWidthMil": 10, "escapeWidthMil": 6},
            }
        )
    )
    bound = resolve_requirements(manifest, [request()], profile=profile)
    pcb.write_text(pcb.read_text() + " ")
    with pytest.raises(ValueError):
        quality.measure_requirements(Project.read(manifest), bound)
    with pytest.raises(ValueError):
        resolve_requirements(
            manifest, [request(settings={"reference_layes": {"1": 2}})]
        )


def parallel_fill(layer):
    return line(
        "FILL",
        "bypass",
        netName="P",
        layerId=layer,
        fillStyle="SOLID",
        path=[0, -10, "L", 100, -10, 100, 10, 0, 10, 0, -10],
    )


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        (
            via("a", 20, 0, "P") + via("b", 80, 0, "P") + parallel_fill(2),
            {"a", "b", "bypass"},
        ),
        (via("stub", 50, 0, "P"), {"stub"}),
        (parallel_fill(1), {"bypass"}),
    ],
)
def test_conductors_outside_the_centerline_require_review(tmp_path, extra, expected):
    manifest = circuit(tmp_path / "board", stack(), extra)
    report = measure(manifest, [request(), pair()])
    assert report["status"] == "incomplete"
    assert {r["id"] for r in report["unresolved"]} == {"path", "pair"}
    for row in report["unresolved"]:
        assert row["value"] is None
        assert set(row["off_path"]) == expected


def test_disconnected_same_net_copper_cannot_change_the_path(tmp_path):
    manifest = circuit(
        tmp_path / "board",
        stack(),
        track("island", "P", 0, -100, 100, -100),
        via("island-via", 50, -100, "P"),
        parallel_fill(2),
    )
    report = measure(manifest, [request(), pair()])
    assert report["status"] == "measured"
    assert {row["id"]: row["value"] for row in report["evaluated"]} == pytest.approx(
        {"path": 2.54, "pair": 0.0}
    )


def test_repeated_references_keep_distinct_identities_and_diagnostics(tmp_path):
    manifest = circuit(tmp_path / "board", stack(), rename="C1")
    explicit = request(
        roles={
            "start": {"component": "load", "pin": "1"},
            "end": {"component": "cap", "pin": "1"},
        }
    )
    ambiguous = request("ambiguous", roles={"start": "C1.1", "end": "C1.1"})
    for requests in [[ambiguous], [ambiguous, explicit]]:
        report = measure(manifest, requests)
        assert report["status"] == "incomplete"
        rows = {r["id"]: r for r in report["unresolved"]}
        assert "ambiguous endpoint" in rows["ambiguous"]["reason"]
        if len(requests) > 1:
            endpoints = rows["path"]["endpoints"]
            assert {p["footprint"] for p in endpoints.values()} == {"load", "cap"}
            assert "duplicate" in rows["path"]["reason"]
            assert rows["path"]["value"] is None


def test_equal_width_in_mil_and_mm_meets_inclusive_limit(tmp_path):
    manifest = circuit(tmp_path / "board", stack())
    board = manifest.parent / "board.epcb2"
    board.write_text(board.read_text().replace('"width":5', '"width":6'))
    report = measure(
        manifest, [request(limit={"metric": "min_width_mm", "minimum": 0.1524})]
    )
    assert report["evaluated"][0]["value"] == pytest.approx(0.1524)
    assert report["status"] == "measured"


def test_rule_lookup_scope_cannot_mask_conflicting_path_limits(tmp_path):
    manifest = circuit(tmp_path / "board", stack())
    bound = resolve_requirements(
        manifest,
        [
            request(),
            request(
                "lower", scope={"layer": 1}, limit={"metric": "length_mm", "minimum": 4}
            ),
        ],
    )
    assert len(bound["rules"]) == 2
    assert {r["id"] for r in bound["unresolved"] if "conflict" in r["reason"]} == {
        "path",
        "lower",
    }


@pytest.mark.parametrize(
    "mode, ref_status, length, area_gap",
    [
        ("solid", "covered", 0, False),
        ("split", "gap", 0.508, True),
        ("absent", "no_reference_metal", 2.54, True),
        ("edge", "gap", 0, True),
    ],
)
def test_reference_geometry_is_json_safe(tmp_path, mode, ref_status, length, area_gap):
    fills = {
        "solid": [plane("one", -10, 110)],
        "split": [plane("one", -10, 40), plane("two", 60, 110)],
        "absent": [],
        "edge": [
            line(
                "FILL",
                "one",
                netName="N",
                layerId=2,
                fillStyle="SOLID",
                path=[-10, -130, "L", 110, -130, 110, 1, -10, 1, -10, -130],
            )
        ],
    }
    manifest = circuit(tmp_path / "sample", stack(), *fills[mode])
    report = measure(
        manifest,
        [
            request(
                "reference",
                limit={"metric": "unreferenced_mm", "maximum": 0},
                settings={"reference": "N"},
            )
        ],
    )
    row = report["evaluated"][0]
    reference = row["reference"]["1"]
    assert row["value"] == pytest.approx(length)
    assert reference["status"] == ref_status
    assert (reference["missing_area"] > 0) is area_gap
    assert (reference["missing"]["bounds"] is None) is (not area_gap)


@pytest.mark.parametrize("make", [request, pair])
def test_area_and_centerline_requirements_are_independent(tmp_path, make):
    manifest = circuit(
        tmp_path / "test",
        stack(),
        line(
            "FILL",
            "one",
            netName="N" if make is request else "GND",
            layerId=2,
            fillStyle="SOLID",
            path=[-10, -130, "L", 110, -130, 110, 1, -10, 1, -10, -130],
        ),
    )
    rows = [
        make(
            metric,
            limit={"metric": metric, "maximum": 0},
            settings={"reference": "N" if make is request else "GND"},
        )
        for metric in ("unreferenced_mm", "unreferenced_mm2")
    ]
    first = measure(manifest, rows)
    assert first["evaluated"] == measure(manifest, rows[::-1])["evaluated"]
    length, area = first["evaluated"]
    assert length["status"] == "measured" and length["value"] == 0
    assert area["status"] == "failed" and area["units"] == "mm2"
    assert area["value"] == pytest.approx(0.099968376, abs=1e-7)
    assert area["reference"]["1"]["gaps"][0]["trace_ids"] == ["track-P"]
    assert area["largest_gap_mm2"] == area["value"]


@pytest.mark.parametrize("cross_y", [0, -90])
def test_bypass_rejects_shorted_supply_or_return(tmp_path, cross_y):
    path = circuit(
        tmp_path / "b",
        stack(),
        plane("plane", -10, 160),
        via("far", 100, -120),
        track("exit", "N", 100, -40, 100, -120),
        track("short", "X", 50, cross_y - 10, 130, cross_y + 10),
    )
    report = measure(
        path,
        [
            bypass(
                "ret",
                limit={"metric": "return_length_mm", "maximum": 3},
                settings={"return_layer": 2},
            ),
        ],
    )
    assert report["status"] == "incomplete"
    assert report["evaluated"][0]["value"] is None
    assert "short" in report["unresolved"][0]["reason"].lower()
