"""Replay simulated editor results with the real receipt writer and copper audit."""

import json
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace

import pytest
from coppertoys import Project, _cli, native

pytest.importorskip("shapely")
from coppertoys.copper import CopperBoard, Trace, Via
from coppertoys.inspection import explain_check
from shapely import box


@pytest.fixture
def case(tmp_path, monkeypatch):
    root = tmp_path / "copy"
    (root / "pcb").mkdir(parents=True)
    path = root / "copy.eprj3"
    profile = {
        "boards": {"B": {"uuid": "B", "title": "Demo"}},
        "pcbs": {"P": {"uuid": "P", "board": "B"}},
        "schematics": {"S": {"uuid": "S", "board": "B"}},
        "sheets": {k: {"uuid": k, "schematic_uuid": "S"} for k in ("a", "b")},
    }
    path.write_text(json.dumps({"profile": profile}))
    docs = {"P": "PCB", "S": "SCH", "a": "SCH_PAGE", "b": "SCH_PAGE"}
    (root / "pcb" / "p.epcb2").write_text(
        native.encode_documents(
            {
                uid: [({"type": "DOCHEAD"}, {"uuid": uid, "docType": kind})]
                for uid, kind in docs.items()
            }
        )
    )
    props = {
        "Designator": "J1",
        "Device": "device",
        "Footprint": "fp",
        "Add into BOM": "yes",
        "Convert to PCB": "yes",
    }
    part = {"props": props, "pinInfoMap": {"1": {"net": ""}}}
    netlist = {
        "components": {"j": part},
        "netClass": [],
        "equalLengthNetGroup": [],
        "differentialPair": [],
        "differentialPairGroups": [],
    }
    report = {
        "board": "Demo",
        "pcb": "P",
        "components": [
            {
                "Designator": "J1",
                "UniqueId": "j",
                "Footprint": {"uuid": "fp"},
                "pads": [{"PadNumber": "1", "Net": ""}],
            }
        ],
        "pcbNetlist": netlist,
        "sheets": {k: {"netlist": deepcopy(netlist), "erc": []} for k in ("a", "b")},
        "ruleSet": {"region": [], "net_by_net": {}},
        "drc": {
            "state": "passed",
            "failedItems": 0,
            "totalCount": 0,
            "violations": [],
            "groups": [{"count": 0}],
        },
    }
    board = CopperBoard(
        [], [], [Via("G", (2, 2), 0.6, 0.3, "via")], [], box(0, 0, 4, 4)
    )
    calls = []
    audit = CopperBoard.audit

    def examine(*_):
        calls.append("editor")
        return deepcopy(report)

    def measure(self):
        calls.append("audit")
        return audit(self)

    monkeypatch.setattr(_cli, "Client", lambda _: SimpleNamespace(task=nullcontext))
    monkeypatch.setattr(native, "examine_unchanged", examine)
    monkeypatch.setattr(CopperBoard, "from_report", lambda *_: board)
    monkeypatch.setattr(CopperBoard, "audit", measure)
    return Project.read(path), tmp_path / "check.json", report, board, calls


@pytest.mark.parametrize(
    "mode,status",
    [
        ("clean", "passed"),
        ("warning", "warnings"),
        ("drill", "failed"),
        ("groups", "failed"),
        ("errors", "failed"),
    ],
)
def test_cli_replays_one_check_without_changing_receipt(case, capsys, mode, status):
    project, check, report, board, calls = case
    if mode == "warning":
        report["sheets"]["b"]["erc"] = [{"type": "warn"}]
    if mode == "drill":
        board.traces = [Trace("G", 1, 0.05, (1.95, 2), (2.05, 2), "buried")]
    if mode == "groups":
        report["drc"]["groups"] = []
    if mode == "errors":
        report["sheets"]["a"]["erc"] = [{"type": "warn"}, {"type": "error"}]
        report["sheets"]["b"]["erc"] = [{"type": "warn"}]
        report["sheets"]["a"]["netlist"]["components"]["j"]["props"]["Device"] = "other"
        report["drc"].update(
            state="failed", totalCount=1, violations=[{}], groups=[{"count": 1}]
        )
    args = ["native-check", "--path", str(project.manifest), "--out", str(check)]
    code = 3 if status == "failed" else 0
    assert _cli.main(args) == code
    original = check.read_bytes()
    proof = json.loads(original)
    default = capsys.readouterr()
    assert default.err == ""
    assert (
        default.out == json.dumps(proof["summary"], ensure_ascii=False, indent=2) + "\n"
    )
    assert "breakdown" not in proof["summary"]
    check.unlink()
    assert _cli.main([*args, "--explain"]) == code
    shown = capsys.readouterr()
    assert shown.err == ""
    replay = explain_check(check, project)
    assert check.read_bytes() == original
    assert calls == ["editor", "audit", "editor", "audit"]
    assert replay["sha256"] == proof["sha256"]
    assert replay["project_sha256"] == project.digest
    assert replay["status"] == status
    rows = replay["breakdown"]
    assert json.loads(shown.out) == {**proof["summary"], "breakdown": rows}
    assert rows["drc"] == {
        "outcome": {"groups": "incomplete", "errors": "fail"}.get(mode, "pass"),
        "missing": ["groups"] if mode == "groups" else [],
        "violations": int(mode == "errors"),
    }
    assert rows["erc"] == [
        {
            "sheet": "a",
            "outcome": "fail" if mode == "errors" else "pass",
            "findings": 2 if mode == "errors" else 0,
            "warnings": int(mode == "errors"),
        },
        {
            "sheet": "b",
            "outcome": "warning" if mode in ("warning", "errors") else "pass",
            "findings": int(mode in ("warning", "errors")),
            "warnings": int(mode in ("warning", "errors")),
        },
    ]
    assert rows["connections"] == {
        "outcome": "fail" if mode == "errors" else "pass",
        "differences": int(mode == "errors"),
    }
    assert rows["geometry"] == {
        "outcome": "fail" if mode == "drill" else "pass",
        "failures": ["inside_drill"] if mode == "drill" else [],
        "counts": {"inside_drill": 1} if mode == "drill" else {},
        "missing": [],
    }


def test_failed_receipt_retains_partial_evidence_and_blocks_delivery(case):
    from coppertoys.delivery import checked_artwork

    project, check, _, board, _ = case
    board.traces = [Trace("G", 1, 0.05, (1.95, 2), (2.05, 2), "buried")]
    native.check_project(None, project.manifest, check)
    proof = json.loads(check.read_bytes())
    del proof["sha256"]
    del proof["summary"]["geometry"]["point_contacts"]
    for connection in (
        proof["summary"]["connections"],
        proof["report"]["electrical"]["connection"],
    ):
        connection["differences"].append(["missing source terminals"])
    check.write_text(json.dumps(native.seal(proof)))
    rows = explain_check(check, project)["breakdown"]
    assert rows["geometry"]["failures"] == ["inside_drill"]
    assert rows["geometry"]["missing"] == ["point_contacts"]
    assert rows["connections"] == {"outcome": "fail", "differences": 1}
    pytest.importorskip("gerbonara")
    with pytest.raises(ValueError, match="failing native check"):
        checked_artwork(project, check, check.parent / "films", dnp=[], mechanical=[])


@pytest.mark.parametrize("recorded", ["passed", "failed"])
def test_receipt_with_missing_copper_never_reports_geometry_pass(case, recorded):
    project, check, *_ = case
    native.check_project(None, project.manifest, check)
    proof = json.loads(check.read_bytes())
    del proof["sha256"]
    del proof["summary"]["geometry"]["inside_drill"]
    proof["summary"]["status"] = recorded
    check.write_text(json.dumps(native.seal(proof)))
    result = explain_check(check, project)
    assert result["status"] == recorded
    geometry = result["breakdown"]["geometry"]
    assert geometry["outcome"] == "incomplete"
    assert geometry["missing"] == ["inside_drill"]
    assert geometry["failures"] == []


def test_replay_rejects_stale_damaged_and_inconsistent_receipts(case):
    project, check, *_ = case
    native.check_project(None, project.manifest, check)
    proof = json.loads(check.read_bytes())
    changed = project.manifest.parent / "other"
    changed.write_text("new revision")
    with pytest.raises(ValueError):
        explain_check(check, Project.read(project.manifest))
    with pytest.raises(ValueError):
        explain_check(check, project)
    changed.unlink()
    del proof["sha256"]
    for change in (
        lambda p: p["report"]["sheets"].pop("a"),
        lambda p: p["report"].update(pcb="other"),
        lambda p: p["summary"].update(pcb_drc=1),
        lambda p: p["summary"].update(status="failed"),
        lambda p: p["report"]["drc"].update(groups=[]),
        lambda p: p["report"]["sheets"]["b"].update(erc=None),
        lambda p: p["summary"]["erc_by_page"].update(b=1),
        lambda p: p["summary"]["connections"].update(differences=[["extra"]]),
        lambda p: p["summary"]["geometry"].update(inside_drill=["trace"]),
    ):
        bad = deepcopy(proof)
        change(bad)
        check.write_text(json.dumps(native.seal(bad)))
        with pytest.raises(ValueError):
            explain_check(check, project)
    check.write_text(json.dumps({**proof, "sha256": "altered"}))
    with pytest.raises(ValueError):
        explain_check(check, project)


def test_cli_rejects_receipt_replaced_after_check(case, monkeypatch, capsys):
    from coppertoys import inspection

    project, check, report, *_ = case
    report["drc"]["groups"] = []
    original = inspection.read_check

    def replace(path, project):
        proof = json.loads(path.read_bytes())
        del proof["sha256"]
        proof["report"]["drc"].update(
            state="failed", failedItems=1, groups=[{"count": 0}]
        )
        path.write_text(json.dumps(native.seal(proof)))
        return original(path, project)

    monkeypatch.setattr(inspection, "read_check", replace)
    assert (
        _cli.main(
            [
                "native-check",
                "--path",
                str(project.manifest),
                "--out",
                str(check),
                "--explain",
            ]
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "INCOMPLETE_DESIGN"
