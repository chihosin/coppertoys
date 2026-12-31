"""Receipt-bound native replay with a plated slot and a selectively retained via land."""

import json
from hashlib import sha256
from zipfile import ZipFile

import pytest

pytest.importorskip("gerbonara")
pytest.importorskip("shapely")

from coppertoys import Project, delivery, inspection, native
from coppertoys.copper import CopperBoard

G1 = "Gerber_InnerLayer1.G1"
G2 = "Gerber_InnerLayer2.G2"
PTH = "Drill_PTH_Through.DRL"
VIA = "Drill_PTH_Through_Via.DRL"
LAYERS = (1, 19, 15, 2)


def _project(root, layers):
    root.mkdir()
    (root / "pcb").mkdir()
    path = root / "demo.eprj3"
    profile = {
        "boards": {"B": {"uuid": "B", "title": "Demo"}},
        "pcbs": {"P": {"uuid": "P", "board": "B"}},
        "schematics": {"S": {"uuid": "S", "board": "B"}},
        "sheets": {"A": {"uuid": "A", "schematic_uuid": "S"}},
    }
    path.write_text(json.dumps({"profile": profile}))
    docs = {
        uid: [({"type": "DOCHEAD"}, {"uuid": uid, "docType": kind})]
        for uid, kind in (
            ("P", "PCB"),
            ("F", "FOOTPRINT"),
            ("S", "SCH"),
            ("A", "SCH_PAGE"),
        )
    }
    pcb = docs["P"]
    stack = []
    for i, layer in enumerate(layers):
        if i:
            stack.append((360 + i, "SUBSTRATE"))
        stack.append((layer, {1: "TOP", 2: "BOTTOM"}.get(layer, "SIGNAL")))
    rows = []
    for i, (layer, kind) in enumerate(stack):
        dims = {"zIndex": i, "thickness": 10 if kind == "SUBSTRATE" else 1}
        rows.append(
            dict(
                dims,
                layerId=layer,
                layerType=kind,
                kind="dielectric" if kind == "SUBSTRATE" else "copper",
            )
        )
        pcb.append(
            ({"type": "LAYER_PHYS", "id": json.dumps(["LAYER_PHYS", layer])}, dims)
        )
    for layer, kind in [
        *reversed(stack),
        (5, "TOP_SOLDER_MASK"),
        (6, "BOT_SOLDER_MASK"),
        (11, "BOARD_OUTLINE"),
    ]:
        pcb.append(
            (
                {"type": "LAYER", "id": json.dumps(["LAYER", layer])},
                {"layerType": kind, "use": kind != "SUBSTRATE"},
            )
        )
    pcb.extend(
        [
            ({"type": "CANVAS", "id": "CANVAS"}, {"originX": 0, "originY": 0}),
            (
                {"type": "POLY", "id": "edge"},
                {"layerId": 11, "width": 1, "path": ["R", 0, 0, 400, 200, 0, 0]},
            ),
            (
                {"type": "COMPONENT", "id": "j"},
                {"layerId": 1, "x": 100, "y": -100, "angle": 0},
            ),
            ({"type": "PAD_NET", "id": '["PAD_NET","j","1","p"]'}, {"padNet": ""}),
            (
                {"type": "VIA", "id": "v"},
                {
                    "netName": "G",
                    "viaType": "NORMAL",
                    "centerX": 300,
                    "centerY": -100,
                    "viaDiameter": 26,
                    "holeDiameter": 12,
                    "unusedInnerLayers": list(layers[1:-2]),
                    "topSolderExpansion": 0,
                    "bottomSolderExpansion": 0,
                },
            ),
        ]
    )
    for k, v in (("Designator", "J1"), ("Footprint", "F"), ("Supplier Part", "C100")):
        pcb.append(({"type": "ATTR", "id": k}, {"parentId": "j", "key": k, "value": v}))
    docs["F"].extend(
        [
            ({"type": "META", "id": "META"}, {"title": "Jack"}),
            (
                {"type": "PAD", "id": "p"},
                {
                    "layerId": 12,
                    "centerX": 0,
                    "centerY": 0,
                    "padAngle": 0,
                    "relativeAngle": 0,
                    "padOffsetX": 0,
                    "padOffsetY": 0,
                    "num": "1",
                    "plated": True,
                    "specialPad": [],
                    "hole": {"holeType": "SLOT", "width": 40, "height": 20},
                    "defaultPad": {"padType": "ROUND", "width": 60, "height": 60},
                    "topSolderExpansion": 0,
                    "bottomSolderExpansion": 0,
                },
            ),
        ]
    )
    source = native.encode_documents(docs)
    (root / "pcb" / "p.epcb2").write_text(source)
    return Project.read(path), source, rows


def _members(layers):
    order = ",".join(map(str, (*layers, 5, 6, 11)))
    config = f"G04 Layer Configs: {order}*\n" if len(layers) > 2 else ""
    files = {}

    def film(name, ext, commands):
        files[f"Gerber_{name}.{ext}"] = f"""G04 Layer: {name}*
{config}%FSLAX46Y46*%
%MOMM*%
{commands}
M02*
""".encode()

    pad = "%ADD10C,1.524*%\nD10*\nX2540000Y-2540000D03*"
    via = "\n%ADD11C,0.6604*%\nD11*\nX7620000Y-2540000D03*"
    for name, ext in (
        ("TopLayer", "GTL"),
        ("BottomLayer", "GBL"),
        ("TopSolderMaskLayer", "GTS"),
        ("BottomSolderMaskLayer", "GBS"),
    ):
        film(name, ext, pad + via)
    if len(layers) == 4:
        film("InnerLayer1", "G1", pad)
        film("InnerLayer2", "G2", pad + via)
    film(
        "BoardOutlineLayer",
        "GKO",
        """%ADD10C,0.0254*%
D10*
X0Y0D02*
X10160000Y0D01*
X10160000Y-5080000D01*
X0Y-5080000D01*
X0Y0D01*""",
    )
    for role in ("PTH_Through", "PTH_Through_Via"):
        slot = "T02\nX2.286Y-2.54G85X2.794Y-2.54\n" if role == "PTH_Through" else ""
        files[f"Drill_{role}.DRL"] = f""";TYPE=PLATED
;Layer: {role}
M48
METRIC
T01C0.3048
T02C0.508
%
T01
X7.62Y-2.54
{slot}M30
""".encode()
    return files


def _bind(check, films):
    proof = json.loads(check.read_bytes())
    report = proof["report"]
    receipt = native.seal(
        {
            "schema": "native-films/2",
            "check_sha256": proof["sha256"],
            "project_sha256": report["project_sha256"],
            "target": {k: report[k] for k in ("project", "board", "pcb")},
            "files": {
                name: sha256((films / name).read_bytes()).hexdigest()
                for name in ("bom.csv", "placements.csv", "gerber.zip")
            },
        }
    )
    (films / "receipt.json").write_text(json.dumps(receipt))


def bundle(tmp_path, *, layers=LAYERS):
    project, source, rows = _project(tmp_path / "demo", layers)
    props = {
        "Designator": "J1",
        "Device": "D",
        "Footprint": "F",
        "Add into BOM": "yes",
        "Convert to PCB": "yes",
        "Supplier Part": "C100",
    }
    netlist = {"components": {"j": {"props": props, "pinInfoMap": {"1": {"net": ""}}}}}
    report = {
        "project": "test",
        "board": "Demo",
        "pcb": "P",
        "source": source,
        "project_sha256": project.digest,
        "design_sha256": native.design_digest(native.parse_documents(source)),
        "stackup": {"unit": "mil", "layers": rows},
        "copper": [],
        "drc": {
            "state": "passed",
            "failedItems": 0,
            "totalCount": 0,
            "violations": [],
            "groups": [{"count": 0}],
        },
        "components": [
            {
                "Designator": "J1",
                "PrimitiveId": "j",
                "UniqueId": "j",
                "Layer": 1,
                "X": 100,
                "Y": -100,
                "Rotation": 0,
                "Footprint": {"uuid": "F", "name": "Jack"},
                "pads": [
                    {
                        "PrimitiveId": "jp",
                        "PadNumber": "1",
                        "Layer": 12,
                        "X": 100,
                        "Y": -100,
                        "Net": "",
                    }
                ],
            }
        ],
        "pcbNetlist": netlist,
        "sheets": {"A": {"netlist": netlist, "erc": []}},
    }
    summary = {
        "status": "passed",
        "pcb_drc": 0,
        "erc_by_page": {"A": 0},
        "geometry": CopperBoard.from_project(project, evidence=report).audit(),
    }
    check = tmp_path / "check.json"
    check.write_text(
        json.dumps(
            native.seal(
                {
                    "schema": "native-check/2",
                    "report": report,
                    "summary": summary,
                    "files": project.files,
                }
            )
        )
    )
    films = tmp_path / "films"
    films.mkdir()
    (films / "bom.csv").write_text(
        "Designator,Quantity,Supplier Part,Footprint\nJ1,1,C100,Jack\n"
    )
    (films / "placements.csv").write_text(
        "Designator,Ref X,Ref Y,Rotation,Layer,Footprint,SMD,Mid X,Mid Y\nJ1,2.54mm,-2.54mm,0,T,Jack,No,2.54mm,-2.54mm\n"
    )
    _archive(check, films, _members(layers))
    return project, check, films


def _archive(check, films, members):
    with ZipFile(films / "gerber.zip", "w") as z:
        for name, raw in members.items():
            z.writestr(name, raw)
    _bind(check, films)


@pytest.mark.parametrize("layers", [(1, 2), LAYERS])
def test_selected_members(tmp_path, layers):
    project, check, films = bundle(tmp_path, layers=layers)
    options = {"allow_four_layer": True} if len(layers) == 4 else {}
    review, files = delivery.checked_artwork(
        project, check, films, dnp=(), mechanical=(), **options
    )
    expected = _members(layers)
    del expected[VIA]
    assert files == expected
    assert review["drills"]["plated"]["count"] == 2
    result = inspection.inspect_design(
        project.manifest, check, films, artwork=True, **options
    )
    assert result["status"] == "measured", result
    assert result["artwork_sha256"] == {
        n: sha256(data).hexdigest() for n, data in expected.items()
    }


def test_explicit_opt_in_and_cli(tmp_path, capsys):
    project, check, films = bundle(tmp_path)
    args = list(map(str, (project.manifest, check, films)))
    assert inspection.main([*args, "--artwork"]) == 1
    default = json.loads(capsys.readouterr().out)
    assert "artwork_sha256" not in default
    assert "allow_four_layer" not in default["requests"]
    assert inspection.main([*args, "--artwork", "--allow-four-layer"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["requests"]["allow_four_layer"] is True
    layers = result["films"]["layers"]
    assert list(layers) == ["top", "inner_19", "inner_15", "bottom"]
    assert layers["inner_19"]["areas"]["copper"] < layers["inner_15"]["areas"]["copper"]
    assert {G1, G2} <= result["artwork_sha256"].keys()
    with pytest.raises(SystemExit) as exc:
        inspection.main([*args, "--allow-four-layer"])
    assert exc.value.code == 2
    with pytest.raises(ValueError):
        inspection.inspect_design(project.manifest, check, films, allow_four_layer=True)
    with pytest.raises(ValueError):
        delivery.checked_artwork(
            project, check, films, dnp=(), mechanical=(), allow_four_layer="false"
        )


def _reject(project, check, films):
    result = inspection.inspect_design(
        project.manifest, check, films, artwork=True, allow_four_layer=True
    )
    assert result["status"] in {"failed", "incomplete"}, result
    assert "artwork_sha256" not in result
    return result


def test_retained_land_swap_with_intact_headers(tmp_path):
    project, check, films = bundle(tmp_path)
    members = _members(LAYERS)
    members[G1], members[G2] = (
        members[G2].replace(b"InnerLayer2", b"InnerLayer1"),
        members[G1].replace(b"InnerLayer1", b"InnerLayer2"),
    )
    _archive(check, films, members)
    result = _reject(project, check, films)
    conflicts = result["film_conflicts"]
    assert set(conflicts) == {"inner_19", "inner_15"}
    assert conflicts["inner_19"]["copper_extra_mm2"] > 0
    assert conflicts["inner_15"]["copper_missing_mm2"] > 0
    assert conflicts["inner_15"]["missing_vias"] == ["v"]


@pytest.mark.parametrize(
    "member,before,after",
    [
        (G1, b"InnerLayer1", b"InnerLayer2"),
        (G2, b"1,19,15,2", b"1,15,19,2"),
        (G2, b"1,19,15,2", b"1,19,16,15,2"),
        ("Gerber_TopLayer.GTL", b"1,19,15,2", b"1,15,19,2"),
        ("Gerber_BottomLayer.GBL", b"Layer Configs", b"Missing Configs"),
        (G1, b"%MOMM*%", b"%MOMM*%\n%TF.FileFunction,Copper,L3,Inr*%"),
        (G1, b"%MOMM*%", b"%MOMM*%\n%TF.FilePolarity,Negative*%"),
        pytest.param(
            G2,
            b"%MOMM*%",
            b"%MOMM*%\n%IPNEG*%",
            marks=pytest.mark.filterwarnings(
                "ignore:.*Deprecated IP:DeprecationWarning"
            ),
        ),
        (PTH, b"X2.794", b"X2.884"),
        (PTH, b";Layer: PTH_Through", b";Layer: PTH_Through\n;Layer: PTH_Blind"),
        (G1, b"D10*", b"D99*"),
        (G2, None, None),
        ("Gerber_BottomSolderMaskLayer.GBS", None, None),
        ("Gerber_InnerLayer3.G3", None, b"x"),
        ("unmapped.G12", None, b"x"),
        ("Drill_Blind.DRL", None, b"x"),
    ],
)
def test_rejects_member_or_geometry_with_valid_receipt(tmp_path, member, before, after):
    project, check, films = bundle(tmp_path)
    files = _members(LAYERS)
    if after is None:
        del files[member]
    elif before is None:
        files[member] = after
    else:
        assert before in files[member]
        files[member] = files[member].replace(before, after)
    _archive(check, films, files)
    result = _reject(project, check, films)
    assert "films" in result["diagnostics"]


def test_stale_receipt_and_unexpected_paste(tmp_path):
    project, check, films = bundle(tmp_path)
    with ZipFile(films / "gerber.zip", "a") as z:
        z.writestr(
            "Gerber_TopPasteMaskLayer.GTP",
            _members(LAYERS)[G1].replace(b"InnerLayer1", b"TopPasteMaskLayer"),
        )
    assert "Changed export" in _reject(project, check, films)["diagnostics"]["films"]
    _bind(check, films)
    assert "Unexpected film" in _reject(project, check, films)["diagnostics"]["films"]


def test_duplicate_member(tmp_path):
    project, check, films = bundle(tmp_path)
    with (
        ZipFile(films / "gerber.zip", "a") as z,
        pytest.warns(UserWarning, match="Duplicate"),
    ):
        z.writestr(G1, _members(LAYERS)[G1])
    _bind(check, films)
    assert "Duplicate" in _reject(project, check, films)["diagnostics"]["films"]


@pytest.mark.parametrize(
    "fault", ["plane", "missing", "tie", "blind", "unknown", "silk"]
)
def test_saved_and_native_stack_evidence(tmp_path, fault):
    project, check, films = bundle(tmp_path)
    proof = json.loads(check.read_bytes())
    del proof["sha256"]
    report = proof["report"]
    docs = native.parse_documents(report["source"])
    pcb = docs["P"]
    rows = report["stackup"]["layers"]
    if fault == "plane":
        rows[2]["layerType"] = "PLANE"
        next(
            r for h, r in pcb if h["type"] == "LAYER" and json.loads(h["id"])[1] == 19
        )["layerType"] = "PLANE"
    elif fault == "missing":
        pcb.remove(
            next(
                row
                for row in pcb
                if row[0]["type"] == "LAYER_PHYS" and row[1]["zIndex"] == 2
            )
        )
    elif fault == "tie":
        rows[4]["zIndex"] = rows[2]["zIndex"]
    elif fault == "silk":
        pcb.append(({"type": "STRING", "id": "label"}, {"layerId": 3, "text": "R1"}))
    else:
        via = next(r for h, r in pcb if h["type"] == "VIA")
        via.update({"endLayerId": 15} if fault == "blind" else {"viaType": "UNKNOWN"})
    source = native.encode_documents(docs)
    (project.manifest.parent / "pcb" / "p.epcb2").write_text(source)
    project = Project.read(project.manifest)
    proof["files"] = project.files
    report.update(
        source=source,
        project_sha256=project.digest,
        design_sha256=native.design_digest(docs),
    )
    check.write_text(json.dumps(native.seal(proof)))
    _bind(check, films)
    with pytest.raises(
        ValueError,
        match={
            "plane": "SIGNAL",
            "missing": "order",
            "tie": "stack",
            "silk": "silk font",
        }.get(fault, "span"),
    ):
        delivery.checked_artwork(
            project, check, films, dnp=(), mechanical=(), allow_four_layer=True
        )
    _reject(project, check, films)


@pytest.mark.filterwarnings("ignore:.*Deprecated IP:DeprecationWarning")
@pytest.mark.parametrize(
    "name,header",
    [
        (PTH, b"; #@! TF.FileFunction,Plated,1,2,Blind\n"),
        (PTH, b";TYPE=NON_PLATED\n"),
        (PTH, b"; #@! TF.FileFunction,NonPlated,1,4,NPTH\n"),
        (PTH, b"; #@! TF.FileFunction,Plated,1,2,PTH\n"),
        (VIA, b"; #@! TF.FileFunction,Plated,2,3,Buried\n"),
        ("Gerber_TopSolderMaskLayer.GTS", b"%TF.FileFunction,Copper,L2,Inr*%\n"),
        ("Gerber_TopSolderMaskLayer.GTS", b"%IPNEG*%\n"),
        ("Gerber_TopSolderMaskLayer.GTS", b"%TF.FilePolarity,Positive*%\n"),
        ("Gerber_BottomSolderMaskLayer.GBS", b"%TF.FileFunction,Soldermask,Top*%\n"),
        ("Gerber_BoardOutlineLayer.GKO", b"%TF.FilePolarity,Negative*%\n"),
    ],
)
def test_conflicting_drill_and_non_copper_headers(tmp_path, name, header):
    project, check, films = bundle(tmp_path)
    files = _members(LAYERS)
    files[name] = header + files[name]
    _archive(check, films, files)
    result = _reject(project, check, films)
    assert name in result["diagnostics"]["films"]


def test_matching_optional_file_attributes(tmp_path):
    project, check, films = bundle(tmp_path)
    files = _members(LAYERS)
    for name, header in (
        (PTH, b"; #@! TF.FileFunction,Plated,1,4,PTH,Mixed\n"),
        (VIA, b"; #@! TF.FileFunction,Plated,1,4,PTH\n"),
        (G1, b"%TF.FileFunction,Copper,L2,Inr,Signal*%\n%TF.FilePolarity,Positive*%\n"),
        (
            "Gerber_TopSolderMaskLayer.GTS",
            b"%TF.FileFunction,Soldermask,Top*%\n%TF.FilePolarity,Negative*%\n",
        ),
        ("Gerber_BoardOutlineLayer.GKO", b"%TF.FileFunction,Profile,NP*%\n"),
    ):
        files[name] = header + files[name]
    _archive(check, films, files)
    _, selected = delivery.checked_artwork(
        project, check, films, dnp=(), mechanical=(), allow_four_layer=True
    )
    del files[VIA]
    assert selected == files


BOTTOM_PASTE = "Gerber_BottomPasteMaskLayer.GBP"


def _bottom_bundle(tmp_path, *, omitted=False, covered=False):
    project, check, films = bundle(tmp_path)
    proof = json.loads(check.read_bytes())
    del proof["sha256"]
    report = proof["report"]
    docs = native.parse_documents(report["source"])
    docs["P"].append(
        (
            {"type": "LAYER", "id": '["LAYER",8]'},
            {"layerType": "BOT_PASTE_MASK", "use": True},
        )
    )
    base = docs["F"][-1][1]
    for local, x in (("a", 200), ("b", 100)):
        pad = dict(
            base,
            layerId=2,
            centerX=x,
            num="2",
            hole=None,
            bottomPasteExpansion=0,
            defaultPad={"padType": "RECT", "width": 40, "height": 40},
        )
        docs["F"].append(({"type": "PAD", "id": local}, pad))
        docs["P"].append(
            (
                {"type": "PAD_NET", "id": json.dumps(["PAD_NET", "j", "2", local])},
                {"padNet": "G"},
            )
        )
        report["components"][0]["pads"].append(
            {
                "PrimitiveId": "j" + local,
                "PadNumber": "2",
                "Layer": 2,
                "X": x + 100,
                "Y": -100,
                "Net": "G",
            }
        )
    if omitted:
        report["pcbNetlist"]["components"]["j"]["props"]["Add into BOM"] = "no"
        docs["G"] = [
            ({"type": "DOCHEAD"}, {"uuid": "G", "docType": "FOOTPRINT"}),
            ({"type": "META", "id": "META"}, {"title": "Test"}),
            ({"type": "PAD", "id": "r"}, dict(pad, centerX=0)),
        ]
        docs["P"].extend(
            [
                (
                    {"type": "COMPONENT", "id": "k"},
                    {"layerId": 1, "x": 150, "y": -50, "angle": 0},
                ),
                ({"type": "PAD_NET", "id": '["PAD_NET","k","2","r"]'}, {"padNet": "G"}),
            ]
        )
        props = {"Designator": "R1", "Footprint": "G", "Supplier Part": "C200"}
        for key, value in props.items():
            docs["P"].append(
                (
                    {"type": "ATTR", "id": "k" + key},
                    {"parentId": "k", "key": key, "value": value},
                )
            )
        report["components"].append(
            {
                "Designator": "R1",
                "PrimitiveId": "k",
                "Layer": 1,
                "X": 150,
                "Y": -50,
                "Rotation": 0,
                "Footprint": {"uuid": "G", "name": "Test"},
                "pads": [
                    {
                        "PrimitiveId": "kr",
                        "PadNumber": "2",
                        "Layer": 2,
                        "X": 150,
                        "Y": -50,
                        "Net": "G",
                    }
                ],
            }
        )
        report["pcbNetlist"]["components"]["k"] = {
            "props": {**props, "Add into BOM": "yes"}
        }
        (films / "bom.csv").write_text(
            "Designator,Quantity,Supplier Part,Footprint\nR1,1,C200,Test\n"
        )
        with (films / "placements.csv").open("a") as f:
            f.write("R1,3.81mm,-1.27mm,0,T,Test,Yes,3.81mm,-1.27mm\n")
    source = native.encode_documents(docs)
    (project.manifest.parent / "pcb" / "p.epcb2").write_text(source)
    project = Project.read(project.manifest)
    proof["files"] = project.files
    report.update(
        source=source,
        project_sha256=project.digest,
        design_sha256=native.design_digest(docs),
    )
    proof["summary"]["geometry"] = CopperBoard.from_project(
        project, evidence=report
    ).audit()
    check.write_text(json.dumps(native.seal(proof)))
    members = _members(LAYERS)
    if covered:
        mask = "Gerber_BottomSolderMaskLayer.GBS"
        members[mask] = members[mask].split(b"%ADD11")[0] + b"M02*\n"
    commands = b"%ADD12R,1.016X1.016*%\nD12*\nX7620000Y-2540000D03*\nX5080000Y-2540000D03*\nM02*\n"
    if omitted:
        commands = commands.replace(b"M02*", b"X3810000Y-1270000D03*\nM02*")
    copper = "Gerber_BottomLayer.GBL"
    members[copper] = members[copper].replace(b"M02*\n", commands)
    members[BOTTOM_PASTE] = (
        members[copper]
        .split(b"%ADD10")[0]
        .replace(b"BottomLayer", b"BottomPasteMaskLayer")
        + commands
    )
    _archive(check, films, members)
    return project, check, films, members


@pytest.mark.parametrize("covered", [False, True])
def test_paste_drills_on_bottom_with_duplicate_pin_and_plated_subset(tmp_path, covered):
    project, check, films, _ = _bottom_bundle(tmp_path, covered=covered)
    args = project.manifest, check, films
    plain = delivery.review(*args)
    assert "paste_drills" not in plain["layers"]["bottom"]
    result = delivery.review(*args, paste_drills=True)
    layers = result["layers"]
    assert "paste_drills" not in layers["inner_19"]
    assert layers["top"]["paste_drills"]["status"] == "incomplete"
    bottom = layers["bottom"]
    measured = bottom["paste_drills"]
    assert measured["status"] == "review"
    assert measured["eligible"] == measured["checked"] == measured["affected"] == 1
    assert measured["lands"]["J1.2#a"]["affected"] == ["v"]
    assert measured["lands"]["J1.2#b"]["affected"] == []
    assert measured["excluded"][0]["objects"] == ["J1/p"]
    assert measured["evidence"]["member"] == BOTTOM_PASTE
    assert (
        measured["evidence"]["gerber_sha256"]
        == sha256((films / "gerber.zip").read_bytes()).hexdigest()
    )
    (row,) = measured["advisory"]
    assert row["objects"] == ["J1.2#a", "v"]
    assert row["ends"] == ((7.62, 2.54),)
    assert row["operation"] == VIA + ":1"
    assert row["treatment"] == "unknown"
    assert row["relation"] == "positive_area"
    assert bottom["stencil"]["missing"] == []
    delivery.require_clean_layers({"bottom": bottom})


def test_missing_or_unregistered_paste_keeps_stencil_and_avoids_false_clear(tmp_path):
    project, check, films, members = _bottom_bundle(tmp_path)
    args = project.manifest, check, films
    members[BOTTOM_PASTE] = members[BOTTOM_PASTE].replace(b"7620000", b"2000000")
    for missing in (False, True):
        if missing:
            del members[BOTTOM_PASTE]
        _archive(check, films, members)
        bottom = delivery.review(*args, paste_drills=True)["layers"]["bottom"]
        assert "J1.2#a" in bottom["stencil"]["missing"]
        result = bottom["paste_drills"]
        assert result["status"] == "incomplete"
        assert result["affected"] is None
        assert result["checked"] == 0
        assert result["unresolved"]
        with pytest.raises(delivery.ArtworkConflict):
            delivery.require_clean_layers({"bottom": bottom})
    with pytest.raises(KeyError):
        delivery.review(*args)


@pytest.mark.parametrize("fit", ["dnp", "manual"])
def test_paste_drills_preserves_variant_discrepancies(tmp_path, fit):
    project, check, films, members = _bottom_bundle(tmp_path, omitted=True)
    args = project.manifest, check, films
    choices = {"dnp" if fit == "dnp" else "mechanical": ["J1"]}
    variant = {"name": "batch", "parts": {"J1": {"fit": fit}, "R1": {"fit": "smt"}}}
    report = delivery.review(*args, **choices, variant=variant, paste_drills=True)
    bottom = report["layers"]["bottom"]
    assert bottom["stencil"]["unexpected"] == ["J1.2#a", "J1.2#b"]
    declared = delivery.review(*args, **choices, paste_drills=True)["layers"]["bottom"]
    assert declared["stencil"] == bottom["stencil"]
    assert declared["paste_drills"]["lands"] == bottom["paste_drills"]["lands"]
    assert bottom["paste_drills"]["evidence"]["variant_sha256"]
    assert bottom["paste_drills"]["lands"]["J1.2#a"]["omitted"]
    assert bottom["paste_drills"]["affected"] == 1
    with pytest.raises(delivery.ArtworkConflict):
        delivery.require_clean_layers({"bottom": bottom})
    members[BOTTOM_PASTE] = members[BOTTOM_PASTE].replace(
        b"X7620000Y-2540000D03*\nX5080000Y-2540000D03*\n", b""
    )
    _archive(check, films, members)
    bottom = delivery.review(*args, **choices, variant=variant, paste_drills=True)[
        "layers"
    ]["bottom"]
    assert bottom["stencil"]["unexpected"] == []
    assert bottom["paste_drills"]["affected"] == 0
    assert bottom["paste_drills"]["treatment"] == "unknown"
    variant["parts"]["J1"]["fit"] = "manual" if fit == "dnp" else "dnp"
    with pytest.raises(ValueError):
        delivery.review(*args, **choices, variant=variant, paste_drills=True)


def test_paste_drills_rejects_unbound_or_conflicting_operations(tmp_path):
    project, check, films = bundle(tmp_path)
    args = project.manifest, check, films
    with ZipFile(films / "gerber.zip", "a") as z:
        z.writestr("Drill_Blind.DRL", b"")
    with pytest.raises(ValueError, match="Changed export"):
        delivery.review(*args, paste_drills=True)
    _bind(check, films)
    with pytest.raises(ValueError, match="Unsupported drill"):
        delivery.review(*args, paste_drills=True)
    members = _members(LAYERS)
    members[VIA] = members[VIA].replace(b"X7.62", b"X7.621")
    _archive(check, films, members)
    with pytest.raises(ValueError, match="Conflicting via subset"):
        delivery.review(*args, paste_drills=True)
    members[VIA] = b"; #@! TF.FileFunction,Plated,1,2,Blind\n" + members[VIA]
    _archive(check, films, members)
    from coppertoys import EasyEDAError

    with pytest.raises(EasyEDAError, match="span"):
        delivery.review(*args, paste_drills=True)


def test_paste_with_reflection_metadata(tmp_path):
    from coppertoys import EasyEDAError

    unchanged = b"G04 Scale: 100 percent, Rotated: No, Reflected: No*\n"
    reflected = b"G04 Scale: 100 percent, Rotated: No, Reflected: Yes*\n"
    p, c, f, members = _bottom_bundle(tmp_path)
    original = members[BOTTOM_PASTE]
    for header in (reflected, unchanged * 2):
        members[BOTTOM_PASTE] = header + original
        _archive(c, f, members)
        with pytest.raises(EasyEDAError, match="transform"):
            delivery.review(p.manifest, c, f, paste_drills=True)


def test_print_example_can_express_a_mechanical_exclusion(tmp_path):
    from pathlib import Path
    from runpy import run_path

    p, c, f, _ = _bottom_bundle(tmp_path, omitted=True)
    variant = {
        "name": "batch",
        "parts": {"J1": {"fit": "manual"}, "R1": {"fit": "smt"}},
    }
    example = Path(__file__).parents[1] / "examples/pcb_inspection.py"
    helper = run_path(str(example))["inspect_prints"]
    for options in ({"mechanical": ["J1"]}, {}):
        _, result = helper(p.manifest, c, f, variant, [], {}, **options)
        assert result["variant"]["groups"]["mechanical"] == ["J1"]
    variant["parts"]["R1"]["fit"] = "manual"
    _, result = helper(p.manifest, c, f, variant, [], {})
    assert result["variant"]["groups"]["manual"] == ["R1"]
    with pytest.raises(ValueError, match="BOM exclusions"):
        helper(p.manifest, c, f, variant, [], {}, mechanical=[])


def test_aperture_scaling_cannot_hide_paste_over_a_via(tmp_path):
    from coppertoys import EasyEDAError

    project, check, films, members = _bottom_bundle(tmp_path, omitted=True)
    args = project.manifest, check, films
    members[BOTTOM_PASTE] = members[BOTTOM_PASTE].replace(
        b"X7620000Y-2540000D03*\nX5080000Y-2540000D03*\n", b""
    )
    _archive(check, films, members)
    clean = delivery.review(*args, dnp=["J1"], paste_drills=True)
    assert clean["layers"]["bottom"]["paste_drills"]["affected"] == 0
    members[BOTTOM_PASTE] = members[BOTTOM_PASTE].replace(b"D12*", b"%LS10*%\nD12*")
    _archive(check, films, members)
    with pytest.raises(EasyEDAError, match="transform"):
        delivery.review(*args, dnp=["J1"], paste_drills=True)
