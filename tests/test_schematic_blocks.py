"""Check schematic previews through placed terminals and visible drawing items."""

import json
from copy import deepcopy
from xml.etree import ElementTree

import pytest
from coppertoys.schematic_blocks import audit_blocks, layout_blocks, render_blocks_svg
from coppertoys.terminals import resolve_terminals
from test_terminals import design


def part(ref, left, right, *, vertical=False):
    pins = {}
    for n, net, sign in (("1", left, -1), ("2", right, 1)):
        x = 30 * sign
        pins[n] = {
            "x": 0 if vertical else x,
            "y": x if vertical else 0,
            "side": (("bottom", "top") if vertical else ("left", "right"))[sign > 0],
            "name": n,
            "net": net,
            "state": "connected",
            "pad_ids": [f"p{n}"],
        }
    return {
        "ref": ref,
        "value": "10k",
        "anchor": [0, 0],
        "rotation": 90 if vertical else 0,
        "bounds": [-10, -20, 10, 20] if vertical else [-20, -10, 20, 10],
        "pins": pins,
    }


def resolved(*parts):
    return {"status": "verified", "components": list(parts)}


@pytest.mark.parametrize("vertical", [False, True])
def test_direct_chain_preserves_terminals_and_rotation_after_translation(vertical):
    data = resolved(
        part("R1", "V", "A", vertical=vertical),
        part("R2", "A", "B", vertical=vertical),
        part("R3", "B", "V", vertical=vertical),
    )
    original = deepcopy(data)
    plan = layout_blocks(data, net_roles={"V": "supply"})
    assert data == original
    assert plan == layout_blocks(data, net_roles={"V": "supply"})
    assert plan["status"] == "preview"
    assert audit_blocks(json.loads(json.dumps(plan))) == []
    parts = {p["ref"]: p for p in plan["components"]}
    for source in original["components"]:
        placed = parts[source["ref"]]
        assert source["rotation"] == placed["rotation"]
        for number, pin in source["pins"].items():
            out = placed["pins"][number]
            x, y = placed["anchor"]
            assert out == {
                **pin,
                "x": pytest.approx(pin["x"] + x),
                "y": pytest.approx(pin["y"] + y),
            }
    wires = [i for i in plan["items"] if i["kind"] == "direct"]
    assert {i["net"] for i in wires} == {"A", "B"}
    for line in wires:
        src = parts[line["ref"]]["pins"][line["number"]]
        ref, n = line["to"]
        dst = parts[ref]["pins"][n]
        assert line["bounds"] == pytest.approx([src["x"], src["y"], dst["x"], dst["y"]])
        assert line["net"] == src["net"] == dst["net"]


def test_shared_ports_real_extents_and_explicit_power_roles():
    net = "OUTPUT_" * 10
    data = resolved(
        part("U1", "GND", net),
        part("J1", net, "RETURN", vertical=True),
        part("J2", net, "GND"),
    )
    data["components"][0]["value"] = "F<&>" * 20
    groups = {"U1": "Source & sink", "J1": "Output", "J2": "Output"}
    plan = layout_blocks(data, groups=groups, net_roles={"RETURN": "ground"})
    assert plan["status"] == "preview"
    assert [b["name"] for b in plan["blocks"]] == ["Source & sink", "Output"]
    labels = [i for i in plan["items"] if i["kind"] == "port"]
    assert sorted(i["net"] for i in labels) == ["GND", "GND", net, net, net]
    assert [i["net"] for i in plan["items"] if i["kind"] == "ground"] == ["RETURN"]
    for item in plan["items"]:
        if "ref" not in item:
            continue
        frame = next(b for b in plan["blocks"] if item["ref"] in b["refs"])
        a, b, c, d = frame["bounds"]
        x, y, u, v = item["bounds"]
        assert a < x <= u < c and b < y <= v < d
    svg = render_blocks_svg(plan)
    text = "".join(ElementTree.fromstring(svg).itertext())
    assert "Source & sink" in text and "F<&>" * 20 in text and text.count(net) == 3
    assert "rotate(-90)" in svg


def test_no_cross_block_wire_or_overlapping_direct_route():
    data = resolved(part("R1", "GND", "A"), part("R2", "A", "GND"))
    plan = layout_blocks(data, groups={"R2": "Different"})
    assert [i["net"] for i in plan["items"] if i["kind"] == "port"].count("A") == 2
    for p in data["components"]:
        p["value"] = "LONG VALUE " * 6
    plan = layout_blocks(data)
    assert plan["status"] == "preview"
    assert not any(i["kind"] == "direct" for i in plan["items"])


def test_unresolved_geometry_and_nc_never_create_wires():
    source = part("R1", "V", "GND")
    source["bounds"] = None
    source["pins"]["1"].update(state="nc", net=None)
    source["pins"]["2"].update(state="unverified", net=None)
    plan = layout_blocks({"components": [source], "status": "unverified"})
    assert plan["status"] == "unverified"
    assert {i["kind"] for i in plan["items"]} == {
        "reference",
        "nc",
        "unverified",
        "heading",
    }
    assert any(i.get("number") == "2" for i in plan["unresolved"])
    assert any(i.get("reason") == "missing symbol bounds" for i in plan["unresolved"])
    assert "Unverified" in render_blocks_svg(plan)


def test_collision_includes_wire_crossings_and_text_but_excludes_intended_contacts():
    data = resolved(part("R1", "A", "B"))
    source = data["components"][0]
    source["pins"]["3"] = {**source["pins"]["2"], "net": "C", "y": 3}
    plan = layout_blocks(data)
    assert plan["status"] == "unverified"
    clashes = {
        tuple(sorted(plan["items"][i]["kind"] for i in c["items"]))
        for c in plan["collisions"]
    }
    assert clashes == {("port", "port"), ("port", "stub")}
    plan["items"] = [
        {"kind": "stub", "ref": "J1", "number": "1", "bounds": [0, 0, 10, 0]},
        {"kind": "stub", "ref": "J2", "number": "1", "bounds": [5, -1, 5, 1]},
    ]
    assert audit_blocks(plan) == [{"items": [0, 1], "refs": ["J1", "J2"]}]
    plan["items"][1]["bounds"] = [12, -1, 12, 1]
    assert not audit_blocks(plan)


def test_reject_ambiguous_identity_and_invalid_evidence():
    p = part("R1", "V", "G")
    with pytest.raises(ValueError):
        layout_blocks(resolved(p, p))
    with pytest.raises(ValueError):
        layout_blocks(resolved(p), net_roles={"Z": "supply"})
    with pytest.raises(ValueError):
        layout_blocks(resolved(p), groups={"R2": "Unknown"})
    with pytest.raises(ValueError):
        layout_blocks(resolved({**p, "bounds": [0, 0, 1, float("nan")]}))


def test_source_collision_is_rechecked_after_placement_but_unverified_pads_remain():
    data = resolved(part("R1", "VCC", "SIGNAL"), part("R2", "SIGNAL", "VCC"))
    data.update(
        status="unverified",
        diagnostics=[{"code": "STUB_COLLISION", "pins": ["R1.1", "R2.1"]}],
    )
    plan = layout_blocks(data, net_roles={"VCC": "supply"})
    assert plan["status"] == "preview"
    assert plan["source_diagnostics"] == data["diagnostics"]
    assert [i["net"] for i in plan["items"] if i["kind"] == "direct"] == ["SIGNAL"]
    data["diagnostics"].append(
        {"code": "UNVERIFIED_PAD", "pad": "thermal", "ref": "R1"}
    )
    plan = layout_blocks(data)
    assert plan["status"] == "unverified"
    assert plan["unresolved"] == data["diagnostics"][1:]
    assert not any(i["kind"] == "direct" for i in plan["items"])
    with pytest.raises(ValueError):
        layout_blocks({**data, "binding_sha256": "invalid"})


def test_missing_pin_geometry_and_invalid_facing_pin_remain_unverified():
    data = resolved(part("R1", "V", "GND"))
    pins = data["components"][0]["pins"]
    pins["1"].pop("side")
    pins["2"]["x"] = 8
    plan = layout_blocks(data)
    assert plan["status"] == "unverified"
    assert {d["number"] for d in plan["unresolved"]} == {"1", "2"}
    assert any(
        {plan["items"][i]["kind"] for i in c["items"]} == {"body", "stub"}
        for c in plan["collisions"]
    )


def test_packing_cannot_separate_coincident_signal_and_nc_on_one_symbol():
    spec, libraries = design()
    for component in spec["components"]:
        component.pop("shorts")
        pin = component["pins"]["2"]
        pin.update(state="nc")
        pin.pop("net", None)
    pins = libraries["SW1"]["pins"]
    pins[0].update(x=-20, y=15)
    pins[1].update(x=-20, y=15, side="top")

    plan = layout_blocks(resolve_terminals(spec, libraries))
    assert plan["status"] == "unverified"
    assert plan["unresolved"] == [
        {"code": "STUB_COLLISION", "pins": ["SW1.1", "SW1.2"]},
        {"code": "STUB_COLLISION", "pins": ["SW2.1", "SW2.2"]},
    ]
    assert "Unverified" in render_blocks_svg(plan)
