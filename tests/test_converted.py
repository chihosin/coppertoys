"""Converted folders, made entirely from small saved records."""

import json

import pytest
from coppertoys import Project
from coppertoys.design import Design
from coppertoys.eprj3 import Stream, compact
from coppertoys.library import Library
from coppertoys.pcb import PCB
from coppertoys.schematic import Schematic
from test_pcb import board, row
from test_schematic import attr, doc, fixture, line


def test_repeated_device_blocks_are_lossless_and_checked():
    device = doc("DEVICE", "d") + line("META", "m", title="frame")
    raw = (device + doc("SCH_PAGE", "s") + device).encode()
    stream = Stream.parse(raw)
    assert stream.encode() == raw
    assert len(stream.atoms) == 5
    assert len(stream.active["d"]) == 2
    for change in [
        device.replace("frame", "other"),
        device + attr("m", "extra", ""),
        doc("DEVICE", "d"),
    ]:
        with pytest.raises(ValueError, match="Duplicate|Conflicting"):
            Stream.parse(raw + change.encode())
    with pytest.raises(ValueError, match="Duplicate"):
        Stream.parse((doc("PCB", "p") * 2).encode())


def test_blob_sets_check_every_replica(tmp_path):
    path = fixture(tmp_path)

    def blobs(*keys):
        return doc("BLOB", "BLOB") + "".join(line("BLOB", k, content=k) for k in keys)

    for i, keys in enumerate(["a", "ab", "c", "bc"]):
        (tmp_path / f"asset{i}.esch2").write_text(blobs(*keys))
    project = Project.read(path)
    assert [
        a.body["content"] for a in Library(project).docs["BLOB"].of("BLOB")
    ] == list("abc")
    (tmp_path / "asset3.esch2").write_text(
        blobs("b").replace('"content":"b"', '"content":"z"')
    )
    with pytest.raises(ValueError, match="Conflicting definition BLOB"):
        Project.read(path)


def test_inherited_symbol_config_and_empty_relevance(tmp_path):
    path = fixture(tmp_path)
    root = tmp_path / "root.esch2"
    dev = doc("DEVICE", "D") + line("META", "m", attributes={"Symbol": "frame"})
    relevance = attr("frame", "Relevance", "")
    root.write_text(
        root.read_text()
        .replace(
            attr("frame", "Symbol", "frame").strip(),
            attr("frame", "Device", "D").strip(),
        )
        .replace(
            doc("SYMBOL", "block").strip(),
            relevance
            + relevance.replace("frame-Relevance", "other")
            + doc("SYMBOL", "block").strip(),
        )
        + dev
    )
    manifest = json.loads(path.read_text())
    manifest["config"] = line("UNIVERSAL", "UNIVERSAL", wireMultipleNet=True)
    path.write_text(compact(manifest))
    project = Project.read(path)
    assert Schematic(project).graph()["settings"]["wireMultipleNet"] is True
    assert project.users["frame"]
    root.write_text(root.read_text().replace('"value":""', '"value":"ambiguous"'))
    with pytest.raises(ValueError, match="Ambiguous attribute"):
        Schematic(Project.read(path)).graph()


def test_inherited_footprint_and_orphan_preview(tmp_path, monkeypatch):
    from coppertoys import native

    project = board(tmp_path / "seed")
    pcb = project.manifest.parent / "b.epcb2"
    text = pcb.read_text().replace(
        '"key":"Footprint","value":"F"', '"key":"Device","value":"D"'
    )
    text += doc("DEVICE", "D") + line("META", "m", attributes={"Footprint": "F"})
    pcb.write_text(text)
    project = Project.read(project.manifest)
    assert len(Design(project.streams["b.epcb2"].documents()).pads()) == 2
    assert project.users["F"] == [["P", "o", "U1"]]
    assert "Footprint" not in PCB(project).attrs["o"]
    more = (
        row("PAD_NET", ("o", "A", "old"), padNet="D+")
        + row("PAD_NET", ("o", "A", "older"), padNet="D-")
        + row("PAD_NET", ("gone", "B", "p"), padNet="")
    )
    pcb.write_text(
        text.replace(doc("DEVICE", "D").strip(), more + doc("DEVICE", "D").strip())
    )
    before = pcb.read_bytes()
    with pytest.raises(ValueError, match="Broken pad reference") as failure:
        Project.read(project.manifest)
    issues = failure.value.diagnostics["pad_references"]
    assert [i["reason"] for i in issues] == [
        "stale_same_net",
        "net_conflict",
        "missing_component",
    ]
    assert issues[0]["current"] == {"p1": "D+", "p2": "D+"}
    preview = native.preview_pad_references(project.manifest)
    assert preview["pad_references"] == issues
    part = {
        "PrimitiveId": "o",
        "Footprint": {"uuid": "F"},
        "Designator": "U1",
        "pads": [
            {"PrimitiveId": "o" + k, "PadNumber": "A", "Net": "D+"}
            for k in ("p1", "p2")
        ],
    }
    monkeypatch.setattr(
        native, "examine", lambda *a, **kw: {"pcb": "P", "components": [part]}
    )
    checked = native.preview_pad_references(project.manifest, client=object())[
        "pad_references"
    ]
    assert [i["native"] for i in checked] == [
        "matches_current",
        "matches_current",
        "absent_owner",
    ]
    assert checked[1]["preview"] == "manual_review"
    part["pads"][0]["Net"] = "D-"
    stale = native.preview_pad_references(project.manifest, client=object())[
        "pad_references"
    ]
    assert stale[0]["preview"] == "manual_review"
    assert pcb.read_bytes() == before


def geometry_doc():
    return [
        ({"type": "DOCHEAD"}, {"docType": "PCB", "uuid": "p"}),
        (
            {"type": "POLY", "id": "outline"},
            {"layerId": 11, "path": ["R", 0, 0, 1000, 500, 0, 0]},
        ),
    ]


def land(x, layer, net="", plated=False):
    return {
        "layerId": layer,
        "netName": net,
        "num": "",
        "centerX": x,
        "centerY": -100,
        "padAngle": 0,
        "relativeAngle": 0,
        "padOffsetX": 0,
        "padOffsetY": 0,
        "plated": plated,
        "specialPad": [],
        "defaultPad": {"padType": "ELLIPSE", "width": 60, "height": 60},
        "hole": {"holeType": "ROUND", "width": 40, "height": 40}
        if layer == 12
        else None,
        "topSolderExpansion": 2,
        "bottomSolderExpansion": 1,
        "topPasteExpansion": -1,
        "bottomPasteExpansion": 0,
    }


def test_standalone_copper_and_stitching():
    from coppertoys.copper import CopperBoard
    from coppertoys.stackup import Stackup, through_span

    doc = geometry_doc()
    for i, pad in enumerate([land(100, 1), land(200, 12, "GND", True), land(300, 12)]):
        doc.append(({"type": "PAD", "id": f"pad{i}"}, pad))
    via = {
        "netName": "GND",
        "centerX": 500,
        "centerY": -100,
        "viaDiameter": 26,
        "holeDiameter": 12,
        "ruleName": "",
        "viaType": "SUTURE",
    }
    doc.append(({"type": "VIA", "id": "stitch"}, via))
    doc.append(
        (
            {"type": "FILL", "id": "bridge"},
            {
                "layerId": 1,
                "netName": "GND",
                "path": [["R", 190, -95, 320, 10, 0, 0]],
                "width": 0,
                "fillStyle": "SOLID",
            },
        )
    )
    doc[4][1]["centerY"] = -300
    with pytest.raises(ValueError, match="Unverified via span stitch"):
        Design({"p": doc}).via_keepouts()
    for i, side in [(1, "TOP"), (2, "BOTTOM")]:
        doc.append(
            (
                {"type": "LAYER", "id": compact(["LAYER", i])},
                {"use": True, "layerType": side},
            )
        )
    design = Design({"p": doc})
    assert not design.via_keepouts()
    fid, pin, hole = design.pads()
    assert fid.layers == (1,) and fid.opening_on(1).area > fid.land(1).area
    assert pin.plated and pin.layers == (1, 2)
    assert not hole.plated and not hole.hole.is_empty
    stack = Stackup((1, 2), ("TOP", "BOTTOM"), (0.035, 0.035), (1.5,), "test")
    result = CopperBoard.from_design(design, [], stackup=stack)
    assert not result.audit()["disconnected"]
    assert {n for _, _, _, n, t in result.conductors() if t == "pad"} == {
        "pad0",
        "pad1",
    }
    for change in (
        {"viaType": "UNKNOWN"},
        {"ruleName": "blind"},
        {"isBlind": True},
        {"isBuried": True},
        {"startLayerId": 2},
    ):
        with pytest.raises(ValueError, match="span"):
            through_span(via | change, (1, 2), "bad")
    with pytest.raises(ValueError, match="span"):
        through_span(via, (1, 15, 16, 2), "bad")


@pytest.mark.parametrize("bottom", [True, False])
def test_footprint_origin_and_nc_annulus(bottom):
    import math

    from coppertoys.copper import CopperBoard
    from coppertoys.design import MIL

    doc = geometry_doc()
    doc += [
        (
            {"type": "COMPONENT", "id": "owner"},
            {"layerId": 2 if bottom else 1, "x": 300, "y": -200, "angle": 90},
        )
    ]
    for key, val in [("Footprint", "f"), ("Designator", "J1")]:
        doc.append(
            (
                {"type": "ATTR", "id": key},
                {"parentId": "owner", "key": key, "value": val},
            )
        )
    doc.append(
        (
            {"type": "PAD_NET", "id": compact(["PAD_NET", "owner", "1", "leg"])},
            {"padNet": ""},
        )
    )
    pad = land(1010, 12, plated=True) | {"centerY": 520, "num": "1"}
    pad["defaultPad"].update(width=1.5 / MIL, height=1.5 / MIL)
    pad["hole"].update(width=1 / MIL, height=1 / MIL)
    lib = [
        ({"type": "DOCHEAD"}, {"docType": "FOOTPRINT", "uuid": "f"}),
        ({"type": "CANVAS", "id": "CANVAS"}, {"originX": 1000, "originY": 500}),
        ({"type": "PAD", "id": "leg"}, pad),
    ]
    b = CopperBoard.from_design(Design({"p": doc, "f": lib}), [])
    assert b.pads[0].center == pytest.approx(
        ((320 if bottom else 280) * MIL, 190 * MIL)
    )
    assert [g.area for _, _, g, _, _ in b.conductors()] == pytest.approx(
        [math.pi * (0.75**2 - 0.5**2)] * 2, abs=0.0002
    )
    assert not b.audit()["shorts"]
    pad["defaultPad"].update(width=0.8 / MIL, height=0.8 / MIL)
    with pytest.raises(ValueError, match="No remaining copper.*J1.1"):
        CopperBoard.from_design(Design({"p": doc, "f": lib}), []).audit()


def test_inherited_footprint_requires_native_identity(monkeypatch):
    from coppertoys.copper import CopperBoard
    from coppertoys.native import encode_documents
    from coppertoys.stackup import Stackup

    pcb = geometry_doc()
    pcb.append(
        (
            {"type": "COMPONENT", "id": "o"},
            {"layerId": 1, "x": 100, "y": -100, "angle": 0},
        )
    )
    for k, v in (("Device", "d"), ("Designator", "J1")):
        pcb.append(({"type": "ATTR", "id": k}, {"parentId": "o", "key": k, "value": v}))
    docs = {
        "p": pcb,
        "d": [
            ({"type": "DOCHEAD"}, {"docType": "DEVICE", "uuid": "d"}),
            ({"type": "META", "id": "META"}, {"attributes": {"Footprint": "f"}}),
        ],
        "f": [({"type": "DOCHEAD"}, {"docType": "FOOTPRINT", "uuid": "f"})],
    }
    stack = Stackup((1, 2), ("TOP", "BOTTOM"), (0.035, 0.035), (1.5,), "test")
    monkeypatch.setattr(Stackup, "read", lambda *_: stack)
    design = Design(docs)
    board = CopperBoard.from_design(design, [], stackup=stack)
    part = {
        "PrimitiveId": "o",
        "Layer": 1,
        "X": 100,
        "Y": -100,
        "Rotation": 0,
        "Designator": "J1",
        "pads": [],
        "Footprint": {"uuid": "f"},
    }
    report = {
        "source": encode_documents({"p": pcb}),
        "pcb": "p",
        "components": [part],
        "copper": [],
        "stackup": {},
    }
    board.verify_readback(design, report)
    for value in (None, {"uuid": "other"}):
        part["Footprint"] = value
        with pytest.raises(ValueError, match="footprint mismatch J1"):
            board.verify_readback(design, report)


def flat(root, *, cross=True):
    from test_schematic import component, symbol, wire

    root.mkdir()
    manifest = root / "flat.eprj3"
    settings = {
        "netLabelCrossPageConnection": cross,
        "netFlagCrossLayerConnection": True,
    }
    manifest.write_text(
        compact(
            {
                "profile": {
                    "boards": {"b": {"uuid": "b", "title": "B"}},
                    "schematics": {"sch": {"uuid": "sch", "board": "b"}},
                    "sheets": {p: {"uuid": p, "schematic_uuid": "sch"} for p in "ab"},
                },
                "config": line("UNIVERSAL", "UNIVERSAL", **settings),
            }
        )
    )
    (root / "s.ecfg").write_text(doc("SCH", "sch"))
    for n in "ab":
        part = component(
            n, 20, "test", Designator=n.upper(), **{"Unique ID": n}
        ).replace('"rotation":0', '"rotation":180')
        page = doc("SCH_PAGE", n) + part
        if n == "a":
            page += component(
                "f", 20, "flag", Name="", **{"Global Net Name": "3V3"}
            ) + wire("stub", 20, 20, "")
        else:
            page += wire("power", 20, 50, "3V3")
        lib = symbol("test", 2, [("pin", 0)]).replace('"y":0', '"y":-100') + line(
            "CANVAS", "CANVAS", originX=0, originY=-100, yAxisDirection="up"
        )
        (root / (n + ".esch2")).write_text(
            page + lib + symbol("flag", 18, [("flag", 0)])
        )
    return manifest


@pytest.mark.parametrize("cross", [True, False])
def test_symbol_origin_flag_label_and_degenerate_wire(tmp_path, cross):
    path = flat(tmp_path / "a", cross=cross)
    graph = Schematic(Project.read(path)).graph()
    assert graph["diagnostics"] == []
    assert len(graph["groups"]) == (1 if cross else 2)
    assert all(pin["point"] == [20, 0] for g in graph["groups"] for pin in g["pins"])
    sheet = path.parent / "a.esch2"
    text = sheet.read_text()
    sheet.write_text(
        text.replace('"Global Net Name","value":"3V3"', '"Global Net Name","value":""')
    )
    assert "UNRESOLVED_FLAG" in {
        r["code"] for r in Schematic(Project.read(path)).graph()["diagnostics"]
    }
    sheet.write_text(
        text.replace('"startX":20', '"startX":40').replace('"endX":20', '"endX":40')
    )
    assert "ZERO_LENGTH_WIRE" in {
        r["code"] for r in Schematic(Project.read(path)).graph()["diagnostics"]
    }


def test_pin_on_flag_without_a_wire_is_an_overlap(tmp_path):
    from test_schematic import wire

    path = flat(tmp_path / "overlap")
    page = path.parent / "a.esch2"
    page.write_bytes(page.read_bytes().replace(wire("stub", 20, 20, "").encode(), b""))
    graph = Schematic(Project.read(path)).graph()
    assert "OVERLAPPIN" in {r["code"] for r in graph["diagnostics"]}


def test_short_only_licenses_alias_at_its_terminals(tmp_path):
    from test_schematic import component, symbol, wire

    path = flat(tmp_path / "short")
    sheet = path.parent / "b.esch2"
    extra = component("bridge", 50, "short") + wire("out", 60, 70, "VCC")
    text = sheet.read_text().replace(
        doc("SYMBOL", "test").strip(), extra + doc("SYMBOL", "test").strip()
    ) + symbol("short", 22, [("left", 0), ("right", 10)])
    sheet.write_text(text)
    graph = Schematic(Project.read(path)).graph()
    assert not graph["diagnostics"]
    assert graph["groups"][0]["names"] == ["3V3", "VCC"]
    sheet.write_text(
        text.replace(
            extra.splitlines()[0],
            extra.splitlines()[0]
            + "\n"
            + line("ATTR", "bad", parentId="out", key="NET", value="GND"),
        )
    )
    assert "CONFLICTING_LABELS" in {
        r["code"] for r in Schematic(Project.read(path)).graph()["diagnostics"]
    }


def test_config_migration_still_blocks_inspection(tmp_path, monkeypatch):
    from coppertoys import native

    path = flat(tmp_path / "old")
    baseline = Project.read(path)
    raw = path.read_text()

    def rewrite(client, manifest):
        manifest.write_text(json.dumps(json.loads(raw), indent=2))
        return {}

    monkeypatch.setattr(native, "examine", rewrite)
    with pytest.raises(ValueError, match="Project changed.*serialization"):
        native.examine_unchanged(None, baseline)
    path.write_text(raw)

    def migrate(client, manifest):
        data = json.loads(manifest.read_text())
        data["config"] = {"settings": {}, "defaultSheet": ""}
        data["default_sheet"] = ""
        manifest.write_text(compact(data))
        return {}

    monkeypatch.setattr(native, "examine", migrate)
    with pytest.raises(
        ValueError, match="Project changed during inspection.*config migration"
    ):
        native.examine_unchanged(None, baseline)
    (path.parent / "s.ecfg").write_text(
        doc("SCH", "sch") + line("META", "m", title="changed")
    )
    with pytest.raises(ValueError, match="s.ecfg") as failure:
        native.examine_unchanged(None, baseline)
    assert "config migration" not in str(failure.value)


def test_unsupported_copper_preserves_native_evidence_without_receipt(
    tmp_path, monkeypatch
):
    from coppertoys import EasyEDAError, EasyEDAProject, electrical, native

    p = EasyEDAProject.create("unsupported", tmp_path / "fixture")
    p.add_schematic(sheet_name="Main")
    p.add_pcb()
    files = p.write_project()
    with files.pcb_file.open("a") as f:
        f.write("\n" + row("TEARDROP", "drop", layerId=1, netName="GND"))
        f.write(row("STRING", "mark", layerId=2, text="test"))
        f.write(
            row(
                "FILL",
                "bridge",
                layerId=1,
                netName="GND",
                networkList=["other"],
                path=[["R", 0, 0, 5, 5, 0, 0]],
                fillStyle="SOLID",
            )
        )
    project = Project.read(files.project_file)
    pcb = project.board().pcb
    page = project.board().sheets[0].uuid
    report = {
        "drc": {"totalCount": 0},
        "sheets": {page: {"erc": [], "netlist": {"components": {}}}},
        "consistency": {page: {"ok": True}},
        "board": project.board().title,
        "pcb": pcb.uuid,
        "pcbNetlist": {"components": {}},
        "source": "placeholder",
        "stackup": {"layers": []},
        "copper": [],
        "components": [],
    }
    monkeypatch.setattr(native, "examine_unchanged", lambda *_: report)
    monkeypatch.setattr(
        electrical,
        "electrical",
        lambda *_: {"connection": {"differences": [["pcb", "pin nets"]]}},
    )
    from coppertoys.stackup import Stackup

    monkeypatch.setattr(
        Stackup,
        "read",
        lambda *_: Stackup((1, 2), ("TOP", "BOTTOM"), (0.035, 0.035), (1.5,), "native"),
    )
    out = tmp_path / "receipt.json"
    with pytest.raises(EasyEDAError) as failure:
        native.check_project(None, files.project_file, out)
    assert failure.value.code == "INCOMPLETE_DESIGN"
    info = failure.value.diagnostics
    assert info["stage"] == "geometry" and info["manufacturing"] == "blocked"
    assert info["native"]["erc_by_page"] == {page: []}
    assert info["native"]["drc"]["totalCount"] == 0
    assert info["connections"]["differences"]
    assert {g["id"] for g in info["geometry"]["gaps"]} == {"drop", "mark", "bridge"}
    assert not out.exists() and "report" not in info and "schema" not in info
    report["copper"] = None
    with pytest.raises(EasyEDAError) as failure:
        native.check_project(None, files.project_file, out)
    assert failure.value.diagnostics["native"]["pour_count"] is None
    assert not out.exists()


def test_plane_with_circle_and_rectangular_voids():
    import math

    from coppertoys.plane import plane_shape, planes

    item = {
        "id": "f",
        "layerId": 15,
        "width": 0,
        "netName": "GND",
        "path": [
            ["R", 0, 0, 200, 100, 0, 0],
            ["CIRCLE", 20, -20, 10],
            ["R", 50, -10, 30, 20, 0, 0],
        ],
    }
    data = {
        ("LAYER", '["LAYER",15]'): {"use": True, "layerType": "PLANE"},
        ("LAYER_FILL", '["LAYER_FILL",15]'): {"fill": [item]},
    }
    (region,) = planes(data)
    shape = plane_shape(region)
    assert len(shape.interiors) == 2
    assert shape.area == pytest.approx(
        (20000 - 600 - math.pi * 100) * 0.0254**2, abs=0.0001
    )
    item["networkList"] = ["foreign"]
    with pytest.raises(ValueError, match="plane region"):
        list(planes(data))
    del item["networkList"]
    item["path"] = [["UNKNOWN", 0, 0, 1, 2, 3]]
    with pytest.raises(ValueError) as error:
        list(planes(data))
    (gap,) = error.value.gaps
    assert (gap["kind"], gap["id"], gap["layer"]) == ("LAYER_FILL", "f", 15)


@pytest.mark.parametrize(
    "shape,outline",
    [
        (["R", 50, -45, 120, 30, 0, 0], 0.0),
        (["CIRCLE", 70, -90, 20], 0.2),
        ([10, -10, "L", 80, -10, 80, -50, 10, -50, 10, -10], 0.0),
    ],
)
def test_native_fill_boundary(shape, outline):
    from coppertoys.copper import CopperBoard
    from coppertoys.design import MIL
    from coppertoys.fab import FabView
    from coppertoys.geometry import plan_features

    fill = {
        "layerId": 1,
        "width": 0.2,
        "fillStyle": "SOLID",
        "netName": "N",
        "path": [shape],
    }
    doc = geometry_doc() + [({"type": "FILL", "id": "copper"}, fill)]
    design = Design({"p": doc})
    (feature,) = plan_features(design)
    board = CopperBoard.from_design(design, [])
    assert feature.geometry.equals(board.zones[0][2])
    records = {
        ("LAYER", compact(["LAYER", i])): {"layerType": name, "use": True}
        for i, name in [(1, "TOP"), (2, "BOTTOM"), (11, "OUTLINE")]
    }
    records["POLY", "outline"] = doc[1][1] | {"width": 1}
    records["FILL", "copper"] = fill
    layer = FabView.from_records(records, {}).layers["TOP"]
    assert layer[0].width == pytest.approx(outline * MIL)
    if outline:
        assert feature.geometry.bounds[0] == pytest.approx(
            (70 - 20 - outline / 2) * MIL
        )


def test_planning_respects_fixed_fill_layer_and_net():
    from coppertoys.planning._space import Space, ViaSpec

    doc = geometry_doc()
    doc.extend(
        [
            ({"type": "PAD", "id": "source"}, land(100, 1, "SIG")),
            ({"type": "PAD", "id": "return"}, land(900, 1, "GND")),
            (
                {"type": "FILL", "id": "shield"},
                {
                    "layerId": 1,
                    "netName": "GND",
                    "fillStyle": "SOLID",
                    "path": [["R", 400, -150, 200, 200, 0, 0]],
                    "width": 0,
                },
            ),
        ]
    )
    design = Design({"p": doc})
    signal = Space(design, "SIG", 0.15, 0.2, {})
    path = [(8, 6), (17, 6)]
    assert not signal.track(1, path, 0.2)
    assert signal.track(2, path, 0.2)
    assert not signal.via((12, 6), ViaSpec(0.6, 0.3))
    assert signal.via((8, 6), ViaSpec(0.6, 0.3))
    assert Space(design, "GND", 0.15, 0.2, {}).track(1, path, 0.2)


def test_stitch_needs_consistent_readings():
    from coppertoys.layout_render import hole_coverage
    from coppertoys.stackup import native_through
    from test_layout_holes import ViaCoverageTests

    snap = ViaCoverageTests().make_snapshot()
    rows = snap["sections"]["source_records"]["data"]
    rows.pop('["LAYER","hole-def"]')
    rows['["VIA","via"]']["viaType"] = "SUTURE"
    via = snap["sections"]["via_geometry"]["data"][0]
    via["type"] = 2
    assert hole_coverage(snap)["status"] != "complete"
    for i, kind in [(1, "TOP"), (2, "BOTTOM")]:
        rows[compact(["LAYER", compact(["LAYER", i])])] = {
            "layerType": kind,
            "use": True,
        }
    assert hole_coverage(snap)["status"] == "complete"
    via["type"] = 0
    assert hole_coverage(snap)["status"] != "complete"
    native = {"ViaType": 2, "DesignRuleBlindViaName": ""}
    dual = {"stackup": {"layers": [{"kind": "copper", "layerId": i} for i in [1, 2]]}}
    assert native_through(native, dual)
    assert not native_through(native, {})
    assert not native_through(native | {"DesignRuleBlindViaName": "blind"}, dual)


def test_orphan_line_remains_blocking(tmp_path):
    path = flat(tmp_path / "loose")
    sheet = path.parent / "b.esch2"
    text = sheet.read_text()
    sheet.write_text(
        text.replace(
            doc("SYMBOL", "test").strip(),
            line("LINE", "lost", lineGroup="missing") + doc("SYMBOL", "test").strip(),
        )
    )
    graph = Schematic(Project.read(path)).graph()
    (issue,) = graph["diagnostics"]
    assert issue["code"] == "ORPHAN_LINE" and issue["source"]["id"] == "lost"


@pytest.mark.parametrize("change", ["origin", "coincident", "flag", "short"])
def test_profile_rejects_changed_converted_connections(tmp_path, change):
    from coppertoys.profiles.equivalence import compare_circuit
    from test_schematic import component, symbol, wire

    before = flat(tmp_path / "before")
    after = flat(tmp_path / "after")
    if change == "short":
        extra = component("bridge", 50, "short") + wire("out", 60, 70, "VCC")
        for manifest in (before, after):
            sheet = manifest.parent / "b.esch2"
            sheet.write_text(
                sheet.read_text().replace(
                    doc("SYMBOL", "test").strip(), extra + doc("SYMBOL", "test").strip()
                )
                + symbol("short", 22, [("left", 0), ("right", 10)])
            )
        sheet.write_text(sheet.read_text().replace('"value":"VCC"', '"value":"VDD"'))
    else:
        sheet = after.parent / "a.esch2"
        src, dst = {
            "origin": (b'"originY":-100', b'"originY":-90'),
            "coincident": (wire("stub", 20, 20, "").encode(), b""),
            "flag": (b'"value":"3V3"', b'"value":""'),
        }[change]
        sheet.write_bytes(sheet.read_bytes().replace(src, dst, 1))
        if change == "origin":
            replica = after.parent / "b.esch2"
            replica.write_bytes(replica.read_bytes().replace(src, dst, 1))
    result = compare_circuit(before, after)
    assert result["status"] == "different"
    assert result["changes"][0]["file"] == sheet.name
    assert not Schematic(Project.read(before)).graph()["diagnostics"]
    if change == "short":
        assert any("terminals_after" in item for item in result["changes"])
    else:
        assert any(
            item.get("graph") and item["side"] == "after"
            for item in result["unresolved"]
        )
