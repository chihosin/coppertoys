"""End-to-end signal checks on saved synthetic boards."""

import json
from copy import deepcopy

import pytest
from coppertoys import Project
from coppertoys.signal_chains import measure_signal_chains
from test_circuit_requirements import circuit, pair, stack, track, via
from test_schematic import attr, component, doc, line, wire


def chain(**changes):
    return {
        "id": "data",
        "source": "Pin table A",
        "strength": "required",
        "kind": "differential",
        "sections": [
            {"roles": pair()["roles"], "nets": {"positive": "P", "negative": "N"}}
        ],
        **changes,
    }


def single(net="P", **changes):
    pin = "1" if net == "P" else "2"
    return chain(
        id=net,
        kind="path",
        sections=[
            {"roles": {"start": f"U1.{pin}", "end": f"C1.{pin}"}, "nets": {"path": net}}
        ],
        **changes,
    )


def measure(manifest, *chains, **options):
    result = measure_signal_chains(Project.read(manifest), chains, **options)
    return json.loads(json.dumps(result, allow_nan=False))


def series(tmp_path, *, branch=False):
    manifest = circuit(tmp_path / "board", stack())
    pcb_file = manifest.parent / "board.epcb2"
    page_file = manifest.parent / "page.esch2"
    pcb, rest = pcb_file.read_text().split('{"type":"COMPONENT","id":"cap"}')
    footprint = doc("FOOTPRINT", "fp").strip()
    symbol = doc("SYMBOL", "part").strip()
    page, schematic = page_file.read_text().split('{"type":"COMPONENT","id":"cap"}')

    def attach(ref, sx, x, y, fp, nets):
        nonlocal page, pcb
        page += component(ref, sx, "part", Designator=ref, **{"Unique ID": ref})
        pcb += line(
            "COMPONENT", ref, layerId=1, angle=0, x=x, y=y, attrs={"Unique ID": ref}
        )
        pcb += attr(ref, "Designator", ref) + attr(ref, "Footprint", fp)
        for i, net in enumerate(nets):
            page += wire(ref + net, sx + i * 20, sx + i * 20 + 5, net)
            local = "PN"[i] if fp == "fp" else str(i + 1)
            pcb += line(
                "PAD_NET", f'["PAD_NET","{ref}","{i + 1}","{local}"]', padNet=net
            )

    attach("R1", 100, 70, 0, "res", ["P", "P2"])
    attach("R2", 200, 70, -40, "res", ["N", "N2"])
    attach("U2", 300, 160, 0, "fp", ["P2", "N2"])
    if branch:
        attach("TP", 400, 120, -80, "fp", ["P", "N"])
    for net, x, y, dy in [
        ("P", 0, 0, 20),
        ("N", 0, -40, 0),
        ("P2", 90, 0, 0),
        ("N2", 90, -40, -20),
    ]:
        pcb += line(
            "NET",
            f'["NET","{net}"]',
            differentialName="out" if x else "in",
            isPositiveNet=net[0] == "P",
        )
        pcb += track(net + "a", net, x, y, x + 35, y + dy) + track(
            net + "b", net, x + 70, y, x + 35, y + dy
        )
    pcb += stack() + doc("FOOTPRINT", "res") + line("META", "META", title="resistor")
    for i in range(2):
        pcb += line(
            "PAD",
            str(i + 1),
            num=str(i + 1),
            centerX=i * 20,
            centerY=0,
            layerId=1,
            plated=True,
            padAngle=0,
            hole=None,
            specialPad=[],
            defaultPad={"padType": "RECT", "width": 10, "height": 10},
        )
    pcb_file.write_text(pcb + rest[rest.index(footprint) :])
    page_file.write_text(page + schematic[schematic.index(symbol) :])
    req = chain(limits={"section_skew_mm": 0.1, "total_skew_mm": 0.01})
    req["sections"][0]["roles"].update(positive_end="R1.1", negative_end="R2.1")
    req["sections"].append(
        {
            "roles": {
                "positive_start": "R1.2",
                "negative_start": "R2.2",
                "positive_end": "U2.1",
                "negative_end": "U2.2",
            },
            "nets": {"positive": "P2", "negative": "N2"},
            "through": {"positive": "R1", "negative": "R2"},
        }
    )
    return manifest, req


def test_series_cancellation_preserves_each_miss(tmp_path):
    manifest, req = series(tmp_path)
    report = measure(manifest, req)
    assert report["status"] == "failed", report["evaluated"][0].get("reason")
    row = report["failed"][0]
    assert row["total_skew_mm"] == pytest.approx(0)
    expected = (2 * (35**2 + 20**2) ** 0.5 - 70) * 0.0254
    assert [s["signed_skew_mm"] for s in row["sections"]] == pytest.approx(
        [expected, -expected]
    )
    assert [s["running_skew_mm"] for s in row["sections"]] == pytest.approx(
        [expected, 0]
    )
    assert [v["section"] for v in row["violations"]] == ["data/1", "data/2"]
    req["strength"] = "preferred"
    assert measure(manifest, req)["status"] == "review"


def test_fitted_links_and_net_identity_are_independent(tmp_path):
    manifest, req = series(tmp_path)
    req.pop("limits")
    variant = {
        "name": "optional",
        "parts": {ref: {"fit": "manual"} for ref in ("R1", "R2", "U1", "U2")},
    }
    assert measure(manifest, req, variant=variant)["status"] == "measured"
    variant["parts"]["R1"]["fit"] = "dnp"
    report = measure(manifest, req, variant=variant)
    assert "DNP" in report["unresolved"][0]["reason"]
    assert "total_skew_mm" not in report["evaluated"][0]
    req["sections"][1]["through"]["positive"] = "R2"
    assert "mismatched" in measure(manifest, req)["unresolved"][0]["reason"]


def transitions(tmp_path, both=True, reverse=False):
    manifest = circuit(tmp_path / "board", stack())
    file = manifest.parent / "board.epcb2"
    pcb = file.read_text()
    for net, y, x in [("P", 0, 20), ("N", -40, 30)][: 2 if both else 1]:
        route = via(net + "in", x, y, net) + via(net + "out", 80, y, net)
        for i, (a, b, layer) in enumerate([(0, x, 1), (x, 80, 2), (80, 100, 1)]):
            if reverse:
                a, b = b, a
            route += track(net + str(i), net, a, y, b, y, layer)
        pcb = pcb.replace(track("track-" + net, net, 0, y, 100, y).strip(), route)
    file.write_text(pcb)
    return manifest


@pytest.mark.parametrize("reverse", [True, False])
def test_ordered_transitions_and_signed_longitudinal_stagger(tmp_path, reverse):
    manifest = transitions(tmp_path, reverse=reverse)
    report = measure(manifest, chain(limits={"stagger_mm": 0.2, "same_sequence": True}))
    row = report["failed"][0]
    first = row["sections"][0]
    assert first["geometry"]["positive"]["sequence"] == [1, 2, 1]
    assert first["geometry"]["negative"]["via_depth_mm"] == pytest.approx(
        2 * 61 * 0.0254
    )
    assert first["stagger_mm"] == pytest.approx([-0.254, 0])
    assert row["violations"][0]["metric"] == "stagger_mm"


def test_sequence_and_group_constraints_are_explicit(tmp_path):
    manifest = transitions(tmp_path, both=False)
    assert measure(manifest, chain())["status"] == "measured"
    assert (
        measure(manifest, chain(limits={"same_sequence": True}))["status"] == "failed"
    )
    group = {
        "id": "bus",
        "strength": "preferred",
        "source": "Bus routing",
        "members": ["P", "N"],
    }
    report = measure(manifest, single(), single("N"), groups=[group])
    assert report["advisory"][0]["layers"] == {"P": [1, 2], "N": [1]}
    assert measure(manifest, single(), groups=[group])["status"] == "incomplete"


def test_delay_requires_every_used_model_input(tmp_path):
    manifest = transitions(tmp_path)
    model = {
        "source": "Fixture assumptions",
        "layer_ps_per_mm": {"1": 5, "2": 6},
        "via_ps_per_mm": 8,
        "package_ps": {"U1.1": 2, "U1.2": 1, "C1.1": 0, "C1.2": 0},
    }
    row = measure(manifest, chain(delay=model))["evaluated"][0]
    assert row["modeled_delay_ps"]["positive"] == pytest.approx(
        (40 * 5 + 60 * 6 + 122 * 8) * 0.0254 + 2
    )
    assert row["modeled_skew_ps"] == pytest.approx(1.254)
    for key, sub in [
        ("layer_ps_per_mm", "2"),
        ("via_ps_per_mm", None),
        ("package_ps", "U1.2"),
        ("source", None),
    ]:
        partial = deepcopy(model)
        if sub:
            del partial[key][sub]
        else:
            del partial[key]
        row = measure(manifest, chain(delay=partial))["unresolved"][0]
        assert "modeled_delay_ps" not in row and "length_mm" in row


def test_missing_chain_branch_wrong_polarity_and_wrong_instance(tmp_path):
    manifest = circuit(tmp_path / "board", stack())
    assert measure(manifest, chain(sections=[]))["status"] == "incomplete"
    req = chain()
    section = req["sections"][0]
    section["nets"] = {"positive": "N", "negative": "P"}
    assert "expected net" in measure(manifest, req)["unresolved"][0]["reason"]
    section["nets"] = {"positive": "P", "negative": "N"}
    section["roles"]["positive_start"] = {
        "component": "load",
        "pin": "1",
        "pad": "P",
        "instance": "sch_$top",
    }
    assert measure(manifest, req)["status"] == "measured"
    section["roles"]["positive_start"]["instance"] = "sch_$other"
    assert "missing endpoint" in measure(manifest, req)["unresolved"][0]["reason"]
    section["roles"]["positive_start"] = "U1.1"
    section["branches"] = {"positive": ["TP1.1"]}
    assert "TP1.1" in measure(manifest, req)["unresolved"][0]["reason"]


def test_ambiguous_copper_cannot_supply_skew(tmp_path):
    manifest = circuit(tmp_path / "board", stack(), track("stub", "P", 50, 0, 50, 20))
    row = measure(manifest, chain())["unresolved"][0]
    assert row["sections"][0]["off_path"] == ["stub"]
    assert "total_skew_mm" not in row


def test_stagger_uses_local_direction_after_a_detour(tmp_path):
    manifest = transitions(tmp_path)
    pcb = manifest.parent / "board.epcb2"
    detour = (
        track("a", "P", 0, 0, 5, 10)
        + track("b", "P", 5, 10, 10, 0)
        + track("c", "P", 10, 0, 20, 0)
    )
    pcb.write_text(
        pcb.read_text().replace(track("P0", "P", 0, 0, 20, 0).strip(), detour)
    )
    report = measure(manifest, chain(limits={"stagger_mm": 0.2}))
    section = report["failed"][0]["sections"][0]
    assert section["stagger_mm"][0] == pytest.approx(-0.254)
    assert section["station_skew_mm"][0] > 0


def test_schematic_alias_does_not_imply_polarity(tmp_path):
    manifest = circuit(tmp_path / "board", stack())
    page = manifest.parent / "page.esch2"
    head = doc("SYMBOL", "part").strip()
    page.write_text(
        page.read_text().replace(
            head,
            line("ATTR", "alias", parentId="loadP", key="NET", value="BOOT_N") + head,
        )
    )
    config = manifest.parent / "config.ecfg"
    config.write_text(
        config.read_text()
        + doc("CONFIG", "cfg")
        + line(
            "UNIVERSAL",
            "UNIVERSAL",
            wireMultipleNet=True,
            netLabelCrossPageConnection=False,
        )
    )
    req = single()
    req["sections"][0]["nets"]["path"] = "BOOT_N"
    report = measure(manifest, req)
    assert report["status"] == "measured"
    start = report["evaluated"][0]["sections"][0]["endpoints"]["start"]
    assert start["net"] == "P" and "BOOT_N" in start["aliases"]


def test_swapped_polarity_and_reversed_lane_are_not_measured(tmp_path):
    manifest = circuit(tmp_path / "board", stack())
    req = chain()
    roles = req["sections"][0]["roles"]
    roles["negative_start"], roles["negative_end"] = (
        roles["negative_end"],
        roles["negative_start"],
    )
    assert "opposite" in measure(manifest, req)["unresolved"][0]["reason"]
    req = chain()
    roles = req["sections"][0]["roles"]
    roles["positive_end"], roles["negative_end"] = (
        roles["negative_end"],
        roles["positive_end"],
    )
    assert measure(manifest, req)["status"] == "incomplete"


def test_example_reads_requests_and_writes_json(tmp_path, monkeypatch, capsys):
    from pathlib import Path
    from runpy import run_path

    manifest, req = series(tmp_path)
    requests = tmp_path / "requests.json"
    requests.write_text(json.dumps({"chains": [req]}))
    script = Path(__file__).parents[1] / "examples" / "signal_chains.py"
    monkeypatch.setattr("sys.argv", [str(script), str(manifest), str(requests)])
    run_path(str(script))
    assert len(json.loads(capsys.readouterr().out)["failed"][0]["violations"]) == 2


def test_unrouted_extra_pads_remain_visible_even_when_declared(tmp_path):
    manifest, req = series(tmp_path, branch=True)
    report = measure(manifest, req)
    assert report["unresolved"] and report["failed"]
    first = report["evaluated"][0]["sections"][0]
    assert first["branches"]["positive"]["unexpected"][0]["ref"] == "TP"
    req["sections"][0]["branches"] = {"positive": ["TP.1"], "negative": ["TP.2"]}
    report = measure(manifest, req)
    assert report["unresolved"] and report["failed"]
    first = report["evaluated"][0]["sections"][0]
    assert first["branches"]["positive"]["unexpected"] == []
    assert first["branches"]["positive"]["declared"][0]["ref"] == "TP"
    assert "total_skew_mm" not in report["evaluated"][0]


def test_ambiguous_local_direction_preserves_known_length(tmp_path):
    manifest = transitions(tmp_path)
    pcb = manifest.parent / "board.epcb2"
    detour = track("a", "P", 0, 0, 10, 10) + track("b", "P", 10, 10, 20, 0)
    pcb.write_text(
        pcb.read_text().replace(track("P0", "P", 0, 0, 20, 0).strip(), detour)
    )
    report = measure(manifest, chain(limits={"stagger_mm": 0.2}))
    row = report["unresolved"][0]
    assert row["total_skew_mm"] > 0
    assert row["sections"][0]["stagger_mm"] == [None, 0]


def test_invalid_limit_missing_model_and_stale_project(tmp_path):
    manifest = circuit(tmp_path / "board", stack())
    with pytest.raises(ValueError):
        measure(manifest, chain(limits={"skew": 0.1}))
    assert measure(manifest, chain(limits={"skew_ps": 5}))["status"] == "incomplete"
    project = Project.read(manifest)
    manifest.write_text(manifest.read_text() + " ")
    with pytest.raises(ValueError):
        measure_signal_chains(project, [chain()])


def test_opposite_directions_at_only_one_shared_device(tmp_path):
    manifest, specification = series(tmp_path)
    specification["sections"] = specification["sections"][:1]
    specification.pop("limits")
    specification["sections"][0]["roles"].update(
        negative_start="R2.1", negative_end="U1.2"
    )
    result = measure(manifest, specification)
    assert result["status"] == "incomplete"
    assert (
        "opposite endpoint directions"
        in result["unresolved"][0]["sections"][0]["reason"]
    )


def test_short_prevents_delay_claim_without_blocking_unaffected_net(tmp_path):
    manifest = circuit(
        tmp_path / "board", stack(), track("short", "X", 50, -15, 50, 30)
    )
    delay = {
        "source": "test",
        "layer_ps_per_mm": {"1": 5},
        "package_ps": {"U1.1": 2, "U1.2": 1, "C1.1": 0, "C1.2": 0},
    }
    result = measure(manifest, chain(delay=delay), single("N"))
    assert result["status"] == "incomplete"
    assert len(result["unresolved"]) == 1
    row = result["unresolved"][0]
    assert "short" in row["sections"][0]["reason"].lower()
    assert "delay_ps" not in row


def test_disconnected_standalone_pad_prevents_only_its_net_measurement(tmp_path):
    tap = line(
        "PAD",
        "tap",
        netName="P",
        num="",
        centerX=50,
        centerY=-90,
        layerId=1,
        plated=True,
        padAngle=0,
        hole=None,
        specialPad=[],
        defaultPad={"padType": "RECT", "width": 10, "height": 10},
    )
    manifest = circuit(tmp_path / "board", stack(), tap)
    report = measure(manifest, single(), single("N"))
    assert report["status"] == "incomplete"
    rows = {r["id"]: r for r in report["evaluated"]}
    assert rows["N"]["status"] == "measured"
    assert "length_mm" not in rows["P"]
    branch = rows["P"]["sections"][0]["branches"]["path"]["unexpected"]
    assert [p["pad"] for p in branch] == ["tap"]
