"""Observe the public screen on a folder board, a draft and a poured connection."""

import json
from dataclasses import replace
from pathlib import Path
from runpy import run_path

import pytest
from coppertoys import EasyEDAPcb, Project, quality
from coppertoys._cli import main
from coppertoys._review_summary import resolve_site
from coppertoys.copper import CopperBoard, Trace
from coppertoys.design import Design, Pad
from coppertoys.native import encode_documents
from coppertoys.profiles import check_intent, load_profile
from coppertoys.review import review_plan, review_project, summarize_review
from shapely import Point, box

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def orbit(tmp_path):
    return run_path(str(EXAMPLES / "orbit.py"))["make_project"](tmp_path / "orbit")


def test_review_read_only_and_scoped(orbit):
    p = Project.read(orbit)
    with EasyEDAPcb(orbit) as pcb:
        report = pcb.review()
        assert report["digest"] == p.digest
        assert report["evidence"] == "saved"
        assert report["missing"] == ["power", "expectedLabels"]
        assert report["checks"]["routing"]["segments"] == 152
        assert "track_coverage" in report["checks"]
        assert pcb.review(checks=["copper"], plan=True)["missing"] == ["copper"]
        assert pcb.review(checks=["power"], plan=True)["missing"] == ["power"]
        with pytest.raises(ValueError, match="physical"):
            pcb.review(evidence={}, plan=True)
    assert Project.read(orbit).files == p.files
    with pytest.raises(ValueError, match="Board"):
        review_project(p, evidence={"board": "other"})
    with pytest.raises(ValueError, match="Select"):
        review_project(p, checks=[])
    with pytest.raises(ValueError, match="silk"):
        review_project(p, checks=["routing"], labels=[])
    (orbit.parent / "new-file").write_text("changed")
    with pytest.raises(ValueError, match="Stale"):
        review_project(p, checks=["silk"])


@pytest.mark.parametrize("change", ["source", "atom"])
def test_style_exception_requires_unchanged_saved_route(orbit, change):
    project = Project.read(orbit)
    style = review_project(project, checks=["routing"], routing_style="default")[
        "checks"
    ]["routing_style"]
    line = style["lines"][0]
    path = {k: line[k] for k in ("net", "layer", "primitive_ids")}
    path.update(revision=style["revision"], reason="Controlled transition")
    options = {"paths": [path]}
    scoped = review_project(project, checks=["routing"], routing_style=options)
    assert scoped["checks"]["routing_style"]["lines"][0]["style_source"] == "path"
    atom = next(
        a
        for a in project.board().pcb.of("LINE")
        if a.key[2] == line["primitive_ids"][0]
    )
    if change == "atom":
        atom.body["endX"] += 9
    else:
        stream = project.streams[atom.path]
        body = dict(atom.body, endX=atom.body["endX"] + 9)
        stream.lines[atom.line - 1] = (
            f"{json.dumps(atom.header)}||{json.dumps(body)}|\n".encode()
        )
    with pytest.raises(ValueError, match="Stale"):
        review_project(project, checks=["routing"], routing_style=options)


def test_expected_board_text_and_cli(orbit, tmp_path, capsys):
    args = ["pcb", "review", "--path", str(orbit), "--only", "silk"]
    labels = tmp_path / "labels.json"

    def check(expected, status):
        labels.write_text(json.dumps(expected))
        assert main(args + ["--labels", str(labels)]) == status
        return json.loads(capsys.readouterr().out)

    top = {"layer": 3, "text": "ORBIT"}
    bottom = {"layer": 4, "text": "ORBIT"}
    assert main(args) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "incomplete"
    assert check([top], 0)["status"] == "measured"
    result = check([top, top, bottom], 3)
    assert result["failures"] == ["editableText"]
    assert result["checks"]["silk"]["missing"] == [top, bottom]
    assert check([dict(top, layer=1)], 1)["error"]["code"] == "INVALID_PROJECT"
    assert check(None, 1)["error"]["code"] == "INVALID_PROJECT"


def test_draft_graphics_are_not_board_text(orbit):
    p = Project.read(orbit)
    d = Design(p.streams["orbit.epcb2"].documents())
    d.doc[:] = [(h, r) for h, r in d.doc if h["type"] != "STRING"]
    result = review_plan(d, checks=["silk"])
    assert result["advisory"] == ["graphicsWithoutBoardText"]
    label = {"layer": 4, "text": "9"}
    assert review_plan(d, labels=[label])["failures"] == ["editableText"]
    d.add_silk_text("9", (2, 2), layer=4)
    assert quality.silk_inventory(d, expected=[label])["missing"] == []


def test_project_preferences_and_validation(orbit, tmp_path):
    folder = tmp_path / "orbit.design"
    folder.mkdir()
    md = folder / "DESIGN.md"
    md.write_text("`@pcb.json`")

    def write(**profile):
        (folder / "pcb.json").write_text(
            json.dumps(
                dict(
                    {
                        "format": "easyeda.pcb-intent.v1",
                        "ordinarySignal": {"preferredWidthMil": 6, "escapeWidthMil": 5},
                    },
                    **profile,
                )
            )
        )

    write(
        silkscreen={"editableText": False},
        routingPreferences={"avoidUnnecessaryBends": False},
    )
    result = review_project(orbit, checks=["silk"])
    assert result["profile"] == load_profile(md).digest and result["missing"] == []
    assert result["policy"]["routingPreferences"]["preferCenteredPadEntry"]
    assert not result["policy"]["routingPreferences"]["avoidUnnecessaryBends"]
    with EasyEDAPcb(orbit) as pcb:
        pcb.authorize(nets=["GND"])
        pcb.trace("GND", "B.Cu", 0.1, [(-1.3716, 1.3716), (-1.3716, -1.3716)])
        with pytest.raises(ValueError, match="plan"):
            pcb.review(plan="no")
        draft = pcb.review(
            plan=True, checks=["silk"], labels=[{"layer": 4, "text": "ABC"}]
        )
        assert draft["profile"] == result["profile"]
        assert draft["policy"] == result["policy"]
        assert draft["status"] == "measured"
    for bad in (
        {"silkscreen": {"editableText": "yes"}},
        {"routingPreferences": {"unknown": True}},
        {"routingPreferences": {"preferCenteredPadEntry": 1}},
    ):
        write(**bad)
        with pytest.raises(ValueError, match="Invalid"):
            review_project(orbit, checks=["silk"])


@pytest.mark.parametrize("kind", ["RULE", "RULE_SELECTOR", "REGION"])
def test_review_binds_raw_native_inputs(orbit, kind):
    doc = run_path(str(Path(__file__).with_name("test_stackup.py")))["source"]()
    doc[0][1]["uuid"] = "p"
    stack = [
        dict(
            doc[i + 1][1],
            layerId=json.loads(doc[i][0]["id"])[1],
            layerType=doc[i][1]["layerType"],
        )
        for i in range(1, 15, 2)
    ]
    path = orbit.parent / "orbit.epcb2"

    def save():
        for index, (head, _) in enumerate(doc):
            head["ticket"] = index + 1
        path.write_text(encode_documents({"p": doc}))

    save()
    raw = {
        "board": "Orbit",
        "pcb": "p",
        "source": path.read_text(),
        "stackup": {"unit": "mil", "layers": stack},
        "components": [],
        "copper": [],
    }
    doc.append(
        (
            {"type": "STRING", "id": "label"},
            {"layerId": 3, "text": "X", "x": 10, "y": 15},
        )
    )
    save()
    labels = [{"layer": 3, "text": "X"}]
    with pytest.raises(ValueError, match="Stale board text"):
        review_project(orbit, checks=["silk"], evidence=raw, labels=labels)
    raw["source"] = path.read_text()
    assert (
        review_project(orbit, checks=["silk"], evidence=raw, labels=labels)["evidence"]
        == "records"
    )
    if kind == "RULE_SELECTOR":
        selector = {"type": kind, "id": json.dumps([kind, ["NET", "sense"]])}
        row = {
            "ruleOrder": 4,
            "copperValue": {},
            "ruleKeyValue": {"NET_LENGTH_TOLERANCE": ["default", None]},
        }
        doc.append((selector, row))
        save()
        assert review_project(orbit, checks=["power"], evidence=raw)["missing"] == [
            "power"
        ]
        row["copperValue"] = {"COPPER": "local"}
    elif kind == "REGION":
        doc.append(
            (
                {"type": kind, "id": "keep"},
                {
                    "regionType": "PROHIBIT",
                    "layerId": 1,
                    "prohibitType": ["TRACK"],
                    "path": [[0, 0, "L", 10, 0, 10, 10, 0, 10, 0, 0]],
                },
            )
        )
    else:
        doc.append(
            (
                {"type": kind, "id": json.dumps([kind, "SAFE", "safeClearance"])},
                {"ruleState": "DEFAULT"},
            )
        )
    save()
    with pytest.raises(ValueError, match=f"Stale {kind}"):
        review_project(orbit, checks=["power"], evidence=raw)


def test_review_includes_existing_connectivity_checks(orbit, capsys):
    path = orbit.parent / "orbit.epcb2"
    docs = Project.read(orbit).streams["orbit.epcb2"].documents()
    doc = docs["p"]
    head, row = next((h, r) for h, r in doc if h["type"] == "LINE")
    doc.append((dict(head, id="short"), dict(row, netName="OTHER")))
    path.write_text(encode_documents(docs))
    report = review_project(orbit, checks=["copper"])
    assert "shorts" in report["failures"]
    assert report["checks"]["connectivity"]["shorts"]
    assert main(["pcb", "review", "--path", str(orbit), "--summary"]) == 3
    brief = json.loads(capsys.readouterr().out)
    assert "shorts" in brief["failures"]
    assert brief["missing"] == ["power", "expectedLabels"]
    assert "acute_junctions" in brief["advisory"]
    sample = brief["groups"]["shorts"]["examples"][0]
    assert "short" in sample["primitive_ids"]
    assert sample["location_unavailable"]

    profile = orbit.parent.parent / "DESIGN.md"
    profile.write_text("`@pcb.json`")
    profile.with_name("pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "routingPreferences": {"style": "orthogonal-45"},
            }
        )
    )
    assert main(["pcb", "review", "--path", str(orbit), "--summary", "--sites"]) == 3
    styled = json.loads(capsys.readouterr().out)
    assert styled["status"] == "failed" and "shorts" in styled["failures"]
    assert styled["sites"]["route_lines"]["row_count"] == 153


@pytest.fixture
def thermal_rules():
    return {
        "net": [],
        "region": [],
        "configuration": {
            "config": {
                "Plane": {
                    "Copper Zone": {
                        "r": {
                            "isSetDefault": True,
                            "unit": "mm",
                            "form": {
                                "multiLayerPadModel": {
                                    "status": 1,
                                    "data": {
                                        "1": {
                                            "connectMode": 0,
                                            "lineClearance": 0.2,
                                            "lineWidth": 0.3,
                                        }
                                    },
                                }
                            },
                        }
                    }
                }
            }
        },
    }


def test_long_standalone_land_and_partial_feed(thermal_rules):
    land = box(1, 3.5, 7, 4.5)
    pad = Pad(
        "",
        "1",
        "V",
        (1, 2),
        (4, 4),
        land,
        land,
        Point(4, 4).buffer(0.2),
        True,
        local_id="p",
    )
    board = CopperBoard(
        [pad], [], [], [("V", 2, box(6.5, 3.85, 10, 4.15))], box(0, 0, 11, 8)
    )
    for window in (2, 5):
        result = quality.pour_connections(board, thermal_rules, window_mm=window)
        assert result["coverage"]["evaluated"] == 1
        assert not result["unresolved"] and not result["findings"]
    board.zones = [("V", 2, box(6.5, 2, 10, 6))]
    for overrides in ({}, {("", "p"): {"connectMode": "DIRECT"}}):
        result = quality.pour_connections(board, thermal_rules, pad_bodies=overrides)
        assert result["unresolved"][0]["attachment"] == "ambiguous"
        assert not result["findings"]


def _supplied(scope, **checks):
    return {
        "checks": checks,
        "requested": [scope],
        "policy": {},
        "profile": None,
        "evidence": "supplied",
        "status": "review",
        "missing": [],
        "failures": [],
        "advisory": list(checks),
    }


def test_pour_screen_separates_a_track_from_the_thermal(thermal_rules):
    land = box(1, 1, 2, 2)
    pad = Pad(
        "P",
        "1",
        "V",
        (1, 2),
        (1.5, 1.5),
        land,
        land,
        Point(1.5, 1.5).buffer(0.2),
        True,
        local_id="p",
    )
    board = CopperBoard(
        [pad],
        [Trace("V", 2, 0.3, (1.5, 1.5), (4, 1.5), "t")],
        [],
        [("V", 2, box(2.2, 0, 5, 3))],
        box(0, 0, 6, 4),
    )
    rules = thermal_rules
    fixed = replace(board, pour_ids=("fill",), dynamic_pours=frozenset())
    assert quality.pour_connections(fixed, rules)["coverage"]["requested"] == 0
    mixed = replace(
        board,
        zones=[*board.zones, ("V", 2, box(0, 0, 4, 3))],
        pour_ids=("zone", "fill"),
        dynamic_pours=frozenset({(2, "zone")}),
    )
    (finding,) = quality.pour_connections(mixed, rules)["findings"]
    assert finding["attachment"] == "isolated"
    assert finding["pours"] == ["zone"] and finding["area_mm2"] > 7
    r = quality.pour_connections(board, rules)
    assert r["coverage"]["evaluated"] == 1 and not r["unresolved"]
    assert r["findings"][0]["attachment"] == "isolated"
    assert r["findings"][0]["tracks"] == [("t", 0.3)]
    report = _supplied("power", pour_connections=r)
    brief = summarize_review(report)
    assert not brief["failures"] and brief["advisory"] == ["pour_connections"]
    sample = brief["groups"]["pour_connections"]["examples"][0]
    assert sample["layer"] == 2 and sample["attachment"] == "isolated"
    assert sample["tracks"] == [("t", 0.3)]
    assert sample["spokes"] == 0 and sample["settings"] == r["findings"][0]["settings"]
    overrides = {("P", "p"): {"connectMode": "NON_CONNECT"}}
    assert (
        quality.pour_connections(board, rules, pad_bodies=overrides)["findings"] == []
    )
    assert quality.pour_connections(board, {})["unresolved"]
    rules["region"] = [{"Copper Zone": "special"}]
    r = quality.pour_connections(board, rules)
    assert r["unresolved"]
    report.update(
        status="incomplete",
        missing=["pour_connections"],
        advisory=[],
        checks={"pour_connections": r},
    )
    brief = summarize_review(report)
    group = brief["groups"]["pour_connections"]
    assert group["count"] == 0 and group["unresolved"] == 1
    assert group["unresolved_detail"]["examples"][0]["pad"] == pad.identity
    assert "Region-specific" in next(iter(group["unresolved_reasons"]))
    assert (
        brief["requirements"]["pour_connections"]
        == "resolve_attachment_or_rule_selection"
    )


def test_installed_review_example(tmp_path):
    out = tmp_path / "screen"
    run_path(str(EXAMPLES / "review_board.py"))["example"](out)
    result = json.loads((out / "review.json").read_text())
    assert result["checks"]["silk"]["expected"] == 3
    assert not result["failures"] and not result["missing"]
    for file in ("objects.svg", "zones.svg"):
        svg = (out / file).read_text()
        assert 'data-evidence="saved"' in svg and 'data-layer="2"' in svg
        assert all(f'data-source="{uid}"' in svg for uid in ("id105", "id354"))


def test_review_only_preferences_need_no_routing_rules(orbit, tmp_path):
    doc = tmp_path / "DESIGN.md"
    doc.write_text("`@pcb.json`")
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "routingPreferences": {
                    "avoidUnnecessaryBends": False,
                    "avoidAcuteCopperCorners": False,
                },
                "silkscreen": {"editableText": False},
            }
        )
    )
    pcb = Design(Project.read(orbit).streams["orbit.epcb2"].documents())
    pcb.trace("GND", 2, 0.2, [(1, 2), (2, 2), (2.1, 2.1), (3, 2.1)])
    pcb.trace("GND", 2, 0.2, [(3, 1), (4, 1), (3.5, 0.5)])
    before = review_plan(pcb, checks=["routing"])
    after = review_plan(pcb, profile=doc, checks=["routing"])
    assert before["checks"] == after["checks"]
    brief = summarize_review(after)
    assert "digest" not in brief and brief["evidence"] == "plan"
    assert brief["coverage"]["pad_notches"]["source"] == "preview"
    assert brief["groups"] == summarize_review(before)["groups"]
    located = summarize_review(after, sites=True)
    assert located["evidence"] == "plan" and "digest" not in located
    assert located["advisory"] == after["advisory"]
    assert "track_coverage" not in located["sites"]
    for key in ("jogs", "acute_junctions"):
        assert key in before["advisory"] and key not in after["advisory"]
        assert brief["groups"][key]["examples"] and key not in brief["advisory"]
        site = located["sites"][key]["examples"][0]
        assert site["source"] == "centerline" and resolve_site(after, site)
    with pytest.raises(ValueError, match="ordinarySignal"):
        check_intent(doc, orbit, {})


def _resolve(report, pointer):
    value = report
    for token in pointer.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def test_review_summary_cli_matches_sdk_and_default(orbit, tmp_path, capsys):
    labels = tmp_path / "labels.json"
    labels.write_text('[{"layer":4,"text":"ORBIT"}]')
    p = Project.read(orbit)
    args = ["pcb", "review", "--path", str(orbit)]
    for options, status, kwargs in (
        ([], 2, {}),
        (["--plan"], 2, {"plan": True}),
        (["--only", "silk"], 2, {"checks": ["silk"]}),
        (
            ["--only", "silk", "--labels", str(labels)],
            3,
            {"checks": ["silk"], "labels": json.loads(labels.read_text())},
        ),
        (
            ["--only", "routing", "--only", "copper"],
            0,
            {"checks": ["routing", "copper"]},
        ),
    ):
        report = review_project(p, **kwargs)
        assert main(args + options) == status
        full, err = capsys.readouterr()
        assert (
            err == ""
            and full == json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        )
        assert main([*args, *options, "--summary"]) == status
        short, err = capsys.readouterr()
        brief = json.loads(short)
        original = json.loads(full)
        assert err == "" and brief == summarize_review(original)
        assert main([*args, *options, "--summary", "--sites"]) == status
        located, err = capsys.readouterr()
        located = json.loads(located)
        assert err == "" and located == summarize_review(original, sites=True)
        assert located == json.loads(json.dumps(summarize_review(report, sites=True)))
        for family in located.pop("sites").values():
            for site in family["examples"]:
                assert site["report_sha256"] == located["report_sha256"]
                rows = resolve_site(report, site)
                assert len(rows) == site["rows"]
                for index, ptr in enumerate(site["pointers"]):
                    assert _resolve(report, ptr) == rows[index]
        assert located.pop("report_sha256") and located == brief
        assert "checks" not in brief and brief["unmapped"] == []
        for key, value in original.items():
            if key != "checks":
                assert brief[key] == value
        assert set(brief["coverage"]) == set(report["checks"])
        for group in brief["groups"].values():
            (hit,) = group["examples"]
            row = _resolve(original, hit["pointer"])
            assert all(hit[k] == v for k, v in row.items())
        if not options:
            assert "native_ruleSet" in brief["requirements"]["power"]
            sample = brief["groups"]["acute_junctions"]
            assert sample["count"] == 20 and sample["omitted"] == 19
            assert sample["examples"][0]["primitive_ids"] == ["id105", "id354"]
            assert brief["coverage"]["track_coverage"]["traces"] == 152
        if "--labels" in options:
            missing = brief["groups"]["editableText"]["examples"][0]
            assert (missing["layer"], missing["text"]) == (4, "ORBIT")
            assert missing["location_unavailable"]
        if "--plan" in options:
            assert brief["missing"] == ["copper", "power", "expectedLabels"]
            assert "connectivity" not in brief["coverage"]
    assert Project.read(orbit).files == p.files


def test_sites_require_summary_before_reading_project_or_inputs(tmp_path, capsys):
    path = str(tmp_path / "nonexistent")
    assert main(["pcb", "review", "--sites", "--path", path, "--check", path]) == 1
    error = json.loads(capsys.readouterr().out)["error"]
    assert error["message"] == "--sites requires --summary"


def test_exact_junctions_and_bounded_attribution():
    base = {"layer": 1, "net": "N", "xy": [1, 2], "region": "east", "angle": 89.99999}
    shared = [dict(base, primitive_ids=["a", str(i)]) for i in range(10)]
    shared.append(dict(shared[0]))
    rows = shared + [
        dict(shared[0], layer=2),
        dict(shared[0], xy=[1, 2.00000001]),
        dict(shared[0], net="P"),
        dict(shared[0], region="west"),
        dict(shared[0], primitive_ids=["a", "a"]),
        dict(shared[0], primitive_ids=["", "c"]),
        dict(shared[0], net=""),
        dict(base),
    ]
    routing = quality.routing_profile([], shorter_than=0)
    routing["acute_junctions"] = rows
    report = _supplied("routing", routing=routing)
    report.update(status="failed", failures=["shorts"], missing=["power"])
    before = json.dumps(report)
    for limit in (0, 1, 3, 100):
        summary = summarize_review(report, sites=True, examples_per_check=limit)
        assert summary["status"] == "failed" and summary["failures"] == ["shorts"]
        assert summary["advisory"] == ["routing"] and summary["missing"] == ["power"]
        family = summary["sites"]["acute_junctions"]
        assert family["row_count"] == 19 and family["site_count"] == 5
        assert family["unresolved"] == 4
        pointers = family["unresolved_pointers"]
        assert len(pointers) + family["omitted_unresolved"] == 4
        assert [_resolve(report, p) for p in pointers] == rows[15 : 15 + min(4, limit)]
        assert len(family["examples"]) == min(limit, 5) == 5 - family["omitted"]
        if limit:
            hit = family["examples"][0]
            assert hit["rows"] == 11 and hit["region"] == "east"
            assert len(hit["pointers"]) == 4 and hit["omitted_pointers"] == 7
            assert len(hit["primitive_ids"]) == 8 and hit["omitted_primitive_ids"] == 3
            assert hit["min_angle_deg"] == base["angle"]
            assert hit["distance_to_right_angle_deg"] == 90 - base["angle"]
            assert resolve_site(report, hit) == shared
    assert json.dumps(report) == before
    for changed in (
        dict(hit, layer=True),
        dict(hit, xy=[1, 2.00000001]),
        dict(hit, primitive_ids=["a"]),
        dict(hit, region="west"),
        dict(hit, source="post_drill"),
        dict(hit, pointers=hit["pointers"][:-1]),
        dict(hit, pointers=["/checks/routing/acute_junctions/11"]),
        dict(hit, pointers=[]),
        None,
    ):
        with pytest.raises(ValueError):
            resolve_site(report, changed)
    rows[9]["angle"] = 20
    with pytest.raises(ValueError):
        resolve_site(report, hit)
    changed = summarize_review(report, sites=True)["sites"]["acute_junctions"]
    (earliest,) = changed["examples"]
    assert earliest["min_angle_deg"] == 20
    assert earliest["angles_deg"] == [20, *[base["angle"]] * 3]
    assert _resolve(report, earliest["pointers"][0]) == rows[9]
    with pytest.raises(ValueError):
        resolve_site(dict(report, policy={"changed": True}), earliest)
    with pytest.raises(ValueError):
        summarize_review(report, sites=1)


def test_summary_rejects_stale_and_ambiguous_input(orbit, tmp_path, capsys):
    stale = tmp_path / "stale.json"
    stale.write_text('{"project_sha256":"stale"}')
    args = ["pcb", "review", "--path", str(orbit), "--only", "silk"]
    for flag in ([], ["--summary"]):
        assert main([*args, "--check", str(stale), *flag]) == 1
        assert json.loads(capsys.readouterr().out)["error"]["code"] == "STALE_COPPER"
    manifest = json.loads(orbit.read_text())
    manifest["profile"]["boards"]["other"] = {"uuid": "other", "title": "Other"}
    orbit.write_text(json.dumps(manifest))
    assert main([*args, "--summary"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "INVALID_PROJECT"
    assert main([*args, "--summary", "--board", "b"]) == 2
    assert json.loads(capsys.readouterr().out)["board"] == "b"


def test_summary_unknown_shapes_and_invalid_limits(orbit):
    report = review_project(orbit, checks=["routing"])
    report["checks"]["new~/check"] = {"future": [1]}
    report["checks"]["pad_entries"]["findings"] = [None]
    brief = summarize_review(report)
    assert set(brief["unmapped"]) == {"/checks/new~0~1check", "/checks/pad_entries"}
    assert all(_resolve(report, path) for path in brief["unmapped"])
    assert "acute_junctions" in brief["groups"]
    for limit in (-1, True, 0.5, "1"):
        with pytest.raises(ValueError):
            summarize_review(report, examples_per_check=limit)
    for bad in (
        None,
        {},
        brief,
        dict(report, checks=[]),
        dict(report, missing="power"),
    ):
        with pytest.raises(ValueError):
            summarize_review(bad)


@pytest.mark.parametrize(
    "row",
    [
        None,
        {"reason": "unsupported"},
        {"kind": "future"},
        {"attachment": "unknown"},
        {"primitive_ids": []},
        {"xy": [10**340, 1]},
        {"xy": [True, 1]},
        {"xy": [float("nan"), 1]},
    ],
)
def test_summary_unrecognized_finding_cannot_establish_a_jog(row):
    report = _supplied(
        "routing", jogs={"coverage": {}, "findings": [row], "unresolved": []}
    )
    brief = summarize_review(report)
    assert brief["unmapped"] == ["/checks/jogs"]
    assert "jogs" not in brief["groups"]


def test_summary_reason_only_unresolved_rows_are_not_findings():
    report = _supplied(
        "routing",
        jogs={
            "coverage": {},
            "findings": [],
            "unresolved": [{"reason": "unsupported"}],
        },
    )
    report.update(status="incomplete", advisory=[], missing=["jogs"])
    brief = summarize_review(report)
    group = brief["groups"]["jogs"]
    assert group["count"] == 0 and group["unresolved_reasons"] == {"unsupported": 1}
    hit = group["unresolved_detail"]["examples"][0]
    assert _resolve(report, hit["pointer"]) == {"reason": "unsupported"}
    assert hit["location_unavailable"]


def test_summary_counts_audit_families_and_preserves_partial_results():
    failures = {
        "shorts": [("a", "b")],
        "disconnected": {"USB/~D": [["a", "b"], ["c"]]},
        "isolated_fills": [("G", ["fill"])],
        "open_ends": [("G", 7, (8, 9))],
        "point_contacts": [("a", "c", 2, [8, 9])],
        "inside_drill": ["t1", "t2"],
    }
    report = _supplied("copper", connectivity=failures)
    report.update(status="failed", failures=list(failures), advisory=[])
    brief = summarize_review(report)
    for name, rows in failures.items():
        group = brief["groups"][name]
        assert group["count"] == len(rows)
        hit = group["examples"][0]
        assert _resolve(report, hit["pointer"]) == (
            rows["USB/~D"] if name == "disconnected" else rows[0]
        )
    assert brief["groups"]["point_contacts"]["examples"][0]["xy"] == [8, 9]
    assert brief["groups"]["inside_drill"]["examples"][0]["primitive_ids"] == ["t1"]
    failures["open_ends"] = None
    report["failures"].remove("open_ends")
    report["missing"].append("open_ends")
    zero = summarize_review(report, examples_per_check=0)
    assert (
        zero["failures"] == report["failures"] and zero["missing"] == report["missing"]
    )
    assert zero["unmapped"] == ["/checks/connectivity/open_ends"]
    assert zero["groups"]["inside_drill"]["omitted"] == 2
    assert all(not group["examples"] for group in zero["groups"].values())


def test_summary_groups_by_layer_net_and_region_before_repeating():
    rows = []
    report = _supplied(
        "routing", jogs={"findings": rows, "coverage": {}, "unresolved": []}
    )
    for layer, net, region, uid, x in (
        (2, "A", "west", "z", 5),
        (1, "B", "west", "b", 5),
        (1, "A", "east", "a", 5),
        (1, "A", "west", "w", 5),
        (2, "A", "west", "x", 500),
    ):
        rows.append(
            {
                "layer": layer,
                "net": net,
                "region": region,
                "primitive_ids": [uid],
                "xy": (x, 0),
            }
        )
    for _ in range(2):
        group = summarize_review(report, examples_per_check=5)["groups"]["jogs"]
        assert (group["groups"], group["group_count"]) == (4, 2)
        hits = group["examples"]
        assert [hit["primitive_ids"][0] for hit in hits] == ["x", "a", "w", "b", "z"]
        assert all(_resolve(report, hit["pointer"])["xy"] == hit["xy"] for hit in hits)
        rows.reverse()
    rows[0]["primitive_ids"] = [str(i) for i in range(100)]
    sample = summarize_review(report)["groups"]["jogs"]["examples"][0]
    assert len(sample["primitive_ids"]) + sample["omitted"]["primitive_ids"] == 100


def test_summary_covered_trace_still_needs_continuity_after_refill():
    trace = Trace("V", 2, 0.2, (1, 1), (3, 1), "feed")
    pads = []
    for pin, xy in enumerate((trace.a, trace.b), 1):
        land = Point(xy).buffer(0.3)
        pads.append(Pad("J", str(pin), "V", (2,), xy, land, land, Point(), False))
    board = CopperBoard(pads, [trace], [], [("V", 2, box(0, 0, 4, 2))], box(0, 0, 5, 3))
    report = _supplied("copper", track_coverage=quality.track_coverage(board))
    group = summarize_review(report)["groups"]["track_coverage"]
    hit = group["examples"][0]
    assert hit["primitive_ids"] == ["feed"]
    assert hit["coverage"]["traces"] == hit["coverage"]["covered"] == 1
    assert group["follow_up"] == "refill_and_check_continuity_if_changed"
    assert not replace(board, zones=[]).audit()["disconnected"]
    assert "V" in replace(board, traces=[], zones=[]).audit()["disconnected"]
