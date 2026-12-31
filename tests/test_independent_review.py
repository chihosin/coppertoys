"""Offline route decisions stay bound to the same source and exact path."""

import itertools
import json
import re
from copy import deepcopy

import pytest
from coppertoys.independent_review import (
    build_review_packet,
    reconcile_review,
    render_review_html,
)

STAMP = "2026-01-01T00:00:00.000Z"


def sample():
    points = [[0, 1], [1, 1], [2, 2], [3, 2], [4, 2], [5, 2]]
    context = [
        {"id": str(i), "a": a, "b": b, "width": 0.14}
        for i, (a, b) in enumerate(itertools.pairwise(points))
    ]
    board = {
        "project": "Demo",
        "board": "Board",
        "pcb": "PCB",
        "revision": "a" * 64,
        "check": None,
        "layers": [{"id": 1, "name": "Top"}, {"id": 2, "name": "Bottom"}],
        "edge": "M0 0H6V4H0Z",
        "bounds": [0, 0, 6, 4],
        "features": [
            ["line", "N", [1], s["id"], s["b"], s["a"], s["width"]] for s in context
        ]
        + [
            ["fixed", "R", [1], "patch", [3, 1], "M2 0H4V1H2Z", [2, 0, 4, 1]],
            ["via", "G", [1, 2], "v", [2, 3], 0.4, 0.2],
        ],
    }
    case = {
        "project": "Demo",
        "net": "N",
        "layer": 1,
        "spacing": [0.15, 0.2, 0.2],
        "lines": deepcopy(context[1:-1]),
        "context": context,
        "terminals": [[], []],
        "constraints": "Avoid the neighboring plane.",
    }
    return {"Demo": board}, [case]


def response(packet):
    records = []
    for case in packet["cases"]:
        b = packet["boards"][case["project"]]
        records.append(
            {
                "id": case["id"],
                "project": case["project"],
                "board": b["board"],
                "pcb": b["pcb"],
                "project_sha256": b["revision"],
                "check_sha256": b["check"],
                "lines_mm": deepcopy(case["lines"]),
                "layer": case["layer"],
                "net": case["net"],
                "status": "confirmed",
                "alternative_mm": None,
                "annotation": {
                    "decision": "retain",
                    "reason": "Keep length.",
                    "scope": "exact",
                    "alternative": "no",
                    "special": False,
                    "proposal": "",
                    "reroute": "",
                    "goal": "",
                    "relatedLayers": "",
                    "protectedNets": "",
                    "movable": "",
                    "joined": False,
                    "bends": [],
                    "confirmedAt": STAMP,
                },
            }
        )
    return {
        "format": "coppertoys-independent-review/2",
        "batch": packet["batch"],
        "reviewer": "R",
        "current": 0,
        "exportedAt": STAMP,
        "confirmed": len(records),
        "units": "mm",
        "view": "top_xy_y_down",
        "records": records,
    }


def test_packet_and_html():
    boards, cases = sample()
    cases[0]["constraints"] = "</script><script>alert(1)</script>"
    packet = build_review_packet(boards, cases)
    assert packet["cases"][0]["points"] == [[1, 1], [2, 2], [3, 2], [4, 2]]
    page = render_review_html(packet)
    data = re.search(
        '<script type="application/json" id="dataset">(.*?)</script>', page
    )
    assert data and json.loads(data.group(1)) == packet
    assert "</script><script>alert" not in page
    assert "connect-src 'none'" in page
    for key in [
        "advice",
        "recommendation",
        "ranking",
        "verdict",
        "score",
        "prediction",
    ]:
        assert f'"{key}":' not in page
    assert packet == build_review_packet(boards, cases)
    cases[0]["constraints"] = "New limit."
    changed = build_review_packet(boards, cases)
    assert packet["cases"][0]["id"] != changed["cases"][0]["id"]
    boards["Demo"]["revision"] = "b" * 64
    assert changed["batch"] != build_review_packet(boards, cases)["batch"]
    packet["cases"][0]["points"].reverse()
    with pytest.raises(ValueError, match="Packet changed"):
        render_review_html(packet)


@pytest.mark.parametrize(
    "fault",
    [
        "extra",
        "order",
        "net",
        "width",
        "dup",
        "gap",
        "zone",
        "ambiguous",
        "unknown",
        "digest",
    ],
)
def test_bad_sources(fault):
    boards, cases = sample()
    c = cases[0]
    b = boards["Demo"]
    if fault == "extra":
        c["advice"] = "retain"
    elif fault == "order":
        c["lines"].reverse()
    elif fault == "net":
        c["net"] = "P"
    elif fault == "width":
        c["context"][1]["width"] = 0.13
    elif fault == "dup":
        cases.append(c)
    elif fault == "gap":
        c["context"].pop(2)
    elif fault == "zone":
        b["features"][-2][0] = "zone"
    elif fault == "ambiguous":
        b["features"].append(b["features"][0])
    elif fault == "unknown":
        b["features"][0][2] = [3]
    else:
        b["revision"] = ""
    with pytest.raises(ValueError):
        build_review_packet(boards, cases)


def test_same_coordinates_across_copies_and_reversed_splits():
    boards, cases = sample()
    copied = deepcopy(boards["Demo"])
    copied.update(project="Copy", revision="b" * 64)
    copied["features"] = [
        ["line", "P", [2], "X", [4, 2], [2, 2], 0.14],
        ["line", "P", [2], "Y", [2, 2], [1, 1], 0.14],
    ]
    boards["Copy"] = copied
    cases.append(
        {
            "project": "Copy",
            "net": "P",
            "layer": 2,
            "spacing": [0.1] * 3,
            "terminals": [[], []],
            "lines": [
                {"id": f[3], "a": f[4], "b": f[5], "width": f[6]}
                for f in copied["features"]
            ],
        }
    )
    packet = build_review_packet(boards, cases)
    returned = response(packet)
    ids = [c["id"] for c in packet["cases"]]
    result = reconcile_review(packet, json.dumps(returned))
    assert result["eligible"] == ids[:1]
    assert result["duplicate"] == ids[1:]
    second = returned["records"][1]
    second["annotation"].update(
        decision="remove", alternative="yes", joined=True, bends=[[3, 1]]
    )
    second["alternative_mm"] = [[4, 2], [3, 1], [1, 1]]
    result = reconcile_review(packet, returned)
    assert not result["eligible"] and result["conflict"] == ids
    second["alternative_mm"][0] = [3, 1]
    with pytest.raises(ValueError):
        reconcile_review(packet, returned)


def test_exclusions_do_not_rewrite_labels():
    boards, cases = sample()
    cases = [dict(cases[0], constraints=str(i), special=i == 4) for i in range(8)]
    packet = build_review_packet(boards, cases)
    returned = response(packet)
    rows = returned["records"]
    ids = [r["id"] for r in rows]
    returned["confirmed"] = 6
    rows[0]["status"] = "pending"
    rows[0]["annotation"].update(
        confirmedAt=None, decision="", reason="", scope="", alternative=""
    )
    rows[1]["status"] = "draft"
    rows[1]["annotation"]["confirmedAt"] = None
    rows[2]["annotation"]["decision"] = "unsure"
    rows[3]["annotation"]["scope"] = "changed"
    rows[5]["annotation"]["special"] = True
    rows[6]["annotation"].update(
        reroute="yes",
        goal="Avoid coupling",
        relatedLayers="1 and 2",
        protectedNets="N",
        movable="Lead-in",
    )
    raw = deepcopy(returned)
    result = reconcile_review(packet, returned)
    assert returned == raw
    assert result["pending"] == [ids[0]]
    assert result["draft"] == [ids[1]]
    assert result["uncertain"] == [ids[2]]
    assert result["scope_mismatch"] == [ids[3]]
    assert result["special"] == ids[4:6]
    assert result["reroute"] == [ids[6]]
    assert result["eligible"] == ids[7:]
    rows.reverse()
    with pytest.raises(ValueError):
        reconcile_review(packet, returned)


@pytest.mark.parametrize(
    ("target", "key", "value"),
    [
        ("file", "batch", "bad"),
        ("file", "reviewer", " "),
        ("file", "current", False),
        ("file", "confirmed", True),
        ("file", "units", "mil"),
        ("file", "records", []),
        ("file", "view", "bottom"),
        ("file", "exportedAt", "2025-01-01T00:00:00.000Z"),
        ("row", "board", "Other"),
        ("row", "id", "bad"),
        ("row", "project_sha256", "b" * 64),
        ("row", "status", "draft"),
        ("row", "layer", True),
        ("row", "extra", "value"),
        ("answer", "decision", "remove"),
        ("answer", "confirmedAt", "2026-02-30T00:00:00.000Z"),
        ("answer", "reason", "  "),
        ("answer", "joined", 0),
        ("answer", "special", 1),
        ("answer", "bends", [[float("nan"), 1]]),
        ("answer", "bends", [[1, 2]]),
        ("answer", "reroute", "yes"),
        ("answer", "alternative", "yes"),
        ("answer", "scope", "yes"),
        ("answer", "decision", "keep"),
    ],
)
def test_reject_malformed_return(target, key, value):
    packet = build_review_packet(*sample())
    data = response(packet)
    row = data["records"][0]
    {"file": data, "row": row, "answer": row["annotation"]}[target][key] = value
    with pytest.raises(ValueError):
        reconcile_review(packet, data)


def test_duplicate_key_and_source_tampering():
    packet = build_review_packet(*sample())
    data = response(packet)
    with pytest.raises(ValueError, match="Duplicate"):
        reconcile_review(packet, '{"current":0,' + json.dumps(data)[1:])
    data["records"][0]["lines_mm"][0]["a"][0] = True
    with pytest.raises(ValueError):
        reconcile_review(packet, data)
    packet["boards"]["Demo"]["features"][-1][5] = 0.5
    with pytest.raises(ValueError, match="Packet changed"):
        reconcile_review(packet, data)
