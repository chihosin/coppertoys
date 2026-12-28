import json
from copy import deepcopy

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


def test_hard_constraints_before_ranking(tmp_path):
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

    def run():
        (tmp_path / "pcb.json").write_text(json.dumps(policy))
        return check_intent(md, p.manifest, inputs)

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
    assert run()["ranking"] == ["A", "B"]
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
    assert len(run()["rules"]) == 2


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


def _rank_widths(tmp_path, records, routes):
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
    )
    assert report["ranking"] == ["limit", "bottom", "ordinary"]
    for name in ("narrow", "wide"):
        assert "differential pair width" in report["candidates"][name]["failures"]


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
    )
    assert report["ranking"] == ["outside"] and report["status"] == "incomplete"
    for label in ("name", "collision"):
        assert "ambiguous region" in report["candidates"][label]["missing"]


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
    )
    assert result["ranking"] == ["outside"]
    assert result["status"] == "incomplete"
    assert result["rules"][0]["unresolved"][0]["reason"] == "ambiguous selector region"
