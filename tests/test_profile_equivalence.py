import shutil
from copy import deepcopy

import pytest
from coppertoys import Project
from coppertoys.profiles.equivalence import compare_circuit
from test_schematic import attr, doc, fixture, line


def test_missing_evidence_and_inherited_attribute(tmp_path):
    a = fixture(tmp_path / "a")
    b = shutil.copytree(a.parent, tmp_path / "b") / a.name
    assert compare_circuit(a, b)["status"] == "incomplete"
    f = b.parent / "instances.eins"
    f.write_bytes(f.read_bytes().replace(b'"A1"', b'"A2"'))
    result = compare_circuit(a, b)
    assert result["status"] == "different"
    assert result["changes"][0]["fields"] == ["value"]


def test_alias_and_pad_are_located(tmp_path):
    a = fixture(tmp_path / "a")
    for fault in ("wrong_net", "lost_pad", "alias", "nc", "missing_wire"):
        b = fixture(tmp_path / fault, fault=fault)
        result = compare_circuit(a, b)
        assert result["status"] == "different"
        assert any("file" in d for d in result["changes"])


def test_exact_title_and_line_endings(tmp_path):
    a = fixture(tmp_path / "a")
    b = shutil.copytree(a.parent, tmp_path / "b") / a.name
    f = b.parent / "root.esch2"
    data = f.read_bytes()
    index = next(
        i for i, line in enumerate(data.splitlines(), 1) if b"${Label}" in line
    )
    f.write_bytes(data.replace(b"${Label} ${Unknown}", b"NEW"))
    assert compare_circuit(a, b)["changes"]
    approved = {(f.name, index): {"value": "NEW"}}
    assert not compare_circuit(a, b, approved=approved)["changes"]
    f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n"))
    assert compare_circuit(a, b, approved=approved)["changes"]


def pair(tmp_path, *, hole=False):
    a = fixture(tmp_path / "a")
    for name in ("instances.eins", "board.epcb2"):
        path = a.parent / name
        start, end = path.read_bytes().rsplit(b'"R1"', 1)
        path.write_bytes(start + b'"R2"' + end)
    if hole:
        path = a.parent / "board.epcb2"
        body = line(
            "COMPONENT",
            "hole",
            attrs={"Unique ID": "H", "Convert to PCB": "no", "Add into BOM": "no"},
        )
        body += attr("hole", "Designator", "H1") + attr("hole", "Footprint", "mount")
        body += line("PAD_NET", '["PAD_NET","hole","","p"]', padNet="")
        data = path.read_bytes().replace(
            b'{"type":"COMPONENT"', body.encode() + b'{"type":"COMPONENT"', 1
        )
        footprint = doc("FOOTPRINT", "mount") + line(
            "PAD",
            "p",
            num="",
            plated=False,
            hole={"holeType": "ROUND", "width": 100, "height": 100},
            netName="",
        )
        path.write_bytes(data + footprint.encode())
    b = shutil.copytree(a.parent, tmp_path / "b") / a.name
    parts = {}
    components = []
    for uid, ref in (("A", "R1"), ("B", "R2")):
        props = {
            "Designator": ref,
            "Device": "device",
            "Footprint": "footprint",
            "Convert to PCB": "yes",
            "Add into BOM": "yes",
        }
        pins = {"1": {"net": uid}, "2": {"net": "GND"}, "3": {"net": ""}}
        parts[uid] = {"props": props, "pinInfoMap": pins}
        components.append(
            {
                "PrimitiveId": uid,
                "UniqueId": uid,
                "Designator": ref,
                "Footprint": {"uuid": "footprint"},
                "pads": [
                    {"PrimitiveId": uid + pid, "PadNumber": n, "Net": pins[n]["net"]}
                    for pid, n in zip("abcd", "1123", strict=True)
                ],
            }
        )
    if hole:
        components.append(
            {
                "PrimitiveId": "hole",
                "UniqueId": "H",
                "Designator": "H1",
                "Footprint": {"uuid": "mount"},
                "pads": [{"PrimitiveId": "holep", "PadNumber": "", "Net": ""}],
            }
        )
    netlist = {"projectId": "local", "components": parts}
    before = {
        "board": "board",
        "pcb": "pcb",
        "project": "local",
        "version": "4.1",
        "session": "first",
        "project_sha256": Project.read(a).digest,
        "components": components,
        "pcbNetlist": netlist,
        "consistency": {
            k: {"ok": True, "timeout": False, "elapsedMs": 5, "timeoutMs": 60000}
            for k in ("root", "child")
        },
        "sheets": {
            k: {
                "netlist": netlist,
                "erc": [{"rule": "OPEN", "primitives": [{"primitiveId": "A"}]}],
            }
            for k in ("root", "child")
        },
    }
    after = deepcopy(before)
    after["session"] = "second"
    return a, b, before, after


def test_distinct_sessions_and_erc_identity(tmp_path):
    a, b, before, after = pair(tmp_path)
    after["session"] = "first"

    def compare():
        return compare_circuit(a, b, reports=(before, after))

    assert compare()["status"] == "incomplete"
    after["session"] = "second"
    assert compare()["status"] == "equivalent"
    after["consistency"]["root"]["timeout"] = True
    assert compare()["status"] == "incomplete"
    after["consistency"]["root"]["timeout"] = False
    after["sheets"]["root"]["erc"][0]["primitives"][0]["primitiveId"] = "B"
    assert compare()["status"] == "different"
    after["sheets"]["root"]["erc"] = [{"count": 1}]
    assert compare()["status"] == "incomplete"


def test_project_local_library_and_unlisted_hole(tmp_path):
    a, b, left, right = pair(tmp_path, hole=True)
    for name, report in (("one", left), ("two", right)):
        report["project"] = report["pcbNetlist"]["projectId"] = name
        for c in report["components"]:
            c["Footprint"]["libraryUuid"] = name
    right["components"][0]["pads"].reverse()
    original = deepcopy(right)
    result = compare_circuit(a, b, reports=(left, right))
    assert result["status"] == "equivalent"
    assert result["pcb_only_holes"] == ["H1"]
    assert original == right
    right["components"][-1]["Footprint"]["libraryUuid"] = "external"
    assert compare_circuit(a, b, reports=(left, right))["status"] == "different"


@pytest.mark.parametrize(
    "fault",
    [
        "omitted",
        "connected",
        "numbered",
        "renamed",
        "wrong_footprint",
        "missing_pad",
        "same_number",
        "absent_both",
        "plated",
        "for_sale",
    ],
)
def test_holes_and_multiple_physical_pads_require_independent_proof(tmp_path, fault):
    a, b, left, right = pair(tmp_path, hole=True)
    hole = right["components"][-1]
    if fault == "omitted":
        right["components"].pop()
    elif fault == "connected":
        hole["pads"][0]["Net"] = "GND"
    elif fault == "numbered":
        hole["pads"][0]["PadNumber"] = "1"
    elif fault == "renamed":
        hole["Designator"] = "H2"
    elif fault == "wrong_footprint":
        hole["Footprint"]["uuid"] = "other"
    elif fault == "missing_pad":
        hole["pads"].clear()
    elif fault == "same_number":
        for report in (left, right):
            report["components"][0]["pads"].pop(0)
    elif fault == "absent_both":
        for report in (left, right):
            report["components"].pop()
    else:
        for path, report in ((a, left), (b, right)):
            f = path.parent / "board.epcb2"
            src, dst = (
                (b'"plated":false', b'"plated":true')
                if fault == "plated"
                else (b'"Add into BOM":"no"', b'"Add into BOM":"yes"')
            )
            assert src in f.read_bytes()
            f.write_bytes(f.read_bytes().replace(src, dst))
            report["project_sha256"] = Project.read(path).digest
    assert compare_circuit(a, b, reports=(left, right))["status"] == "incomplete"


@pytest.mark.parametrize("elapsed", [True, -1, None, float("nan"), float("inf")])
def test_wait_requires_measured_readiness(tmp_path, elapsed):
    a, b, left, right = pair(tmp_path)
    right["consistency"]["root"]["elapsedMs"] = elapsed
    assert compare_circuit(a, b, reports=(left, right))["status"] == "incomplete"


def test_erc_locations_require_exact_move_and_terminal(tmp_path):
    a, b, left, right = pair(tmp_path)
    f = b.parent / "root.esch2"
    row = next(x for x in Project.read(a).board().sheets if x.uuid == "root").of(
        "COMPONENT"
    )[-1]
    assert row.key[2] == "frame"
    f.write_bytes(f.read_bytes().replace(b'"x":150,', b'"x":151,', 1))
    right["project_sha256"] = Project.read(b).digest
    edit = {(f.name, row.line): {"x": 151}}
    for report, x in ((left, 150), (right, 151)):
        report["sheets"]["root"]["erc"][0]["primitives"] = [
            {"primitiveId": "frame", "sheet": "root", "pin": "1", "x": x, "y": 0},
            {"primitiveId": "frame", "sheet": "root", "pin": "2"},
        ]
    right["sheets"]["root"]["erc"][0]["primitives"].reverse()

    def compare():
        return compare_circuit(a, b, reports=(left, right), approved=edit)

    outcome = compare()
    assert outcome["status"] == "equivalent"
    assert outcome["erc_locations"][0]["after"] == {"x": 151, "y": 0}
    right["sheets"]["root"]["erc"][0]["primitives"][-1]["x"] = 152
    assert compare()["status"] == "different"
    right["sheets"]["root"]["erc"][0]["primitives"][-1].update(pin="3", x=151)
    assert compare()["status"] == "different"


def test_different_netlist_definition_or_unknown_sheet_blocks(tmp_path):
    a, b, left, right = pair(tmp_path)
    right["pcbNetlist"]["netClass"] = {"power": ["GND"]}
    assert compare_circuit(a, b, reports=(left, right))["status"] == "different"
    del right["pcbNetlist"]["netClass"]
    right["sheets"]["child"]["erc"][0]["primitives"][0]["sheet"] = "other"
    assert compare_circuit(a, b, reports=(left, right))["status"] == "incomplete"


@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        ("fixture.eprj3", b'"title":"Same"', b'"title":"Other"'),
        ("root.esch2", b"D[3:0]", b"D[0:3]"),
        ("child.esch2", b'"value":"LOCAL"', b'"value":"ALSO"'),
        ("child.esch2", b'"value":"yes"', b'"value":"no"'),
        ("child.esch2", b'"value":"1k"', b'"value":"2k"'),
        ("child.esch2", b'"partId":"1"', b'"partId":"2"'),
        ("instances.eins", b'"value":"A1"', b'"value":""'),
        ("board.epcb2", b'"padNet":"A"', b'"padNet":"B"'),
    ],
)
def test_single_saved_changes_are_located(tmp_path, file, old, new):
    a, b, left, right = pair(tmp_path)
    target = b.parent / file
    raw = target.read_bytes()
    assert old in raw
    target.write_bytes(raw.replace(old, new, 1))
    right["project_sha256"] = Project.read(b).digest
    result = compare_circuit(a, b, reports=(left, right))
    assert result["status"] == "different"
    assert result["changes"][0]["file"] == file
    if file == "root.esch2":
        assert {"graph": "buses"} in result["changes"]


def test_recheck_source_after_last_graph(tmp_path, monkeypatch):
    from coppertoys.schematic import Schematic

    a, b, left, right = pair(tmp_path)
    graph = Schematic.graph

    def change(self):
        if self.project.manifest == b:
            (a.parent / "extra").write_text("changed")
        return graph(self)

    monkeypatch.setattr(Schematic, "graph", change)
    result = compare_circuit(a, b, reports=(left, right))
    assert result["status"] == "incomplete"
    assert result["unresolved"][0]["side"] == "before"


def test_page_coverage_and_timing_proof(tmp_path):
    a, b, left, right = pair(tmp_path)
    for change in ({"timeoutMs": 0}, {"startTime": 4, "endTime": 10}, {"ok": 1}):
        bad = deepcopy(right)
        bad["consistency"]["root"].update(change)
        assert compare_circuit(a, b, reports=(left, bad))["status"] == "incomplete"
    for name in ("sheets", "consistency"):
        bad = deepcopy(right)
        del bad[name]["child"]
        assert compare_circuit(a, b, reports=(left, bad))["status"] == "incomplete"
    for key in ("version", "pcb", "board", "project_sha256", "project", "failedPage"):
        bad = right | {key: "different"}
        assert compare_circuit(a, b, reports=(left, bad))["status"] == "incomplete"


def test_broken_pad_rejected_before_graph(tmp_path):
    from coppertoys.eprj3 import BrokenPadReferences

    a, b, left, right = pair(tmp_path)
    board = b.parent / "board.epcb2"
    board.write_bytes(board.read_bytes().replace(b'"num":"1"', b'"num":"4"', 1))
    with pytest.raises(BrokenPadReferences, match="board.epcb2"):
        compare_circuit(a, b, reports=(left, right))


@pytest.mark.parametrize("kind", ["channel", "alias", "import"])
def test_repeated_import_discrepancy_is_not_equivalent(tmp_path, kind):
    a, b, left, right = pair(tmp_path)
    for r in (left, right):
        r["pcbNetlist"] = deepcopy(r["pcbNetlist"])
        if kind == "channel":
            r["pcbNetlist"]["components"]["A"]["props"]["Channel ID"] = "$3I1"
        elif kind == "alias":
            for page in r["sheets"].values():
                page["netlist"]["components"]["A"]["pinInfoMap"]["1"]["net"] = "RENAMED"
        else:
            r["drc"] = {
                "totalCount": 1,
                "violations": [
                    {"ruleName": "Import Changes", "errorType": "Netlist Error"}
                ],
            }
    result = compare_circuit(a, b, reports=(left, right))
    assert result["status"] == "incomplete"
    assert [u["side"] for u in result["unresolved"]] == ["before", "after"]
    assert "Netlist" in result["unresolved"][0]["reason"]


def test_native_property_types_survive_comparison(tmp_path):
    a, b, left, right = pair(tmp_path)
    for report, flag in ((left, False), (right, 0)):
        report["pcbNetlist"]["components"]["A"]["props"]["custom"] = flag
    result = compare_circuit(a, b, reports=(left, right))
    assert result["status"] == "different"
    assert any(change["native"] == "pcb" for change in result["changes"])
