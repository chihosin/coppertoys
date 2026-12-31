"""Physical failures shared by audit, inspection and production."""

import pytest

pytest.importorskip("shapely")
import itertools

from coppertoys.copper import CopperBoard, Trace, Via
from coppertoys.design import Pad
from shapely import Point, Polygon, box


def land(ref, x):
    g = Point(x, 0).buffer(0.15)
    return Pad(ref, "1", "S", (1,), (x, 0), g, g, Polygon(), False)


@pytest.mark.parametrize("length", [0, 1.27])
def test_physical_end_preserves_ids(length):
    tracks = [
        Trace("S", 1, 0.15, (0, 0), (5.08, 0), "trunk"),
        Trace("S", 1, 0.15, (2.54, 0), (2.54, 2.54), "leg"),
        Trace("S", 1, 0.18, (2.54, 2.54), (2.54, length), "copy"),
    ]
    board = CopperBoard(
        [land("A", 0), land("B", 5.08)], tracks, [], [], box(-1, -1, 7, 5)
    )
    for lines in [tracks, list(reversed(tracks))]:
        board.traces = lines
        assert [row[-1] for row in board.audit()["open_ends"]] == [(2.54, 2.54)]
        (finding,) = board.audit_findings()
        assert set(finding.objects) == {"leg", "copy"}
    board.traces = tracks + [Trace("S", 1, 0.15, (2.54, 2.54), (2.54, 4), "exit")]
    assert [row[-1] for row in board.audit()["open_ends"]] == [(2.54, 4)]


def test_copper_policy_and_new_evidence():
    from coppertoys.copper import copper_issues

    b = CopperBoard(
        [land("J1", 4)],
        [Trace("G", 1, 0.05, (1.95, 2), (2.05, 2), "buried")],
        [Via("G", (2, 2), 0.6, 0.3, "via")],
        [],
        box(-1, -1, 6, 4),
    )
    report = b.audit()
    assert copper_issues(report) == (["inside_drill"], [])
    report["inside_drill"] = []
    assert copper_issues(report) == ([], [])
    for key in (
        "open_ends",
        "disconnected",
        "isolated_fills",
        "shorts",
        "inside_drill",
        "point_contacts",
    ):
        assert copper_issues(dict(report, **{key: False})) == ([], [key])
        assert copper_issues(
            dict(report, **{key: {"N": []} if key == "disconnected" else ["bad"]})
        ) == ([key], [])


def test_touching_corners_do_not_become_clear_through_another_path():
    from coppertoys.copper import copper_issues
    from coppertoys.inspection import measure, parse

    board = CopperBoard(
        [],
        [],
        [],
        [
            ("S", 1, box(0, 0, 1, 1)),
            ("S", 1, box(1, 1, 2, 2)),
            ("S", 1, box(0.4, 0.7, 1.6, 1.3)),
        ],
        box(-1, -1, 3, 3),
    )
    measured = measure(board, parse(["project", "check", "films"]))
    assert "point_contacts" in copper_issues(measured["copper"])[0]
    assert not measured["copper"]["disconnected"]
    assert "copper.point_contacts" in measured["failed"]
    assert "copper.minimum" in measured["missing"]


def test_exact_copy_preserves_union_but_a_missing_bridge_splits_pads():
    from coppertoys import quality
    from coppertoys.measurements import metal
    from coppertoys.stackup import Stackup

    stack = Stackup(
        (1, 15, 16, 2),
        ("TOP", "SIGNAL", "SIGNAL", "BOTTOM"),
        (0.035,) * 4,
        (0.4, 0.6, 0.4),
        "test",
    )
    trunk = Trace("S", 1, 0.15, (0, 0), (5.08, 0), "trunk")
    copy = Trace("S", 1, 0.15, trunk.b, trunk.a, "copy")
    leg = Trace("S", 1, 0.15, (2.54, 0), (2.54, 2.54), "sense")
    inner = Trace("S", 15, 0.15, trunk.a, trunk.b, "inner")
    board = CopperBoard(
        [land("A", 0), land("B", 5.08)],
        [trunk, copy, leg, inner],
        [],
        [],
        box(-1, -1, 7, 5),
        stack,
    )
    both = metal(board, "S", 1)
    inventory = quality.route_inventory(board)
    assert len(inventory["overlaps"]) == 2
    assert all(
        set(row["objects"]) == {"copy", "trunk"} for row in inventory["overlaps"]
    )
    board.traces = [trunk, leg]
    assert both.equals(metal(board, "S", 1))
    assert not board.audit()["disconnected"]
    assert not quality.route_inventory(board)["overlaps"]
    board.traces = [leg]
    assert board.audit()["disconnected"]


@pytest.fixture
def junctions(tmp_path):
    import json
    from pathlib import Path
    from runpy import run_path

    from coppertoys import Project, native, review

    root = tmp_path / "copy"
    (root / "pcb").mkdir(parents=True)
    manifest = root / "demo.eprj3"
    profile = {
        "boards": {"B": {"uuid": "B", "title": "Demo"}},
        "pcbs": {"pcb": {"uuid": "pcb", "board": "B"}},
    }
    manifest.write_text(json.dumps({"profile": profile}))
    doc = run_path(str(Path(__file__).with_name("test_stackup.py")))["source"]()
    stack = [
        dict(
            doc[i + 1][1],
            layerId=json.loads(doc[i][0]["id"])[1],
            layerType=doc[i][1]["layerType"],
        )
        for i in range(1, 15, 2)
    ]
    for layer in (1, 16, 2):
        for arm, y in (("straight", -100), ("up", -50)):
            doc.append(
                (
                    {"type": "LINE", "id": f"{arm}-{layer}"},
                    {
                        "layerId": layer,
                        "netName": "USB&",
                        "width": 10,
                        "startX": 10,
                        "startY": -100,
                        "endX": 60,
                        "endY": y,
                    },
                )
            )
    jog = [(160, -200), (200, -200), (210, -210), (250, -210)]
    for index, ((x, y), (u, v)) in enumerate(itertools.pairwise(jog)):
        doc.append(
            (
                {"type": "LINE", "id": f"jog-{index}"},
                {
                    "layerId": 1,
                    "netName": "GND",
                    "width": 8,
                    "startX": x,
                    "startY": y,
                    "endX": u,
                    "endY": v,
                },
            )
        )
    doc.append(
        (
            {"type": "FILL", "id": "ground"},
            {
                "layerId": 1,
                "netName": "GND",
                "fillStyle": "SOLID",
                "width": 0,
                "path": [["R", 145, -185, 120, 45, 0, 0]],
            },
        )
    )
    docs = {"pcb": doc}
    source = native.encode_documents(docs)
    (root / "pcb" / "demo.epcb2").write_text(source)
    project = Project.read(manifest)
    check = tmp_path / "check.json"
    proof = native.seal(
        {
            "schema": "native-check/2",
            "summary": {"status": "passed"},
            "files": project.files,
            "report": {
                "project": "project",
                "board": "Demo",
                "pcb": "pcb",
                "session": "session",
                "sheets": {},
                "components": [],
                "copper": [],
                "source": source,
                "stackup": {"unit": "mil", "layers": stack},
                "design_sha256": native.design_digest(docs),
                "project_sha256": project.digest,
            },
        }
    )
    check.write_text(json.dumps(proof))
    report = review.review_project(
        project, evidence=proof, checks=["routing", "copper"]
    )
    return manifest, check, json.loads(json.dumps(report))


def _examples(report):
    from coppertoys.review import summarize_review

    summary = summarize_review(report, sites=True, examples_per_check=3)
    return {
        example["layer"]: example
        for example in summary["sites"]["acute_junctions"]["examples"]
    }


def test_report_objects_stay_visible_when_zones_are_hidden(junctions):
    from coppertoys import inspection, review

    report = junctions[2]
    families = review.summarize_review(report, sites=True)["sites"]
    for family in ("jogs", "track_coverage", "copper_notches"):
        site = families[family]["examples"][0]
        view = inspection.review_site(*junctions, site)
        assert all(uid in view["svg"]["zones_hidden"] for uid in site["primitive_ids"])
        if family == "track_coverage":
            assert "ground" in view["svg"]["zones_shown"]
            assert "ground" not in view["svg"]["zones_hidden"]
            assert any("repour" in note for note in view["limitations"])
    report["checks"]["copper_notches"]["source"] = "image"
    image = review.summarize_review(report, sites=True)["sites"]["copper_notches"]
    with pytest.raises(ValueError):
        inspection.review_site(*junctions, image["examples"][0])


def test_location_requires_the_same_native_objects_and_source(junctions):
    from coppertoys.inspection import review_site

    manifest, check, report = junctions
    site = _examples(report)[2]
    result = review_site(*junctions, site)
    assert result["primitive_ids"] == ["straight-2", "up-2"]
    assert result["net"] == "USB&"
    assert result["source"] == "centerline"
    assert result["xy"] == [0.254, 2.54]
    assert result["film"] is None and result["svg"]["film"] is None
    assert "straight-2" in result["svg"]["zones_shown"]
    assert "straight-1" not in result["svg"]["zones_shown"]
    for change in (
        {"pointers": ["/checks/routing/acute_junctions/0"]},
        {"source": "image"},
        {"layer": 1},
    ):
        with pytest.raises(ValueError):
            review_site(*junctions, {**site, **change})
    with pytest.raises(ValueError):
        review_site(manifest, check, dict(report, status="measured"), site)
    for key in ("digest", "board", "pcb", "evidence"):
        changed = {**report, key: "different"}
        with pytest.raises(ValueError):
            review_site(manifest, check, changed, _examples(changed)[2])


@pytest.mark.parametrize(
    "replacement",
    [
        {"net": "Wrong"},
        {"primitive_ids": ["straight-1", "up-2"]},
        {"tracks": [0, 1]},
        {"xy": [1.5, 2.54]},
        {"xy": [-0.1, 2.54]},
    ],
)
def test_new_projection_cannot_bind_a_false_junction(junctions, replacement):
    from coppertoys.inspection import review_site

    report = junctions[2]
    row = next(
        hit
        for hit in report["checks"]["routing"]["acute_junctions"]
        if hit["layer"] == 2
    )
    row.update(replacement)
    with pytest.raises(ValueError):
        review_site(*junctions, _examples(report)[2])


def _films(check, *, layer=2, replace=None, missing=False):
    import json
    from hashlib import sha256
    from zipfile import ZipFile

    from coppertoys import native

    pytest.importorskip("gerbonara")
    proof = json.loads(check.read_bytes())
    films = check.parent / "films"
    films.mkdir()
    label, extension, function = {
        2: ("BottomLayer", "GBL", "L4,Bot"),
        16: ("InnerLayer2", "G2", "L3,Inr"),
    }[layer]
    raw = f"""G04 Layer: {label}*
G04 Layer Configs: 1,15,16,2*
G04 Scale: 100 percent, Rotated: No, Reflected: No*
%TF.FileFunction,Copper,{function}*%
%TF.FilePolarity,Positive*%
%FSLAX46Y46*%
%MOMM*%
%ADD10C,0.254*%
D10*
X254000Y-2540000D02*
X1524000Y-2540000D01*
X254000Y-2540000D02*
X1524000Y-1270000D01*
M02*
"""
    if replace:
        raw = raw.replace(*replace)
    with ZipFile(films / "gerber.zip", "w") as archive:
        if not missing:
            archive.writestr(f"Gerber_{label}.{extension}", raw)
    for name in ("bom.csv", "placements.csv"):
        (films / name).write_text("")
    receipt = native.seal(
        {
            "schema": "native-films/2",
            "target": {
                key: proof["report"][key] for key in ("project", "board", "pcb")
            },
            "files": {
                file.name: sha256(file.read_bytes()).hexdigest()
                for file in films.iterdir()
            },
            "check_sha256": proof["sha256"],
            "project_sha256": proof["report"]["project_sha256"],
        }
    )
    (films / "receipt.json").write_text(json.dumps(receipt))
    return films


@pytest.mark.parametrize(
    "layer,member", [(2, "Gerber_BottomLayer.GBL"), (16, "Gerber_InnerLayer2.G2")]
)
def test_registered_views_keep_board_orientation(junctions, layer, member):
    from unittest.mock import patch
    from xml.etree.ElementTree import fromstring

    from coppertoys.inspection import review_site

    films = _films(junctions[1], layer=layer)
    from coppertoys import artwork

    before = sorted(f.relative_to(films.parent) for f in films.parent.rglob("*"))
    with patch.object(
        artwork, "gerber_geometry", wraps=artwork.gerber_geometry
    ) as decode:
        site = _examples(junctions[2])[layer]
        assert decode.call_count == 0
        result = review_site(*junctions, site, films=films)
        assert decode.call_count == 1
    assert before == sorted(
        f.relative_to(films.parent) for f in films.parent.rglob("*")
    )
    assert result["orientation"] == "top" and result["span_mm"] == 4
    assert result["film"]["member"] == member
    views = {k: fromstring(v) for k, v in result["svg"].items()}
    assert {v.find("{*}g").get("transform") for v in views.values()} == {
        "translate(0 64) scale(240.0) translate(1.746 -0.54)"
    }
    assert {v.get("data-layer") for v in views.values()} == {str(layer)}
    assert "Zones hidden" in views["zones_hidden"].find("{*}title").text
    assert "Zones shown" in views["zones_shown"].find("{*}title").text
    film = views["film"]
    assert "Pre-drill" in film.find("{*}title").text
    (ink,) = film.findall(".//{*}path[@data-kind]")
    assert ink.get("data-kind") == "film" and ink.get("data-source") == member
    assert "data-net" not in ink.attrib
    assert "1.651 1.27" in ink.get("d")
    assert "1.651 1.27" in result["svg"]["zones_shown"]


@pytest.mark.parametrize(
    "replace",
    [
        ("BottomLayer", "TopLayer"),
        ("L4,Bot", "L1,Top"),
        ("Positive", "Negative"),
        ("1,15,16,2", "1,16,15,2"),
        ("1,15,16,2", "1,15,16,17,18,2"),
        ("Reflected: No", "Reflected: Yes"),
        ("Y-", "Y"),
        ("X1524000", "X-1016000"),
    ],
)
def test_resealed_conflicting_film_rejected(junctions, replace):
    from coppertoys import EasyEDAError
    from coppertoys.inspection import review_site

    films = _films(junctions[1], replace=replace)
    with pytest.raises((EasyEDAError, ValueError)):
        review_site(*junctions, _examples(junctions[2])[2], films=films)


def test_missing_member_and_changed_bundle_are_distinct(junctions):
    from coppertoys.inspection import review_site

    films = _films(junctions[1], missing=True)
    site = _examples(junctions[2])[2]
    assert (
        review_site(*junctions, site, films=films)["svg"]
        == review_site(*junctions, site)["svg"]
    )
    with (films / "gerber.zip").open("ab") as archive:
        archive.write(b"changed")
    with pytest.raises(ValueError):
        review_site(*junctions, site, films=films)


def test_bound_export_cannot_follow_another_check_of_the_same_project(junctions):
    import json

    from coppertoys import native
    from coppertoys.inspection import review_site

    _, check, report = junctions
    films = _films(check)
    site = _examples(report)[2]
    proof = json.loads(check.read_bytes())
    proof.pop("sha256")
    proof["report"]["session"] = "other-session"
    other = native.seal(proof)
    check.write_text(json.dumps(other))
    view = review_site(*junctions, site)
    assert view["session"] == "other-session"
    assert view["check_sha256"] == other["sha256"]
    assert view["report_sha256"] == site["report_sha256"]
    with pytest.raises(ValueError):
        review_site(*junctions, site, films=films)


@pytest.fixture
def repour(junctions):
    import json

    from coppertoys import Project, native, review

    manifest, check, _ = junctions
    proof = json.loads(check.read_bytes())
    proof.pop("sha256")
    runtime = proof["report"]
    docs = native.parse_documents(runtime["source"])
    doc = docs["pcb"]
    doc.append(
        (
            {"type": "PAD", "id": "land"},
            {
                "layerId": 1,
                "netName": "USB&",
                "num": "1",
                "centerX": 60,
                "centerY": -50,
                "padAngle": 0,
                "plated": True,
                "hole": None,
                "specialPad": [],
                "defaultPad": {"padType": "RECT", "width": 40, "height": 20},
            },
        )
    )
    doc.append(
        (
            {"type": "POUR", "id": "coat"},
            {
                "layerId": 1,
                "netName": "USB&",
                "pourType": {"pourType": "SOLID", "fineness": 2},
                "path": [["R", 3, -20, 270, 340, 0, 0]],
            },
        )
    )
    (manifest.parent / "pcb/demo.epcb2").write_text(native.encode_documents(docs))
    project = Project.read(manifest)
    proof["files"] = project.files
    runtime.update(
        project_sha256=project.digest, design_sha256=native.design_digest(docs)
    )

    def readback(y):
        path = [[0.5, y, "L", 26, y, 26, y - 9, 0.5, y - 9, 0.5, y]]
        cache = (
            {"type": "POURED", "id": json.dumps(["POURED", "coat"])},
            {"pourFill": [{"fill": True, "strokeWidth": 0, "path": path}]},
        )
        runtime.update(
            session=f"repour-{y}",
            source=native.encode_documents({"pcb": doc + [cache]}),
            copper=[
                {
                    "Layer": 1,
                    "PourPrimitiveId": "coat",
                    "fills": [{"fill": True, "width": 0, "path": path}],
                }
            ],
        )
        result = native.seal(proof)
        check.write_text(json.dumps(result))
        return review.review_project(
            project, evidence=result, checks=["routing", "copper"]
        )

    return readback


def test_reprojected_pad_entry_must_cross_the_land_on_the_centerline(junctions, repour):
    from coppertoys import inspection, review

    report = repour(-19)

    def view():
        site = review.summarize_review(report, sites=True)["sites"]["pad_entries"][
            "examples"
        ][0]
        return inspection.review_site(*junctions[:2], report, site)

    assert view()["xy"] == pytest.approx([1.27, 1.524])
    report["checks"]["pad_entries"]["findings"][0]["xy"] = [1.39, 1.524]
    with pytest.raises(ValueError):
        view()


@pytest.mark.parametrize("family", ["copper_notches", "pad_notches"])
def test_buried_join_is_not_an_exposed_contour(junctions, repour, family):
    from coppertoys import inspection, review

    report = repour(-19)
    examples = review.summarize_review(report, sites=True, examples_per_check=20)[
        "sites"
    ][family]["examples"]
    site = next(row for row in examples if row["layer"] == 1)
    inspection.review_site(*junctions[:2], report, site)
    assert repour(-3)["digest"] == report["digest"]
    with pytest.raises(ValueError):
        inspection.review_site(*junctions[:2], report, site)


def test_bound_route_sites_reject_moved_line_and_wrong_check(junctions):
    from copy import deepcopy

    from coppertoys import Project, inspection, native, review

    manifest, check, _ = junctions
    p = Project.read(manifest)
    report = review.review_project(
        p,
        evidence=native.read_check(check, p),
        checks=["routing"],
        routing_style="orthogonal-45",
    )

    def sample(report, group):
        brief = review.summarize_review(report, sites=True, examples_per_check=25)
        assert not brief["unmapped"]
        return brief["sites"][group]["examples"][0]

    for family in ("route_lines", "route_steps", "route_bends"):
        site = sample(report, family)
        view = inspection.review_site(manifest, check, report, site)
        assert view["primitive_ids"] == site["primitive_ids"]
        assert view["check_sha256"] == report["checks"]["routing_style"]["check_sha256"]
    for field in ("check_sha256", "xy"):
        changed = deepcopy(report)
        r = changed["checks"]["routing_style"]
        if field == "xy":
            r["lines"][0]["xy"] = [1, 1]
        else:
            r[field] = "0" * 64
        with pytest.raises(ValueError):
            inspection.review_site(
                manifest, check, changed, sample(changed, "route_lines")
            )


def test_routing_arc_site_selects_authored_parent(junctions):
    import json

    from coppertoys import Project, inspection, native, review

    manifest, check, _ = junctions
    proof = json.loads(check.read_text())
    del proof["sha256"]
    docs = native.parse_documents(proof["report"]["source"])
    docs["pcb"].append(
        (
            {"type": "ARC", "id": "fillet"},
            {
                "arcType": "DOT",
                "netName": "GND",
                "layerId": 1,
                "width": 8,
                "startX": 120,
                "startY": -120,
                "endX": 150,
                "endY": -150,
                "angle": -90,
            },
        )
    )
    source = native.encode_documents(docs)
    (manifest.parent / "pcb/demo.epcb2").write_text(source)
    p = Project.read(manifest)
    proof["files"] = p.files
    proof["report"].update(
        source=source, design_sha256=native.design_digest(docs), project_sha256=p.digest
    )
    proof = native.seal(proof)
    check.write_text(json.dumps(proof))
    report = review.review_project(
        p, evidence=proof, checks=["routing"], routing_style="default"
    )

    def view():
        brief = review.summarize_review(report, sites=True)
        (site,) = brief["sites"]["route_arcs"]["examples"]
        return inspection.review_site(manifest, check, report, site)

    assert view()["primitive_ids"] == ["fillet"]
    report["checks"]["routing_style"]["arcs"][0]["sweep_deg"] = 90
    with pytest.raises(ValueError):
        view()


def test_reprojection_does_not_relabel_a_native_angle(junctions):
    from coppertoys import inspection

    manifest, check, report = junctions
    original = _examples(report)[2]
    view = inspection.review_site(manifest, check, report, original)
    assert view["min_angle_deg"] == pytest.approx(45)
    hit = next(
        r for r in report["checks"]["routing"]["acute_junctions"] if r["layer"] == 2
    )
    hit["angle"] = 1.0
    with pytest.raises(ValueError, match="Junction"):
        inspection.review_site(manifest, check, report, _examples(report)[2])


@pytest.mark.parametrize(
    ("family", "field"),
    [
        ("copper_notches", "findings"),
        ("pad_notches", "exposed"),
        ("pad_notches_preview", "preview"),
    ],
)
def test_local_view_rechecks_contour_angle(junctions, repour, family, field):
    from coppertoys import inspection, review

    report = repour(-3 if field == "preview" else -19)
    section = report["checks"][family.removesuffix("_preview")]
    hit = section[field][0]

    def view():
        site = review.summarize_review(report, sites=True)["sites"][family]["examples"][
            0
        ]
        return inspection.review_site(*junctions[:2], report, site)

    assert view()["min_angle_deg"] == pytest.approx(45)
    hit["angle"] = 12.0
    with pytest.raises(ValueError):
        view()
