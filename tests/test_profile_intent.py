import json
from copy import deepcopy

import pytest
from coppertoys.profiles import check_intent
from test_pcb import board, row, rule


def _proofs():
    return dict.fromkeys(
        [
            "fixedConnectors",
            "mountingHoles",
            "keepouts",
            "fabrication",
            "powerIntegrity",
            "returnPath",
            "componentHoles",
            "outline",
        ],
        True,
    )


def test_hard_constraints_before_ranking(tmp_path, monkeypatch):
    p = board(
        tmp_path / "b",
        row("NET", ("SIG",)),
        rule(
            "TRACK",
            "t",
            track={
                "content": [{"layerId": 1, "stroMin": 4, "stroDef": 8, "stroMax": 20}]
            },
        ),
        rule(
            "RADIUS",
            "v",
            minRadius=8,
            defRadius=10,
            maxRadius=16,
            minInner=5,
            defInner=6,
            maxInner=9,
        ),
        rule(
            "TRACK",
            "r",
            "NORMAL",
            track={
                "content": [{"layerId": 1, "stroMin": 8, "stroDef": 8, "stroMax": 12}]
            },
        ),
        row("REGION", "R", name="R"),
        row(
            "RULE_SELECTOR",
            (["REGION", "R"],),
            ruleOrder=1,
            ruleKeyValue={"TRACK": "r"},
        ),
    )
    md = tmp_path / "DESIGN.md"
    md.write_text("`@pcb.json`")
    policy = {
        "format": "easyeda.pcb-intent.v1",
        "outline": "variable",
        "ordinarySignal": {"preferredWidthMil": 10, "escapeWidthMil": 6},
        "rankFeasibleLayoutsBy": [
            "larger-electrical-margin",
            "smaller-area-if-outline-is-variable",
        ],
    }

    def run(*, explain=False):
        (tmp_path / "pcb.json").write_text(json.dumps(policy))
        return check_intent(md, p.manifest, inputs, explain=explain)

    def option(name, area, margin):
        return {
            "name": name,
            "verified": _proofs(),
            "routes": [
                {
                    "net": "SIG",
                    "layer": 1,
                    "regions": [],
                    "widthMil": 6,
                    "escape": True,
                    "restored": True,
                    "via": {
                        "type": "through",
                        "span": [1, 2],
                        "outerMil": 20,
                        "drillMil": 12,
                    },
                }
            ],
            "measurements": {"areaMm2": area, "electricalMargin": margin},
        }

    a, b, c = option("A", 30, 2), option("B", 25, 1), option("C", 10, 4)
    c["verified"]["returnPath"] = False
    inputs = {"digest": p.digest, "adjustableOutline": True, "candidates": [a, b, c]}
    original = run()
    assert original["ranking"] == ["A", "B"]
    policy["routingPreferences"] = {"style": "rounded-45-90", "minimumRadiusMm": 0.5}
    rounded = run()
    for key in ("candidates", "ranking", "rules", "metrics"):
        assert rounded[key] == original[key]
    del policy["routingPreferences"]
    policy["rankFeasibleLayoutsBy"].reverse()
    assert run()["ranking"] == ["B", "A"]
    inputs["adjustableOutline"] = False
    assert run()["ranking"] == ["A", "B"]
    a["routes"][0]["regions"] = ["R"]
    b["routes"][0]["restored"] = False
    assert run()["ranking"] == []
    b["routes"][0]["restored"] = True
    b["routes"][0]["via"]["type"] = "blind"
    assert "unsupported via span" in run()["candidates"]["B"]["failures"]
    c["verified"].pop("powerIntegrity")
    assert run()["status"] == "incomplete"
    a["routes"] = 1000 * [deepcopy(a["routes"][0])]
    default = run()
    assert len(default["rules"]) == 2

    from coppertoys.profiles import intent

    calls = []
    resolve = intent.inspect_rules

    def count(*args, **kwargs):
        calls.append(args[1:4])
        return resolve(*args, **kwargs)

    monkeypatch.setattr(intent, "inspect_rules", count)
    explained = run(explain=True)
    assert calls == [("SIG", None, ("R",)), ("SIG", None, ())]
    groups = {
        name: item.pop("comparison") for name, item in explained["candidates"].items()
    }
    assert explained == default
    (inside,) = [r for r in groups["A"] if r.get("rule") == "TRACK"]
    assert inside == {
        "candidate": "A",
        "route": 0,
        "context": 0,
        "field": "widthMil",
        "observed": 6,
        "unit": "mil",
        "minimum": 8,
        "maximum": 12,
        "source": "submitted_facts",
        "rule_source": "saved",
        "rule": "TRACK",
        "kind": "limit",
        "relation": "below_minimum",
        "count": 1000,
    }
    (outside,) = [r for r in groups["B"] if r.get("rule") == "TRACK"]
    assert outside["minimum"] == 4 and outside["relation"] == "within_limits"
    assert explained["rules"][outside["context"]]["scope"]["regions"] == []
    via = {r["field"]: r for r in groups["B"] if r.get("rule") == "RADIUS"}
    assert via["outerMil"]["minimum"] == 16 and via["drillMil"]["maximum"] == 18
    assert any(
        r["field"] == "via.type" and r["observed"] == "blind" for r in groups["B"]
    )
    (proof,) = [r for r in groups["C"] if r["field"] == "verified.returnPath"]
    assert proof["source"] == "submitted_assertion" and proof["observed"] is False
    assert proof["route"] is proof["context"] is None
    assert not any("effective" in r or "rules" in r for r in groups["A"])

    inputs["digest"] = "stale"
    with pytest.raises(ValueError, match="Stale candidate measurements"):
        run(explain=True)
    assert len(calls) == 2


def test_project_proofs_and_mounted_side(tmp_path):
    p = board(
        tmp_path / "b",
        row("NET", ("SIG",)),
        rule(
            "TRACK",
            "t",
            track={
                "content": [{"layerId": 1, "stroMin": 4, "stroDef": 8, "stroMax": 20}]
            },
        ),
    )
    md = tmp_path / "DESIGN.md"
    md.write_text("`@pcb.json`")
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "ordinarySignal": {"preferredWidthMil": 10, "escapeWidthMil": 6},
                "layerRolesTopToBottom": ["signals", "GND"],
                "requiresProjectRules": [
                    "controlled-impedance",
                    "differential-pair",
                    "matched-length",
                    "power",
                ],
                "silkscreen": {
                    "fontFamily": "JetBrains Mono",
                    "fontWeight": 700,
                    "readingSide": "mounted-side",
                },
            }
        )
    )
    candidate = {
        "name": "prototype",
        "verified": {
            "fixedConnectors": False,
            "outline": False,
            "keepouts": False,
            "mountingHoles": False,
            "returnPath": False,
        },
        "silkscreen": {
            "fontFamily": "Arial",
            "fontWeight": 400,
            "bottomMirrored": False,
        },
        "layerRolesTopToBottom": ["signals", "GND"],
        "routes": [{"net": "SIG", "regions": [], "layer": 1, "widthMil": 8}],
    }
    facts = {"digest": p.digest, "candidates": [candidate]}
    report = check_intent(md, p.manifest, facts)
    assert report["status"] == "incomplete" and not report["ranking"]
    row_result = report["candidates"]["prototype"]
    assert set(row_result["failures"]) == {
        "fixedConnectors",
        "keepouts",
        "mountingHoles",
        "returnPath",
        "outline",
        "bottom mirroring",
    }
    assert {
        "controlled-impedance",
        "power",
        "differential-pair",
        "matched-length",
        "fabrication",
    } <= set(row_result["missing"])
    assert set(row_result["preferences"]) == {
        "silkscreen fontFamily",
        "silkscreen fontWeight",
        "below preferred width",
    }
    for value, relation in ((False, "different"), (True, "equal"), (None, "unknown")):
        if value is None:
            del candidate["silkscreen"]["bottomMirrored"]
        else:
            candidate["silkscreen"]["bottomMirrored"] = value
        default = check_intent(md, p.manifest, facts)
        explained = check_intent(md, p.manifest, facts, explain=True)
        result = explained["candidates"]["prototype"]
        (assertion,) = [
            r
            for r in result.pop("comparison")
            if r["field"] == "silkscreen.bottomMirrored"
        ]
        assert explained == default
        assert assertion["source"] == "submitted_assertion"
        assert assertion["relation"] == relation
        assert assertion["observed"] is value
        assert ("bottom mirroring" in result["missing"]) is (value is None)
        assert ("bottom mirroring" in result["failures"]) is (value is False)


def _rank_widths(tmp_path, records, routes, *, explain=False):
    pcb = board(
        tmp_path / "board",
        row("NET", ("SIG",)),
        rule(
            "TRACK",
            "general",
            track={
                "content": [{"layerId": 1, "stroMin": 4, "stroDef": 8, "stroMax": 20}]
            },
        ),
        *records,
    )
    md = tmp_path / "DESIGN.md"
    md.write_text("`@pcb.json`")
    (tmp_path / "pcb.json").write_text(
        json.dumps(
            {
                "format": "easyeda.pcb-intent.v1",
                "ordinarySignal": {"preferredWidthMil": 10, "escapeWidthMil": 6},
            }
        )
    )
    escape = {
        "net": "SIG",
        "regions": [],
        "layer": 1,
        "widthMil": 6,
        "escape": True,
        "restored": True,
        "verified": {"pairs": True, "equal_length": True},
    }
    return check_intent(
        md,
        pcb.manifest,
        {
            "digest": pcb.digest,
            "candidates": [
                {"name": name, "verified": _proofs(), "routes": [escape | settings]}
                for name, settings in routes.items()
            ],
        },
        explain=explain,
    )


def test_region_identity_before_ranking(tmp_path):
    report = _rank_widths(
        tmp_path,
        [
            row("REGION", "R1", name="escape"),
            rule(
                "TRACK",
                "local",
                "NORMAL",
                track={
                    "content": [
                        {"layerId": 1, "stroMin": 8, "stroDef": 8, "stroMax": 12}
                    ]
                },
            ),
            row(
                "RULE_SELECTOR",
                (["REGION", "R1"],),
                ruleOrder=1,
                ruleKeyValue={"TRACK": "local"},
            ),
        ],
        {
            "id": {"regions": ["R1"]},
            "name": {"regions": ["escape"]},
            "both": {"regions": ["R1", "escape"]},
            "outside": {},
        },
    )
    assert report["ranking"] == ["outside"]
    for name in ("id", "name", "both"):
        assert report["candidates"][name]["failures"] == ["effective trace width"]
    assert len(report["rules"]) == 2


def test_declared_pair_width_before_ranking(tmp_path):
    report = _rank_widths(
        tmp_path,
        [
            rule(
                "DIFFER_ENTAIL",
                "usb",
                differPairLenTolerMax=2,
                spacing={"content": [{"layerId": 1, "spacMin": 6, "spacDef": 7}]},
                stroWidth={
                    "content": [
                        {"layerId": 1, "stroMin": 8, "stroDef": 10, "stroMax": 12},
                        {"layerId": 2, "stroMin": 6, "stroDef": 8, "stroMax": 10},
                    ]
                },
            ),
            rule("NET_LENGTH_TOLERANCE", "length", netLengthTolerance=10),
        ],
        {
            "narrow": {"net": "D+", "peer": "D-"},
            "wide": {"net": "D-", "widthMil": 14},
            "limit": {"net": "D+", "widthMil": 8},
            "bottom": {"net": "D-", "layer": 2},
            "ordinary": {},
        },
        explain=True,
    )
    assert report["ranking"] == ["limit", "bottom", "ordinary"]
    (wide,) = [
        r
        for r in report["candidates"]["wide"]["comparison"]
        if r.get("rule") == "DIFFER_ENTAIL"
    ]
    assert wide["maximum"] == 12 and wide["relation"] == "above_maximum"
    for name in ("narrow", "wide"):
        assert "differential pair width" in report["candidates"][name]["failures"]


def test_declared_pair_rule_is_independent_of_route_peer_and_length_group(tmp_path):
    def pair_rule(name, state, minimum):
        return rule(
            "DIFFER_ENTAIL",
            name,
            state,
            differPairLenTolerMax=2,
            spacing={"content": [{"layerId": 1, "spacMin": 6, "spacDef": 7}]},
            stroWidth={
                "content": [
                    {"layerId": 1, "stroMin": minimum, "stroDef": 10, "stroMax": 12}
                ]
            },
        )

    records = [
        pair_rule("general", "DEFAULT", 4),
        pair_rule("usb-only", "NORMAL", 8),
        row(
            "RULE_SELECTOR",
            (["NET_TO_NET", "D+", "D-"],),
            ruleOrder=1,
            ruleKeyValue={"DIFFER_ENTAIL": "usb-only"},
        ),
        rule(
            "RADIUS",
            "via",
            minRadius=8,
            defRadius=10,
            maxRadius=16,
            minInner=5,
            defInner=6,
            maxInner=9,
        ),
    ]
    routes = {
        "other-peer": {
            "net": "D+",
            "peer": "SIG",
            "via": {"span": [1, 2], "type": "through", "outerMil": 20, "drillMil": 12},
        },
        "no-peer": {"net": "D+"},
    }
    for directory in ("default", "explained"):
        (tmp_path / directory).mkdir()
    default = _rank_widths(tmp_path / "default", records, routes)
    report = _rank_widths(tmp_path / "explained", records, routes, explain=True)
    assert report["status"] == "incomplete" and report["ranking"] == []
    assert report["rules"][0]["effective"]["DIFFER_ENTAIL"]["rule"] == "general"
    for name, candidate in report["candidates"].items():
        rows = candidate.pop("comparison")
        assert "differential pair width" in candidate["failures"]
        (width,) = [r for r in rows if r.get("rule") == "DIFFER_ENTAIL"]
        assert width["relation"] == "below_minimum" and width["minimum"] == 8
        context = report["rules"][width["context"]]
        assert any(issue.get("group") == "group" for issue in context["unresolved"])
        assert width["pair"] == "USB"
        pair = context.pop("pairs")[width["pair"]]
        assert pair["nets"] == ["D+", "D-"]
        assert pair["rule"]["rule"] == "usb-only"
        assert pair["rule"]["selectors"][0]["type"] == "RULE_SELECTOR"
        assert pair["rule"]["candidates"][0]["scope"] == ["NET_TO_NET", "D+", "D-"]
        sizes = {r["field"]: r for r in rows if r.get("rule") in ("TRACK", "RADIUS")}
        assert sizes["widthMil"]["minimum"] == 4
        if name == "other-peer":
            assert (
                sizes["outerMil"]["minimum"] == 16
                and sizes["drillMil"]["minimum"] == 10
            )
        assert all(r["relation"] == "within_limits" for r in sizes.values())
    assert report == default


def test_ambiguous_region_does_not_rank(tmp_path):
    report = _rank_widths(
        tmp_path,
        [
            row("REGION", "R1", name="same"),
            row("REGION", "R2", name="same"),
            row("REGION", "R3", name="R2"),
        ],
        {
            "name": {"regions": ["same"]},
            "collision": {"regions": ["R2"]},
            "outside": {},
        },
        explain=True,
    )
    assert report["ranking"] == ["outside"] and report["status"] == "incomplete"
    for label in ("name", "collision"):
        assert "ambiguous region" in report["candidates"][label]["missing"]
        (width,) = [
            r
            for r in report["candidates"][label]["comparison"]
            if r.get("rule") == "TRACK"
        ]
        assert width["context"] is None and width["missing"] == "ambiguous region"
        assert width["relation"] == "unknown" and "minimum" not in width


def test_ambiguous_selector_cannot_supply_a_default(tmp_path):
    result = _rank_widths(
        tmp_path,
        [
            row("REGION", "R1", name="shared"),
            row("REGION", "R2", name="shared"),
            row(
                "RULE_SELECTOR",
                (["REGION", "shared"],),
                ruleOrder=1,
                ruleKeyValue={"TRACK": "other"},
            ),
        ],
        {"inside": {"regions": ["R1"]}, "outside": {}},
        explain=True,
    )
    (width,) = [
        r
        for r in result["candidates"]["inside"]["comparison"]
        if r.get("rule") == "TRACK"
    ]
    assert width["relation"] == "unknown" and "minimum" not in width
    assert result["ranking"] == ["outside"]
    assert result["status"] == "incomplete"
    assert result["rules"][0]["unresolved"][0]["reason"] == "ambiguous selector region"


def test_missing_peer_does_not_fall_back_to_board_default(tmp_path):
    report = _rank_widths(
        tmp_path,
        [
            row("NET", ("OTHER",)),
            rule(
                "TRACK",
                "pair",
                "NORMAL",
                track={
                    "content": [
                        {"layerId": 1, "stroMin": 9, "stroDef": 10, "stroMax": 12}
                    ]
                },
            ),
            row(
                "RULE_SELECTOR",
                (["NET_TO_NET", "SIG", "OTHER"],),
                ruleOrder=1,
                ruleKeyValue={"TRACK": "pair"},
            ),
        ],
        {"unknown": {}, "known": {"peer": "OTHER"}},
        explain=True,
    )
    assert report["status"] == "incomplete" and not report["ranking"]
    widths = {
        name: item
        for name, candidate in report["candidates"].items()
        for item in candidate["comparison"]
        if item.get("rule") == "TRACK"
    }
    assert widths["unknown"]["relation"] == "unknown"
    assert "minimum" not in widths["unknown"]
    assert report["rules"][widths["unknown"]["context"]]["unresolved"][0]["scope"] == [
        "NET_TO_NET",
        "SIG",
        "OTHER",
    ]
    assert (
        widths["known"]["minimum"] == 9
        and widths["known"]["relation"] == "below_minimum"
    )


def test_scoped_limits_and_preferences_do_not_change_with_reminders(tmp_path):
    pcb = board(
        tmp_path / "board",
        row("NET", ("SIG",)),
        row("NET", ("RF",)),
        rule(
            "TRACK",
            "general",
            track={
                "content": [{"layerId": 1, "stroMin": 4, "stroDef": 8, "stroMax": 20}]
            },
        ),
    )
    md = tmp_path / "DESIGN.md"
    md.write_text("`@pcb.json`")
    policy = {
        "format": "easyeda.pcb-intent.v1",
        "ordinarySignal": {"preferredWidthMil": 10, "escapeWidthMil": 6},
        "specialNets": {"RF": {"kind": "rf", "minimumWidthMil": 7, "impedanceOhm": 50}},
    }
    signal = {"net": "SIG", "layer": 1, "regions": [], "widthMil": 6}
    routes = [
        signal,
        signal | {"widthMil": 10},
        signal,
        signal | {"net": "RF", "verified": {"impedanceOhm": 50}},
        signal | {"layer": 3, "via": {"type": "through", "span": [1, 3]}},
        {
            "net": "SIG",
            "layer": 1,
            "widthMil": 6,
            "via": {"outerMil": 20, "drillMil": 12},
        },
    ]
    facts = {
        "digest": pcb.digest,
        "candidates": [
            {"name": "A", "routes": routes, "verified": _proofs()},
            {
                "name": "B",
                "routes": [signal, routes[3] | {"widthMil": 7}],
                "verified": _proofs(),
            },
        ],
    }

    def run(remind):
        policy["routingPreferences"] = {"avoidUnnecessaryBends": remind}
        (tmp_path / "pcb.json").write_text(json.dumps(policy))
        return check_intent(md, pcb.manifest, facts, explain=True)

    report = run(True)
    assert report["candidates"] == run(False)["candidates"]
    assert report["ranking"] == ["B"]
    assert report["candidates"]["B"]["preferences"] == ["below preferred width"]
    a = report["candidates"]["A"]
    assert {"RF minimum width", "disabled layer", "unsupported via span"} <= set(
        a["failures"]
    )
    rows = a["comparison"]
    widths = [
        r for r in rows if r.get("rule") == "preferredWidthMil" and r["context"] == 0
    ]
    assert [(r["kind"], r["observed"], r["route"], r["count"]) for r in widths] == [
        ("preference", 6, 0, 2),
        ("preference", 10, 1, 1),
    ]
    rf = [r for r in rows if r["route"] == 3]
    assert all(r["kind"] != "preference" for r in rf)
    assert any(
        r.get("rule") == "minimumWidthMil" and r["relation"] == "below_minimum"
        for r in rf
    )
    assert any(
        r["source"] == "submitted_assertion"
        and r["unit"] == "ohm"
        and r["observed"] == 50
        for r in rf
    )
    assert any(r["field"] == "via.span" and r["target"] == [1, 2] for r in rows)
    assert any(r["field"] == "layer" and r["observed"] == 3 for r in rows)
    unresolved = [r for r in rows if r["route"] == 5]
    assert {r["field"] for r in unresolved} == {"widthMil", "outerMil", "drillMil"}
    assert all(
        r["context"] is None
        and r["missing"] == "net and region coverage"
        and r["scope"]["regions"] is None
        and "minimum" not in r
        for r in unresolved
    )
