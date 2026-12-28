import pytest
from coppertoys.profiles.apply import default_configuration
from test_pcb import board as make_board
from test_profile_board import sample


def test_selective_proposal_keeps_other_definitions(tmp_path):
    source = make_board(tmp_path / "board")
    target = sample(source, "mm")
    target.target.update(routed=False, assignments=False)
    target.scopes["configuration"]["setterAvailable"] = True
    assert default_configuration(target, {"track_mil": 8}) is None
    cfg = default_configuration(
        target, {"track_mil": 10, "via_outer_mil": 22, "via_drill_mil": 12}
    )
    assert cfg["config"]["Physics"]["Track"]["t"]["form"]["data"]["1"][
        "defaultValue"
    ] == pytest.approx(0.254)
    assert cfg["config"]["Physics"]["Via Size"]["v"]["form"][
        "viaOuterdiameterDefault"
    ] == pytest.approx(22 * 0.0254)
    assert target.value("configuration")["config"]["Physics"]["Track"]["t"]["form"][
        "data"
    ]["1"]["defaultValue"] == pytest.approx(8 * 0.0254)
    for changes in (
        {"track_mil": 7.123456789},
        {"via_outer_mil": 9},
        {"track_mil": 500},
    ):
        with pytest.raises(ValueError):
            default_configuration(target, changes)


@pytest.mark.parametrize(
    "fault",
    [
        "stale",
        "missing_route_check",
        "missing_selector_check",
        "non_boolean",
        "unknown_track",
        "missing_rule",
        "missing_stack",
        "layer_width",
        "failed_read",
        "unsupported_dependency",
    ],
)
def test_reject_incomplete_proposals(tmp_path, fault):
    source = make_board(tmp_path / "board")
    target = sample(source)
    target.target.update(routed=False, assignments=False)
    target.scopes["configuration"]["setterAvailable"] = True
    if fault == "stale":
        (source.manifest.parent / "late-change").touch()
    elif fault == "missing_route_check":
        del target.target["routed"]
    elif fault == "missing_selector_check":
        del target.target["assignments"]
    elif fault == "non_boolean":
        target.scopes["configuration"]["setterAvailable"] = 1
    elif fault == "unknown_track":
        target.value("net")[0]["Track"] = "missing"
    elif fault == "missing_rule":
        del target.scopes["region"]
    elif fault == "missing_stack":
        target.scopes["stackup"] = {"status": "empty"}
    elif fault == "layer_width":
        data = target.value("configuration")["config"]["Physics"]["Track"]["t"]["form"][
            "data"
        ]
        data["2"] = data["1"].copy()
    elif fault == "failed_read":
        target.scopes["net"]["status"] = "timeout"
    else:
        target.value("net")[0]["Copper Safe Spacing"] = "unknown"
    with pytest.raises(ValueError):
        default_configuration(target, {"track_mil": 10})


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "save",
        "wrong_radius",
        "extra",
        "reset",
        "post_drc",
        "invalid_source",
        "invalid_save",
        "peer",
        "interrupt",
        "invalid_id",
        "stale",
    ],
)
def test_reviewed_native_transfer(tmp_path, monkeypatch, fault):
    import json
    from contextlib import nullcontext
    from types import SimpleNamespace

    from coppertoys import Project, circuit, native
    from coppertoys.profiles import BoardExport, capture
    from coppertoys.profiles.apply import _default_trial
    from test_layout_rules import _source

    root = tmp_path / "source"
    root.mkdir()
    path = root / "test.eprj3"
    path.write_text(
        json.dumps(
            {
                "profile": {
                    "boards": {"b": {"uuid": "b", "title": "B"}},
                    "pcbs": {
                        "p": {
                            "uuid": "p",
                            "board": "b",
                            "version": "0",
                            "updateTime": 0,
                        }
                    },
                }
            }
        )
    )
    rows = _source()
    rows[0][1].update(client="cli", version="0", updateTime=0)
    rows[1][1]["ruleContext"]["track"]["content"][0]["stroMax"] = 100
    rows[2][1]["ruleContext"].update(maxRadius=40, maxInner=20)
    (root / "p.epcb2").write_text(native.encode_documents({"p": rows}))
    source = Project.read(path)
    target = sample(source)
    target.target.update(routed=False, assignments=False, version="4.1")
    target.scopes["configuration"]["setterAvailable"] = True
    donor = sample(source)
    physics = donor.value("configuration")["config"]["Physics"]
    physics["Track"]["t"]["form"]["data"]["1"]["defaultValue"] = 10
    physics["Via Size"]["v"]["form"].update(
        viaOuterdiameterDefault=22, viaInnerdiameterDefault=10
    )
    bundle = tmp_path / "bundle"
    BoardExport(donor).publish(bundle)
    output = tmp_path / "result"
    drc = {
        "groups": [{"count": 0}],
        "state": "passed",
        "failedItems": 0,
        "totalCount": 0,
        "violations": [],
    }
    requests = []
    staging = []

    def opened(client, p, *, require_half_offline):
        assert require_half_offline and p != path
        staging.append(p)
        return nullcontext("owned")

    def invoke(session, script, args, **options):
        assert session == "owned" and script == "profile.js"
        requests.append(args["write"])
        rows[1][1]["ruleContext"]["track"]["content"][0]["stroDef"] = 10
        rows[2][1]["ruleContext"].update(
            defRadius=11, defInner=10 if fault == "wrong_radius" else 5
        )
        if fault == "extra":
            rows[2][1]["extension"] = True
        (staging[0].parent / "p.epcb2").write_text(native.encode_documents({"p": rows}))
        if fault == "interrupt":
            raise KeyboardInterrupt()
        return {
            "json": json.dumps(
                dict(args, version="4.1", saved=fault != "save", drc=drc)
            )
        }

    def reopen(client, p, **opts):
        assert p == staging[0] and Project.read(p).digest == opts["expected_digest"]
        rules = {k: donor.value(k) for k in capture.RULES}
        if fault == "reset":
            rules["net"] = []
        if fault == "peer":
            output.mkdir()
            (output / "peer").touch()
        return {
            "ruleSet": rules,
            "stackup": target.value("stackup"),
            "version": "4.1",
            "session": "new",
            "drc": dict(drc, totalCount=int(fault == "post_drc")),
        }

    client = SimpleNamespace(
        _desktop=SimpleNamespace(version="test"),
        _require_local_project=lambda s, p: None,
        _invoke=invoke,
        inspect_project=lambda s: {
            "project": {"uuid": "uuid"},
            "boards": [{"uuid": "b", "name": "B", "pcbs": [{"uuid": "p"}]}],
            "client_version": "4.1",
        },
    )
    client.task = lambda: nullcontext(client)
    monkeypatch.setattr(capture, "capture_board", lambda *a, **kw: target)
    monkeypatch.setattr(circuit, "_closed_project", opened)

    def validation(client, project):
        if fault == "invalid_source" or (fault == "invalid_save" and requests):
            raise ValueError("Invalid display field")
        return {}

    monkeypatch.setattr(native, "validate_sources", validation)
    monkeypatch.setattr(native, "examine", reopen)

    def trial(**kw):
        return _default_trial(
            client,
            bundle,
            path,
            fields=["track_mil", "via_outer_mil", "via_drill_mil"],
            **kw,
        )

    plan = trial()
    assert len(plan["changes"]) == 3 and not requests
    approved = plan["review_id"]
    if fault == "stale":
        target.value("net")[0]["name"] = "other"
    if fault == "invalid_id":
        approved = "invalid"
    if fault == "ok":
        result = trial(approved=approved, destination=output)
        assert Project.read(result["manifest"]).digest == result["receipt"]["digest"]
        assert requests[0]["configuration"] == donor.value("configuration")
        with pytest.raises(ValueError, match="new directory"):
            trial(approved=approved, destination=output)
    else:
        with pytest.raises(KeyboardInterrupt if fault == "interrupt" else ValueError):
            trial(approved=approved, destination=output)
        if fault == "peer":
            assert [entry.name for entry in output.iterdir()] == ["peer"]
        else:
            assert not output.exists()
    assert len(requests) == int(fault not in ("invalid_id", "stale", "invalid_source"))
    assert all(not p.exists() for p in staging)
    assert Project.read(path).digest == source.digest
