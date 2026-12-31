"""Converted folders used by drawing, edits and copper verification."""

import pytest
from coppertoys import EasyEDAProject, Project, candidate, native
from coppertoys.design import Design, records
from coppertoys.fab.paths import bounds
from coppertoys.fab.virtual import virtual_view
from test_converted import land
from test_pcb import row


def fixture(root, *, inherited=True, side=1):
    draft = EasyEDAProject.create("converted", root)
    draft.add_pcb()
    files = draft.write_project()
    text = row(
        "POLY",
        "outline",
        layerId=11,
        path=["R", 0, 0, 1000, 500, 0, 0],
        width=5,
        netName="",
    )
    text += row("COMPONENT", "o", layerId=side, x=760, y=-350, angle=90, locked=False)
    keys = {"Device": "D", "Designator": "J1"}
    if not inherited:
        keys["Footprint"] = "F"
    for key, value in keys.items():
        text += row(
            "ATTR",
            key,
            parentId="o",
            key=key,
            value=value,
            layerId=3,
            keyVisible=False,
            valueVisible=False,
        )
    text += row("PAD_NET", ("o", "1", "pin"), padNet="")
    text += row("DOCHEAD", None, docType="DEVICE", uuid="D")
    text += row("META", "META", attributes={"Footprint": "F"})
    text += row("DOCHEAD", None, docType="FOOTPRINT", uuid="F")
    text += row("META", "META", title="Jack")
    text += row("CANVAS", "CANVAS", originX=100, originY=50)
    text += row(
        "PAD", "pin", **(land(130, 12, plated=True) | {"centerY": 60, "num": "1"})
    )
    with files.pcb_file.open("a") as stream:
        stream.write("\n" + text)
    return files


@pytest.mark.parametrize("side", [1, 2])
@pytest.mark.parametrize("inherited", [True, False])
def test_pin1_uses_the_placed_pad(tmp_path, side, inherited):
    files = fixture(tmp_path / "seed", side=side, inherited=inherited)
    project = Project.read(files.project_file)
    view = virtual_view(project)
    key = "PIN1_TOP" if side == 1 else "PIN1_BOTTOM"
    x, y, u, v = bounds(view.layers[key][0].paths)
    center = ((x + u) / 2, (y + v) / 2)
    assert center == pytest.approx(((750 if side == 1 else 770) * 0.0254, 320 * 0.0254))
    assert center == pytest.approx(
        Design(native.read_documents(files.pcb_file)).pads()[0].center
    )


def test_candidate_authorizes_inherited_footprint(tmp_path, monkeypatch):
    files = fixture(tmp_path / "seed")
    project = Project.read(files.project_file)
    design = Design(native.read_documents(files.pcb_file))
    records(design.parts["J1"][2], "META")[0][1]["title"] = "Changed"
    monkeypatch.setattr(candidate, "validate_sources", lambda *_: {})
    args = (None, files.project_file, tmp_path / "copy", design)
    with pytest.raises(ValueError, match="Unapproved footprints"):
        candidate.save_candidate(*args, expected_digest=project.digest)
    path = candidate.save_candidate(
        *args, expected_digest=project.digest, footprint_refs=["J1"]
    )
    reopened = Project.read(path)
    assert reopened.documents["F"][0].of("META")[0].body["title"] == "Changed"
    assert Project.read(files.project_file).digest == project.digest


def test_stitch_needs_a_complete_measured_stack():
    import json

    from coppertoys.stackup import native_through, through_span
    from test_converted import geometry_doc

    rows = []
    doc = geometry_doc()
    for index, (uid, kind) in enumerate(
        [
            (1, "TOP"),
            (360, "SUBSTRATE"),
            (15, "SIGNAL"),
            (361, "SUBSTRATE"),
            (16, "PLANE"),
            (362, "SUBSTRATE"),
            (2, "BOTTOM"),
        ]
    ):
        layer = {"layerId": uid, "layerType": kind, "use": True}
        dims = {"zIndex": index, "thickness": 2}
        rows.append(
            dict(layer, **dims, kind="dielectric" if kind == "SUBSTRATE" else "copper")
        )
        for key, value in [("LAYER", layer), ("LAYER_PHYS", dims)]:
            doc.append(({"type": key, "id": json.dumps([key, uid])}, value))
    via = {
        "viaType": "SUTURE",
        "centerX": 30,
        "centerY": -35,
        "viaDiameter": 26,
        "holeDiameter": 12,
        "netName": "GND",
        "ruleName": "",
    }
    doc.append(({"type": "VIA", "id": "stitch"}, via))
    design = Design({"p": doc})
    assert not design.via_keepouts()
    assert through_span(via, design.via_stack, "v") == (1, 15, 16, 2)
    for fault in (
        {"startLayer": 15},
        {"endLayerId": 16},
        {"isBlind": True},
        {"viaType": "BLIND"},
        {"ruleName": "blind"},
    ):
        with pytest.raises(ValueError, match="span"):
            through_span(via | fault, design.via_stack, "v")
    stitch = {"ViaType": 2, "DesignRuleBlindViaName": ""}
    report = {"stackup": {"unit": "mil", "layers": rows}}
    assert native_through(stitch, report)
    for key, value in [
        ("StartLayerId", 15),
        ("EndLayer", 16),
        ("IsBuried", True),
        ("DesignRuleBlindViaName", "blind"),
    ]:
        assert not native_through(stitch | {key: value}, report)
    rows.pop(1)
    assert not native_through(stitch, report)
    del doc[5]
    with pytest.raises(ValueError):
        Design({"p": doc}).via_keepouts()


def test_tear_tracks_real_pad_and_its_net():
    from coppertoys.copper import UnsupportedCopper, fixed_copper
    from coppertoys.geometry import plan_features
    from test_converted import geometry_doc

    doc = geometry_doc()
    path = [
        100,
        -80,
        "ARC",
        30,
        180,
        -96,
        "L",
        180,
        -104,
        "ARC",
        30,
        100,
        -120,
        "L",
        100,
        -80,
    ]
    drop = {"netName": "N", "layerId": 1, "path": path, "refs": ["trace", "pin"]}
    doc.extend(
        [
            ({"type": "PAD", "id": "pin"}, land(100, 1, "N")),
            (
                {"type": "LINE", "id": "trace"},
                {
                    "layerId": 1,
                    "startX": 100,
                    "startY": -100,
                    "endX": 200,
                    "endY": -100,
                    "width": 8,
                    "netName": "N",
                },
            ),
            ({"type": "TEARDROP", "id": "end"}, drop),
        ]
    )
    design = Design({"p": doc})
    net, g = fixed_copper(design)[1, "end"]
    assert net == "N" and g.area > 0
    assert any(f.name == "end" and f.geometry.equals(g) for f in plan_features(design))
    for change in (
        {"refs": ["missing"]},
        {"refs": ["trace", "trace"]},
        {"netName": "B"},
        {"layerId": 2},
        {"path": [path]},
        {"path": ["R", 0, 0, 5, 5, 0, 0]},
        {"path": [400, -30, "L", 460, -30, 460, -60, 400, -30]},
    ):
        doc[-1] = (doc[-1][0], drop | change)
        with pytest.raises(UnsupportedCopper):
            fixed_copper(Design({"p": doc}))


def test_fill_and_plane_polarities():
    from coppertoys.copper import _solid_fill
    from coppertoys.fab.paths import fill_groups
    from coppertoys.plane import PlaneRegion, UnsupportedPlane, plane_shape

    outer = [0, 0, "L", 100, 0, 100, -100, 0, -100, 0, 0]
    hole = [20, -20, "L", 40, -20, 40, -40, 20, -40, 20, -20]
    island = [110, 0, "L", 120, 0, 120, -10, 110, -10, 110, 0]
    assert fill_groups([hole, outer, island]) == [(1, 0), (2,)]
    row = {
        "netName": "GND",
        "fillStyle": "SOLID",
        "width": 1,
        "path": [outer, hole, island],
    }
    assert _solid_fill(row).area == pytest.approx(9700 * 0.0254**2)
    region = PlaneRegion("p", 15, "GND", (tuple(outer), tuple(hole)))
    assert plane_shape(region).area == pytest.approx(9600 * 0.0254**2)
    with pytest.raises(UnsupportedPlane):
        plane_shape(PlaneRegion("p", 15, "GND", region.path + (tuple(island),)))
    for bad in [
        outer,
        ["CIRCLE", 20, -20, 5],
        hole[:-2],
        [50, -50, "L", 120, -50, 90, -70, 50, -50],
    ]:
        with pytest.raises(ValueError):
            _solid_fill(row | {"path": [outer, bad]})


def test_copper_text_requires_native_isolation():
    from base64 import b64encode
    from io import BytesIO
    from zipfile import ZipFile

    from coppertoys.copper import UnsupportedCopper, fixed_copper
    from test_converted import geometry_doc

    def proof(kind="Text"):
        archive = BytesIO()
        with ZipFile(archive, "w") as z:
            z.writestr(
                "Gerber_TopLayer.GTL",
                f"""G04 Layer: TopLayer*
G04 Object Configs: {kind}*
G04 Layer Configs: 1,2,3*
%FSLAX45Y45*%
%MOMM*%
%ADD10C,0.25*%
D10*
X200000Y-200000D03*
M02*
""",
            )
        return {
            "boxes": {"t": {"minX": 50, "minY": -100, "maxX": 100, "maxY": -50}},
            "zip_base64": b64encode(archive.getvalue()).decode(),
        }

    doc = geometry_doc() + [
        (
            {"type": "STRING", "id": "t"},
            {"layerId": 1, "text": ".", "angle": 30, "mirror": True},
        )
    ]
    design = Design({"p": doc})
    net, shape = fixed_copper(design, text=proof())[1, "t"]
    assert not net and shape.bounds == pytest.approx((1.875, 1.875, 2.125, 2.125))
    bad = proof()
    bad["boxes"]["t"]["maxX"] = 65
    for evidence in (
        None,
        {},
        bad,
        proof("Text,Track"),
        {"error": "export failed"},
        proof() | {"zip_base64": "x"},
        proof() | {"boxes": {}},
    ):
        with pytest.raises(UnsupportedCopper):
            fixed_copper(design, text=evidence)
    doc.append(({"type": "STRING", "id": "b"}, {"layerId": 1, "text": "B"}))
    evidence = proof()
    evidence["boxes"]["b"] = evidence["boxes"]["t"]
    with pytest.raises(UnsupportedCopper):
        fixed_copper(Design({"p": doc}), text=evidence)


def test_explicit_copy_repair_requires_identical_readbacks(tmp_path, monkeypatch):
    from contextlib import nullcontext

    from coppertoys import conversion

    files = fixture(tmp_path / "seed")
    original = files.pcb_file.read_bytes()
    pad = row("PAD_NET", ("o", "1", "pin"), padNet="").encode()
    orphan = row("PAD_NET", ("o", "1", "stale"), padNet="").encode()
    assert pad in original
    source = original.replace(pad, pad + orphan)
    files.pcb_file.write_bytes(source)
    path = files.project_file
    preview = native.preview_pad_references(path)
    (issue,) = preview["pad_references"]
    uid = issue["source"]["id"]

    class Client:
        def task(self):
            return nullcontext(self)

    args = Client(), path, tmp_path / "repaired"
    digest = preview["project_sha256"]
    with pytest.raises(ValueError, match="Stale project"):
        conversion.repair_pad_references(*args, expected_digest="old", remove_ids=[uid])
    with pytest.raises(ValueError, match="Approve every"):
        conversion.repair_pad_references(*args, expected_digest=digest, remove_ids=[])
    part = {
        "PrimitiveId": "o",
        "Footprint": {"uuid": "F"},
        "Designator": "J1",
        "pads": [{"PrimitiveId": "opin", "PadNumber": "1", "Net": ""}],
    }
    delta = {}
    calls = []

    def examine(task, copy, *, expected_digest, schematic):
        assert copy != path and not schematic
        assert native.project_digest(copy) == expected_digest
        calls.append(copy)
        return {
            "project": "p",
            "board": "b",
            "pcb": issue["source"]["document"],
            "components": [part],
            "pcbNetlist": {"projectId": "p", **(delta if len(calls) % 2 == 0 else {})},
        }

    monkeypatch.setattr(native, "examine", examine)
    monkeypatch.setattr(native, "validate_sources", lambda *args: {})
    delta["changed"] = True
    with pytest.raises(ValueError, match="netlist changed"):
        conversion.repair_pad_references(
            *args, expected_digest=digest, remove_ids=[uid]
        )
    assert not args[-1].exists()
    delta.clear()
    dest = conversion.repair_pad_references(
        *args, expected_digest=digest, remove_ids=[uid]
    )
    assert (dest.parent / issue["source"]["path"]).read_bytes() == original
    assert files.pcb_file.read_bytes() == source and len(calls) == 4
    files.pcb_file.write_bytes(
        source.replace(orphan, orphan.replace(b'"padNet":""', b'"padNet":"other"'))
    )
    with pytest.raises(ValueError, match="resolve conflicts"):
        conversion.repair_pad_references(
            *args, expected_digest=native.project_digest(path), remove_ids=[uid]
        )
    assert len(calls) == 4


def test_config_migration_is_a_new_digest_and_preserves_unknowns(tmp_path, monkeypatch):
    import json
    from contextlib import nullcontext

    from coppertoys import conversion

    path = fixture(tmp_path / "seed").project_file
    data = json.loads(path.read_text())
    settings = {
        "netLabelCrossPageConnection": True,
        "netFlagCrossLayerConnection": False,
        "futureKey": [3],
    }
    data["config"] = row("META", "META", defaultSheet="") + row(
        "UNIVERSAL", "UNIVERSAL", **settings
    )
    path.write_text(json.dumps(data))
    old = native.project_digest(path)

    class Client:
        def task(self):
            return nullcontext(self)

    args = Client(), path, tmp_path / "output"
    monkeypatch.setattr(native, "validate_sources", lambda *args: {})

    def mutate(task, copy, **kw):
        copy.write_text(copy.read_text() + " ")

    monkeypatch.setattr(native, "examine", mutate)
    with pytest.raises(ValueError, match="Project changed"):
        conversion.migrate_config(*args, expected_digest=old)
    assert not args[-1].exists()
    monkeypatch.setattr(native, "examine", lambda *args, **kw: {})
    output = conversion.migrate_config(*args, expected_digest=old)
    new = Project.read(output)
    assert new.config["settings"]["UNIVERSAL"]["data"] == settings
    assert new.digest != old and Project.read(path).digest == old
    data["config"] += row("OTHER", "OTHER", ignore=False)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unrecognized"):
        conversion.migrate_config(*args, expected_digest=native.project_digest(path))


def test_teardrop_can_share_an_edge_but_not_only_a_point():
    from coppertoys.copper import UnsupportedCopper, fixed_copper
    from test_converted import geometry_doc

    doc = geometry_doc()
    pad = land(100, 1, "N") | {
        "defaultPad": {"padType": "RECT", "width": 40, "height": 40}
    }
    doc.append(({"type": "PAD", "id": "p"}, pad))
    tear = {
        "netName": "N",
        "layerId": 1,
        "refs": ["p"],
        "path": [120, -80, "L", 120, -120, 180, -100, 120, -80],
    }
    doc.append(({"type": "TEARDROP", "id": "t"}, tear))
    assert fixed_copper(Design({"p": doc}))[1, "t"][0] == "N"
    for path in (
        [120, -80, "L", 150, -80, 150, -100, 120, -80],
        [120.001, -80, "L", 120.001, -120, 180, -100, 120.001, -80],
    ):
        tear["path"] = path
        with pytest.raises(UnsupportedCopper):
            fixed_copper(Design({"p": doc}))


@pytest.mark.parametrize("side", [1, 2])
@pytest.mark.parametrize("angle", [90, 180])
def test_polygon_land_is_already_in_footprint_coordinates(tmp_path, side, angle):
    from coppertoys import EasyEDAPcb
    from coppertoys.fab import FabView
    from coppertoys.review import review_plan
    from shapely import Polygon

    files = fixture(tmp_path / "custom", side=side)
    docs = native.read_documents(files.pcb_file)
    pad = records(docs["F"], "PAD")[0][1]
    pad.update(
        layerId=1,
        padAngle=angle,
        hole=None,
        plated=False,
        defaultPad={
            "padType": "POLYGON",
            "path": [110, 50, "L", 150, 50, 150, 80, 110, 50],
        },
        topPasteExpansion=0,
        bottomPasteExpansion=0,
    )
    pcb_doc = next(doc for doc in docs.values() if doc[0][1]["docType"] == "PCB")
    records(pcb_doc, "PAD_NET")[0][1]["padNet"] = "N"
    files.pcb_file.write_text(native.encode_documents(docs))
    d = Design(docs)
    anchors = [(760, 340), (760, 300), (730 if side == 1 else 790, 300)]
    expected = [(x * 0.0254, y * 0.0254) for x, y in anchors]
    shape = Polygon(expected)
    assert d.pad("J1", "1").land(side).symmetric_difference(shape).area < 1e-10
    with EasyEDAPcb(files.project_file) as pcb:
        saved = pcb.footprints[0].pads[0]
        assert saved.land(side).symmetric_difference(shape).area < 1e-10
        assert saved.board_bounds.min_x == pytest.approx(shape.bounds[0])
        assert saved.board_bounds.max_y == pytest.approx(shape.bounds[3])
        local = saved.get_bounds()
        assert (local.min_x - saved.at_x, local.max_x - saved.at_x) == pytest.approx(
            (-20 * 0.0254, 10 * 0.0254) if side == 1 else (-10 * 0.0254, 20 * 0.0254)
        )
    view = FabView.from_project(Project.read(files.project_file))
    (item,) = [
        x for layer in view.layers.values() for x in layer if x.kind == "pad_land"
    ]
    assert bounds(item.paths) == pytest.approx(shape.bounds)

    start = d.pad("J1", "1").center
    d.trace("N", side, 0.15, [start, (start[0] + (1 if side == 1 else -1), start[1])])
    report = review_plan(d, checks=["routing"], routing_style="default")
    (exit_row,) = report["checks"]["routing_style"]["exits"]
    assert exit_row["xy"] == pytest.approx((760 * 0.0254, 320 * 0.0254))
    assert exit_row["heading_deg"] == pytest.approx(0 if side == 1 else 180)


def test_solid_fill_null_placeholder_in_native_readback():
    import json

    from coppertoys.copper import CopperBoard, CopperEvidenceError
    from test_stackup import source

    doc = source()
    stack = [
        dict(
            doc[i + 1][1],
            layerId=json.loads(doc[i][0]["id"])[1],
            layerType=doc[i][1]["layerType"],
        )
        for i in range(1, 15, 2)
    ]
    header = {"type": "FILL", "id": "f"}
    fill = {
        "refs": [None],
        "layerId": 16,
        "netName": "P",
        "fillStyle": "SOLID",
        "path": [["R", 40, -20, 50, 70, 0, 0]],
    }
    doc.append((header, fill))

    def bind(saved, live):
        design = Design({"pcb": doc[:-1] + [(header, saved)]})
        return CopperBoard.from_report(
            design,
            {
                "pcb": "pcb",
                "stackup": {"unit": "mil", "layers": stack},
                "components": [],
                "copper": [],
                "source": native.encode_documents({"pcb": doc[:-1] + [(header, live)]}),
            },
        )

    live = dict(fill, refs=None)
    assert bind(fill, live).evidence == "native"
    for changed in [
        dict(live, netName="Q"),
        dict(live, layerId=15),
        dict(live, width=1),
        dict(live, refs=["p"]),
        dict(live, path=[["R", 40, -20, 50, 71, 0, 0]]),
    ]:
        with pytest.raises(CopperEvidenceError, match="Runtime FILL mismatch"):
            bind(fill, changed)
    for refs in [["p"], ["p", None], [None, None]]:
        with pytest.raises(CopperEvidenceError, match="Runtime FILL mismatch"):
            bind(dict(fill, refs=refs), live)
