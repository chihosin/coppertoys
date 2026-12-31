"""Read-only circuit previews and saved terminal checks on synthetic inputs."""

import json
from copy import deepcopy

import pytest
from coppertoys import Project
from coppertoys._desktop import EasyEDAError
from coppertoys.circuit import build_circuit, check_circuit, read_spec
from coppertoys.schematic import Schematic
from coppertoys.terminals import audit_terminals, resolve_terminals
from test_schematic import attr, component, doc, line, symbol, wire


def design():
    identity = {
        "lcsc": "C234",
        "device": "a" * 32,
        "symbol": "b" * 32,
        "footprint": "c" * 32,
    }
    library = dict(**identity, bounds=[-20, -15, 20, 15], pins=[], pads=[])
    pins = {}
    for i, (x, y, name, net) in enumerate(
        [
            (-30, 10, "A", "SIG"),
            (-30, -10, "A", "SIG"),
            (30, 10, "B", "RET"),
            (30, -10, "B", "RET"),
        ],
        1,
    ):
        n = str(i)
        pins[n] = {
            "name": name,
            "state": "connected",
            "net": net,
            "pad_ids": [n],
            "source": "Diagram A",
        }
        library["pins"].append(
            {
                "pinId": "p" + n,
                "pinNumber": n,
                "pinName": name,
                "x": x,
                "y": y,
                "side": "left" if x < 0 else "right",
            }
        )
        library["pads"].append({"padId": n, "padNumber": n})
    pins["1"]["pad_ids"].append("extra")
    library["pads"].extend(
        [
            {"padId": "extra", "padNumber": "1"},
            {"padId": "peg", "padNumber": ""},
            {"padId": "ep", "padNumber": "5"},
        ]
    )
    part = dict(
        **identity,
        ref="SW1",
        anchor=[100, 200],
        pins=pins,
        pad_only={
            "peg": {"number": "", "state": "mechanical", "source": "Drawing A"},
            "ep": {"number": "5", "state": "nc", "role": "exposed", "source": "Note 4"},
        },
        shorts=[
            {"pins": ["1", "2"], "source": "Pole A"},
            {"pins": ["3", "4"], "source": "Pole B"},
        ],
    )
    second = {**part, "ref": "SW2", "anchor": [300, 200]}
    return {"schema_version": 2, "components": [part, second]}, {
        "SW1": library,
        "SW2": library,
    }


@pytest.mark.parametrize(
    ("rotation", "expected", "side", "bounds"),
    [
        (0, [70, 210, 35, 210], "left", [80, 185, 120, 215]),
        (90, [90, 170, 90, 135], "bottom", [85, 180, 115, 220]),
        (180, [130, 190, 165, 190], "right", [80, 185, 120, 215]),
        (270, [110, 230, 110, 265], "top", [85, 180, 115, 220]),
    ],
)
def test_rotation_and_poles(rotation, expected, side, bounds):
    spec, libraries = design()
    spec["components"][0]["rotation"] = rotation
    original = deepcopy((spec, libraries))
    plan = resolve_terminals(spec, libraries)
    assert (spec, libraries) == original
    assert plan["status"] == "verified" and not plan["native_verified"]
    assert len(plan["wires"]) == 8
    assert plan["wires"][0] == {
        "ref": "SW1",
        "number": "1",
        "net": "SIG",
        "line": expected,
    }
    first, second = plan["components"]
    assert first["bounds"] == bounds
    assert first["pins"]["1"]["side"] == side
    assert first["pins"]["1"]["pad_ids"] == ["1", "extra"]
    assert first["pad_only"]["ep"]["net"] is None
    assert first["pad_only"]["peg"]["state"] == "mechanical"
    assert second["pins"]["1"]["x"] == 270


def test_same_pole_and_repeated_pads_do_not_create_an_external_peer():
    spec, libraries = design()
    spec["components"].pop()
    libraries.pop("SW2")
    plan = resolve_terminals(spec, libraries)
    assert plan["status"] == "unverified"
    assert {d["net"] for d in plan["diagnostics"] if d["code"] == "SINGLE_POLE"} == {
        "RET",
        "SIG",
    }
    spec["components"][0]["pins"]["2"]["net"] = "RET"
    with pytest.raises(EasyEDAError, match="SW1.*'1'.*SIG.*'2'.*RET.*Pole A") as exc:
        resolve_terminals(spec, libraries)
    assert exc.value.code == "INVALID_CIRCUIT_SPEC"


@pytest.mark.parametrize(
    "fault",
    [
        "wrong_name",
        "missing_pad",
        "extra_pin",
        "wrong_number",
        "duplicate_id",
        "identity",
        "wrong_angle",
        "uncovered",
        "exclusive",
        "unknown_pin",
        "source",
        "bad_side",
        "short_overlap",
    ],
)
def test_rejects_ambiguous_evidence(fault):
    spec, libraries = design()
    part = spec["components"][0]
    lib = libraries["SW1"]
    if fault == "wrong_name":
        lib["pins"][0]["pinName"] = "UNKNOWN"
    elif fault == "missing_pad":
        lib["pads"].pop()
    elif fault == "extra_pin":
        lib["pins"].append({"pinId": "p5", "pinNumber": "5"})
    elif fault == "wrong_number":
        lib["pads"][0]["padNumber"] = "2"
    elif fault == "duplicate_id":
        lib["pads"][0]["padId"] = "extra"
    elif fault == "identity":
        lib["footprint"] = "e" * 32
    elif fault == "wrong_angle":
        part["rotation"] = True
    elif fault == "uncovered":
        part["pins"]["1"]["pad_ids"].pop()
    elif fault == "exclusive":
        part["pad_only"]["ep"]["net"] = "GND"
    elif fault == "unknown_pin":
        part["shorts"][0]["pins"].append("9")
    elif fault == "source":
        part["pad_only"]["ep"]["source"] = ""
    elif fault == "bad_side":
        lib["pins"][3]["side"] = "diagonal"
    elif fault == "short_overlap":
        part["shorts"][1]["pins"].append("2")
    with pytest.raises(EasyEDAError) as exc:
        resolve_terminals(spec, libraries)
    assert exc.value.code == "INVALID_CIRCUIT_SPEC"


def test_unverified_cannot_disappear_or_create_a_wire():
    spec, libraries = design()
    part = spec["components"][0]
    row = part["pins"]["1"]
    row.pop("net")
    row["state"] = "unverified"
    part["pad_only"]["ep"]["state"] = "unverified"
    plan = resolve_terminals(spec, libraries)
    assert plan["status"] == "unverified"
    assert all(wire["number"] != "1" for wire in plan["wires"])
    assert {d["code"] for d in plan["diagnostics"]} == {
        "UNVERIFIED_PAD",
        "UNVERIFIED_PIN",
    }
    row["state"] = "nc"
    with pytest.raises(EasyEDAError, match="internal short"):
        resolve_terminals(spec, libraries)


def test_exposed_pad_requires_explicit_connection_to_a_symbol_net():
    spec, libraries = design()
    ep = spec["components"][0]["pad_only"]["ep"]
    ep.update(state="connected", net="EP_ONLY")
    plan = resolve_terminals(spec, libraries)
    assert plan["status"] == "unverified"
    assert plan["diagnostics"][0]["code"] == "NO_SYMBOL_NET"
    ep["net"] = "SIG"
    plan = resolve_terminals(spec, libraries)
    assert plan["status"] == "verified"
    assert plan["components"][0]["pad_only"]["ep"]["net"] == "SIG"
    assert len(plan["wires"]) == 8


def test_stubs_touching_nc_pins_block_verification():
    spec, libraries = design()
    spec["components"][1]["anchor"] = [195, 200]
    spec["components"][1]["pins"] = deepcopy(spec["components"][1]["pins"])
    for n in ("1", "2"):
        pin = spec["components"][1]["pins"][n]
        pin["state"] = "nc"
        pin.pop("net")
    plan = resolve_terminals(spec, libraries)
    assert plan["status"] == "unverified"
    assert {"code": "STUB_COLLISION", "pins": ["SW1.3", "SW2.1"]} in plan["diagnostics"]


def test_preview_only(tmp_path):
    spec, _ = design()
    path = tmp_path / "v2.json"
    path.write_text(json.dumps(spec))
    assert read_spec(path, allow_preview=True) == spec
    with pytest.raises(EasyEDAError, match="schema_version 1"):
        read_spec(path)
    for action in (build_circuit, check_circuit):
        with pytest.raises(EasyEDAError, match="schema_version 1"):
            action(None, "missing", spec=spec, target={})
    path.write_text(path.read_text().replace('"state":', '"state":"nc","state":', 1))
    with pytest.raises(EasyEDAError, match="Repeated JSON field"):
        read_spec(path, allow_preview=True)


def saved_case(root, fault):
    profile = {
        "boards": {"board": {"uuid": "board", "title": "Demo"}},
        "schematics": {"sch": {"uuid": "sch", "name": "Demo", "board": "board"}},
        "sheets": {"page": {"uuid": "page", "title": "Top", "schematic_uuid": "sch"}},
        "pcbs": {"pcb": {"uuid": "pcb", "board": "board"}},
    }
    path = root / "demo.eprj3"
    path.write_text(json.dumps({"profile": profile}))
    (root / "config.ecfg").write_text(doc("SCH", "sch"))
    page, pcb = doc("SCH_PAGE", "page"), doc("PCB", "pcb")
    identity = {
        "lcsc": "C99",
        "device": "d" * 32,
        "symbol": "e" * 32,
        "footprint": "f" * 32,
    }
    library = dict(
        **identity,
        pins=[
            {
                "pinId": "p1",
                "pinName": "A",
                "pinNumber": "1",
                "x": -20,
                "y": 0,
                "side": "left",
            },
            {
                "pinId": "p2",
                "pinName": "NC",
                "pinNumber": "2",
                "x": 20,
                "y": 0,
                "side": "right",
            },
        ],
        pads=[],
    )
    spec = {"schema_version": 2, "components": []}
    for ref, x in [("U1", 0), ("U2", 200)]:
        spec["components"].append(
            dict(
                **identity,
                ref=ref,
                anchor=[x, 0],
                pins={
                    "1": {
                        "name": "A",
                        "state": "connected",
                        "net": "SIG",
                        "source": "A",
                        "pad_ids": ["a", "b"],
                    },
                    "2": {"name": "NC", "state": "nc", "source": "B", "pad_ids": ["c"]},
                },
                pad_only={"peg": {"number": "", "state": "mechanical", "source": "A"}},
            )
        )
        page += component(ref, x, "sym", Designator=ref, **{"Unique ID": ref})
        page += wire(
            "w" + ref,
            x - 20,
            x - 55,
            "BAD" if fault == "wire" and ref == "U1" else "SIG",
        )
        if fault != "nc" or ref != "U1":
            page += attr(ref + "-p2", "NO_CONNECT", "yes")
        pcb += (
            line("COMPONENT", ref, attrs={"Unique ID": ref})
            + attr(ref, "Designator", ref)
            + attr(ref, "Footprint", "fp")
        )
    if fault == "owner":
        pcb += attr("U1", "Unique ID", "U2")
    if fault == "empty_owner":
        pcb += attr("U1", "Unique ID", "")
    if fault == "empty_body":
        pcb = pcb.replace('"Unique ID":"U1"', '"Unique ID":""', 1)
        pcb += attr("U1", "Unique ID", "U1")
    if fault == "schematic_owner":
        page = page.replace(
            '"rotation":0', '"rotation":0,"attrs":{"Unique ID":"U2"}', 1
        )
    if fault == "empty_schematic_owner":
        page = page.replace(
            '"rotation":0', '"rotation":0,"attrs":{"Unique ID":"U1"}', 1
        )
        page = page.replace(
            '"key":"Unique ID","value":"U1"', '"key":"Unique ID","value":""', 1
        )
    fp = doc("FOOTPRINT", "fp")
    for pad, n, net in [
        ("a", "1", "SIG"),
        ("b", "1", "SIG"),
        ("c", "2", ""),
        ("peg", "", ""),
    ]:
        library["pads"].append({"padId": pad, "padNumber": n})
        fp += line("PAD", pad, num=n)
        for ref in ("U1", "U2"):
            if fault == "missing" and ref == "U1" and pad == "peg":
                continue
            pcb += line(
                "PAD_NET",
                json.dumps(["PAD_NET", ref, n, pad]),
                padNet="BAD" if fault == "pad" and pad == "b" and ref == "U1" else net,
            )
    if fault == "rotation":
        page = page.replace('"rotation":0', '"rotation":180', 1)
    (root / "page.esch2").write_text(page + symbol("sym", 2, [("A", -20), ("NC", 20)]))
    (root / "board.epcb2").write_text(pcb + fp)
    return resolve_terminals(spec, {"U1": library, "U2": library}), Schematic(
        Project.read(path)
    )


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        (None, None),
        ("wire", "PIN_MISMATCH"),
        ("rotation", "PLACEMENT_MISMATCH"),
        ("schematic_owner", "SCHEMATIC_OWNER_MISMATCH"),
        ("empty_schematic_owner", "SCHEMATIC_OWNER_MISMATCH"),
        ("nc", "MISSING_WIRE"),
        ("pad", "PAD_MISMATCH"),
        ("missing", "PAD_MISMATCH"),
    ],
)
def test_saved_project(tmp_path, fault, expected):
    plan, schematic = saved_case(tmp_path, fault)
    report = audit_terminals(plan, schematic)
    assert report["baseline"] == schematic.project.digest
    assert not report["native_verified"]
    assert len(report["pads"]) == 8
    if expected:
        assert report["status"] == "unverified"
        assert expected in {row["code"] for row in report["diagnostics"]}
    else:
        assert report["status"] == "verified"
        assert not report["diagnostics"]
    if fault == "pad":
        issue = next(
            row for row in report["diagnostics"] if row["code"] == "PAD_MISMATCH"
        )
        assert issue["pad"] == "b" and issue["source"]["path"] == "board.epcb2"
    plan["wires"][0]["net"] = "CHANGED"
    with pytest.raises(ValueError, match="Changed terminal plan"):
        audit_terminals(plan, schematic)


@pytest.mark.parametrize("fault", ["owner", "empty_owner", "empty_body"])
def test_conflicting_pcb_owner_ids_cannot_verify_pads(tmp_path, fault):
    plan, schematic = saved_case(tmp_path, fault)
    report = audit_terminals(plan, schematic)
    assert report["status"] == "unverified"
    assert any(
        row["code"] == "PCB_OWNER_MISMATCH" and row["ref"] == "U1"
        for row in report["diagnostics"]
    )
    assert {row["ref"] for row in report["pads"]} == {"U2"}
