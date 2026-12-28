import json
from dataclasses import asdict

import pytest
from coppertoys.profiles import BoardExport, load_profile, read_defaults
from coppertoys.profiles.capture import Capture
from test_layout_rules import BASE, _settings
from test_pcb import board as make_board


def sample(project, unit="mil"):
    values = _settings(BASE, unit)
    values["configuration"]["name"] = "secret-project-id"
    values["stackup"] = {
        "unit": "mil",
        "layers": [
            {
                "layerId": i,
                "layerType": t,
                "kind": k,
                "zIndex": z,
                "thickness": d,
                "layerName": "secret-project-id",
            }
            for z, (i, t, k, d) in enumerate(
                [
                    (1, "TOP", "copper", 1.4),
                    (361, "SUBSTRATE", "dielectric", 59),
                    (2, "BOTTOM", "copper", 1.4),
                ]
            )
        ],
    }
    scopes = {k: {"status": "ok", "value": v} for k, v in values.items()}
    scopes["physical"] = {"status": "empty", "setterAvailable": True}
    return Capture(
        {
            "path": str(project.manifest),
            "digest": project.digest,
            "board": "b",
            "pcb": "p",
            "build": "test",
        },
        scopes,
        (),
    )


def test_portable_and_local(tmp_path):
    source = make_board(tmp_path / "board")
    board = BoardExport(sample(source))
    assert board.preview()["status"] == "incomplete"
    a, b = tmp_path / "a", tmp_path / "b"
    board.publish(a)
    board.publish(b)
    for file in a.iterdir():
        assert file.read_bytes() == (b / file.name).read_bytes()
        assert "secret-project-id" not in file.read_text()
        assert "PWR" not in file.read_text()
    assert load_profile(a).digest == load_profile(b).digest
    assert read_defaults(load_profile(a).data["files"]["rules"]) == asdict(BASE)
    board.publish(tmp_path / "raw", local=True)
    with pytest.raises(ValueError, match="private snapshots"):
        board.publish(a / "nested", local=True)
    assert "secret-project-id" in (tmp_path / "raw/snapshot.json").read_text()
    with pytest.raises(ValueError):
        board.publish(b)
    with pytest.raises(ValueError):
        board.publish(source.manifest.parent / "new")
    assert read_defaults(asdict(BASE)) == asdict(BASE)


def test_unknowns_and_stale(tmp_path):
    source = make_board(tmp_path / "board")
    capture = sample(source)
    capture.value("configuration")["config"]["Physics"]["Track"]["t"]["uuid"] = (
        "secret-project-id"
    )
    export = BoardExport(capture)
    assert "unknown definition" in json.dumps(export.portable())
    assert "secret-project-id" not in json.dumps(export.portable())
    (source.manifest.parent / "extra").touch()
    with pytest.raises(ValueError):
        export.publish(tmp_path / "copy")
    assert not (tmp_path / "copy").exists()


def test_unknown_auxiliary_layer_stays_private(tmp_path):
    capture = sample(make_board(tmp_path / "board"))
    extra = {
        "layerId": 110,
        "kind": "other",
        "layerType": "MECHANICAL",
        "zIndex": 3,
        "layerName": "private",
    }
    capture.value("stackup")["layers"].append(extra)
    export = BoardExport(capture)
    preview = export.preview()
    assert preview["status"] == "incomplete"
    assert "unknown layerType" in preview["files"]["stackup"]["omitted"]
    export.publish(tmp_path / "portable")
    export.publish(tmp_path / "local", local=True)
    files = load_profile(tmp_path / "portable").data["files"]
    assert read_defaults(files["rules"]) == asdict(BASE)
    assert [r["layerId"] for r in files["stackup"]["payload"]["stackup"]["layers"]] == [
        1,
        361,
        2,
    ]
    raw = json.loads((tmp_path / "local/snapshot.json").read_text())
    assert raw["scopes"]["stackup"]["value"]["layers"][-1] == extra


def test_assignment_scopes_and_physical_records_stay_local(tmp_path):
    capture = sample(make_board(tmp_path / "board"))
    capture.value("net").append({"name": "private class", "type": "class"})
    capture.value("net_by_net")["Track"] = [{"peer": "private peer"}]
    capture.value("region").append({"name": "private region"})
    capture.scopes["physical"] = {
        "status": "ok",
        "value": {"name": "private stack", "layerCount": 2, "list": [{"x": 1}]},
    }
    capture.value("stackup")["layers"][1]["material"] = "private laminate"
    export = BoardExport(capture)
    portable = export.portable()
    for role, keys in (
        ("rules", ("net", "region", "net_by_net")),
        ("stackup", ("physical",)),
    ):
        for key in keys:
            assert portable[role]["coverage"][key] == "local"
            assert key in portable[role]["omitted"]
            assert key not in portable[role]["payload"]
    assert "unknown material" in portable["stackup"]["omitted"]
    assert "private" not in json.dumps(portable)
    export.publish(tmp_path / "local", local=True)
    snapshot = json.loads((tmp_path / "local/snapshot.json").read_text())
    assert snapshot["scopes"] == capture.scopes


def test_layer_overrides_and_mixed_clearances_are_not_flattened(tmp_path):
    capture = sample(make_board(tmp_path / "board"))
    cfg = capture.value("configuration")["config"]
    table = cfg["Spacing"]["Safe Spacing"]["safe"]["tables"]["1"]["content"]
    table[1][0] = 9
    with pytest.raises(ValueError, match="Mixed clearances"):
        read_defaults(BoardExport(capture).portable()["rules"])
    widths = cfg["Physics"]["Track"]["t"]["form"]["data"]
    widths["2"] = dict(widths["1"], defaultValue=10)
    exported = BoardExport(capture).portable()["rules"]["payload"]["configuration"]
    assert exported["config"]["Physics"]["Track"]["t"]["form"]["data"] == widths
    assert (
        exported["config"]["Spacing"]["Safe Spacing"]["safe"]["tables"]["1"]["content"]
        == table
    )


def test_missing_dielectric_or_saved_conflict_blocks_stack(tmp_path):
    from dataclasses import replace

    capture = sample(make_board(tmp_path / "board"))
    layers = capture.value("stackup")["layers"]
    layers.pop(1)
    with pytest.raises(ValueError, match="dielectric"):
        BoardExport(capture).portable()
    failed = replace(capture, issues=("stackup: missing dielectric",))
    portable = BoardExport(failed).portable()
    assert portable["stackup"]["coverage"] == {
        "stackup": "conflict",
        "physical": "empty",
    }
    assert not portable["stackup"]["payload"]
    assert read_defaults(portable["rules"]) == asdict(BASE)


def test_saved_radii_against_native_diameters(tmp_path):
    from coppertoys.profiles.apply import reconcile_sizes
    from test_pcb import row

    board = make_board(
        tmp_path / "board",
        row(
            "RULE",
            ("RADIUS", "v"),
            ruleState="DEFAULT",
            ruleContext={
                "minRadius": 8,
                "minInner": 5,
                "defRadius": 10,
                "defInner": 6,
                "maxRadius": 40,
                "maxInner": 20,
            },
        ),
    )
    cfg = sample(board, "mm").value("configuration")
    reconcile_sizes(board.board().pcb, cfg)
    cfg["config"]["Physics"]["Via Size"]["v"]["form"]["viaOuterdiameterDefault"] = (
        18 * 0.0254
    )
    with pytest.raises(ValueError, match="Conflicting saved and native RADIUS"):
        reconcile_sizes(board.board().pcb, cfg)
