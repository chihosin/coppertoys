"""Prepare offline route reviews and reconcile annotations against the frozen packet."""

import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from importlib.resources import files

_FORMAT = "coppertoys-independent-review/2"
_CASE = "project net layer lines spacing terminals"
_OPTIONAL = "context constraints special"
_DERIVED = "id points length width"
_TEXT = ["reason", "proposal", "goal", "relatedLayers", "protectedNets", "movable"]


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _fields(obj, required, optional=""):
    _require(
        isinstance(obj, dict)
        and set(required.split())
        <= obj.keys()
        <= set((required + " " + optional).split()),
        f"Expected fields {required} (optional {optional})",
    )


def _json(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return type(value) in (int, float) and abs(value) <= 2**53 - 1


def _vector(value, count):
    return isinstance(value, list) and len(value) == count and all(map(_number, value))


def _bounds(box):
    return _vector(box, 4) and box[0] < box[2] and box[1] < box[3]


def _source(board):
    _fields(board, "project board pcb revision check layers edge bounds features")
    _require(
        all(_text(board[k]) for k in ("board", "pcb", "project", "edge"))
        and _bounds(board["bounds"]),
        "Invalid board identity or extent",
    )
    for field in ("revision", "check"):
        digest = board[field]
        if field == "check" and digest is None:
            continue
        _require(
            isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest),
            f"Invalid {field} SHA-256",
        )
    layers = set()
    _require(
        isinstance(board["layers"], list) and isinstance(board["features"], list),
        "Missing board layers or features",
    )
    for layer in board["layers"]:
        _fields(layer, "id name")
        key = layer["id"]
        _require(
            type(key) is int and key > 0 and key not in layers and _text(layer["name"]),
            "Invalid or duplicate layer",
        )
        layers.add(key)
    lines = {}
    for f in board["features"]:
        _require(isinstance(f, list) and len(f) == 7, "Invalid board feature")
        kind, net, ids, key, point, data, size = f
        _require(
            isinstance(net, str)
            and isinstance(key, str)
            and isinstance(ids, list)
            and all(type(i) is int and i in layers for i in ids)
            and _vector(point, 2),
            "Invalid feature identity, layers or point",
        )
        if kind == "line":
            _require(
                len(ids) == 1
                and _text(key)
                and key not in lines
                and _vector(data, 2)
                and point != data
                and _number(size)
                and size > 0,
                "Invalid or duplicate line",
            )
            lines[key] = f
        elif kind == "via":
            _require(
                _number(data) and _number(size) and 0 < size <= data, "Invalid via"
            )
        else:
            _require(
                kind in ("zone", "fixed", "pad", "hole", "limit")
                and _text(data)
                and _bounds(size),
                "Invalid region",
            )
            _require(
                kind != "zone" or board["check"] is not None,
                "Fill requires check evidence",
            )
    return lines, _digest(board)


def _case(case, source):
    lines, source_id = source
    net, layer, core = case["net"], case["layer"], case["lines"]
    context = case.get("context", core)
    _require(
        _text(net)
        and type(layer) is int
        and isinstance(core, list)
        and core
        and isinstance(context, list),
        "Missing route identity or lines",
    )
    spacing = case["spacing"]
    _require(
        _vector(spacing, 3)
        and min(spacing) >= 0
        and isinstance(case.get("constraints", ""), str)
        and type(case.get("special", False)) is bool,
        "Invalid constraints",
    )
    terminals = case["terminals"]
    _require(
        isinstance(terminals, list)
        and len(terminals) == 2
        and all(isinstance(ts, list) for ts in terminals),
        "Expected A and B terminals",
    )
    for items in terminals:
        for t in items:
            _fields(t, "type name")
            _require(
                t["type"] in ("pad", "via") and _text(t["name"]), "Invalid terminal"
            )
    seen = set()
    last = None
    for s in context:
        _fields(s, "id a b width")
        key, a, b, width = s["id"], s["a"], s["b"], s["width"]
        _require(
            _text(key)
            and key in lines
            and key not in seen
            and _vector(a, 2)
            and _vector(b, 2)
            and a != b
            and _number(width)
            and width > 0,
            "Invalid, repeated or unknown line",
        )
        seen.add(key)
        _, name, layers, _, u, v, w = lines[key]
        _require(
            name == net
            and layers == [layer]
            and abs(w - width) < 1e-9
            and any(
                math.dist(a, p) < 1e-9 and math.dist(b, q) < 1e-9
                for p, q in ((u, v), (v, u))
            ),
            f"Source mismatch for line {key}",
        )
        _require(last is None or math.dist(a, last) < 2e-6, "Disconnected route")
        last = b
    _require(
        any(
            _equal(context[i : i + len(core)], core)
            for i in range(len(context) - len(core) + 1)
        ),
        "Core must be an ordered contiguous part of the context",
    )
    width = core[0]["width"]
    points = [core[0]["a"], *(s["b"] for s in core)]
    _require(
        all(abs(s["width"] - width) < 1e-9 for s in core) and points[0] != points[-1],
        "Expected a fixed width and distinct A and B",
    )
    return dict(
        case,
        id=_digest([source_id, case]),
        points=points,
        width=width,
        length=math.fsum(math.dist(s["a"], s["b"]) for s in core),
    )


def build_review_packet(boards: dict, cases: list[dict]) -> dict:
    """Freeze neutral source drawings and ordered review windows in top-view mm.

    Pass a project-keyed board map and a list of cases in presentation order.
    See the independent-review Skill reference for feature and case fields.
    """
    boards, cases = json.loads(_json([boards, cases]))
    _require(
        isinstance(boards, dict) and boards and isinstance(cases, list) and cases,
        "Empty review",
    )
    sources = {key: _source(b) for key, b in boards.items()}
    _require(all(k == b["project"] for k, b in boards.items()), "Board key mismatch")
    rows = []
    for c in cases:
        _fields(c, _CASE, _OPTIONAL)
        _require(_text(c["project"]) and c["project"] in sources, "Unknown project")
        rows.append(_case(c, sources[c["project"]]))
    _require(len({c["id"] for c in rows}) == len(rows), "Repeated case ID")
    _require({c["project"] for c in rows} == boards.keys(), "Unused board")
    return {
        "batch": _digest([_FORMAT, [c["id"] for c in rows]]),
        "boards": boards,
        "cases": rows,
    }


def _verify(packet):
    _fields(packet, "batch boards cases")
    _require(isinstance(packet["cases"], list), "Invalid cases")
    inputs = []
    for c in packet["cases"]:
        _fields(c, _CASE + " " + _DERIVED, _OPTIONAL)
        inputs.append({k: v for k, v in c.items() if k not in _DERIVED.split()})
    rebuilt = build_review_packet(packet["boards"], inputs)
    _require(
        packet["batch"] == rebuilt["batch"]
        and _json(packet["cases"]) == _json(rebuilt["cases"]),
        "Packet changed since binding",
    )


def render_review_html(packet: dict) -> str:
    """Return one offline HTML file with the neutral packet and review controls."""
    _verify(packet)
    template = (
        files("coppertoys")
        .joinpath("_independent_review.html")
        .read_text(encoding="utf-8")
    )
    return template.replace("__DATA__", _json(packet).replace("<", r"\u003c"))


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), "Duplicate JSON field")
    return result


def _equal(a, b):
    # Browser JSON exports can turn integral floats into integers.
    if _number(a):
        return _number(b) and a == b
    if type(a) != type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_equal(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    return a == b


def _time(value):
    _require(
        isinstance(value, str)
        and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", value),
        "Invalid UTC timestamp",
    )
    return datetime.fromisoformat(value)


def _annotation(a, exported):
    _fields(
        a,
        "decision scope special alternative reroute bends joined confirmedAt "
        + " ".join(_TEXT),
    )
    for key, options in (
        ("decision", ("retain", "remove", "unsure")),
        ("scope", ("exact", "changed", "unknown")),
        ("alternative", ("yes", "no", "unknown")),
        ("reroute", ("yes", "no", "unknown")),
    ):
        _require(a[key] == "" or a[key] in options, f"Invalid {key}")
    _require(
        all(
            isinstance(a[k], str) and len(a[k].encode("utf-16-le")) <= 6000
            for k in _TEXT
        ),
        "Invalid annotation text",
    )
    _require(
        type(a["special"]) is bool
        and type(a["joined"]) is bool
        and isinstance(a["bends"], list)
        and len(a["bends"]) <= 300
        and all(_vector(p, 2) for p in a["bends"]),
        "Invalid flags or sketch",
    )
    if a["confirmedAt"] is None:
        return "draft" if any(a.values()) else "pending"
    _require(
        _time(a["confirmedAt"]) <= exported
        and a["decision"]
        and _text(a["reason"])
        and a["scope"]
        and a["alternative"],
        "Incomplete confirmation",
    )
    _require(not a["bends"] or a["joined"], "Incomplete sketch")
    if a["decision"] == "remove" or a["joined"] or _text(a["proposal"]):
        _require(a["alternative"] == "yes", "Missing same-endpoint alternative")
    if a["alternative"] == "yes":
        _require(
            a["joined"] or _text(a["proposal"]), "Describe or sketch the alternative"
        )
    if a["reroute"] == "yes":
        _require(all(_text(a[k]) for k in _TEXT[2:]), "Incomplete reroute intent")
    elif any(_text(a[k]) for k in _TEXT[2:]):
        _require(a["reroute"] == "unknown", "Missing reroute intent")
    return "confirmed"


def _geometry(case):
    # Group absolute centerlines across copies, names, directions and collinear splits.
    path = []
    for point in case["points"]:
        p = tuple(round(x * 1_000_000) for x in point)
        if path and p == path[-1]:
            continue
        if len(path) >= 2:
            (x, y), (u, v) = path[-2:]
            dx, dy = p[0] - x, p[1] - y
            if (
                abs((u - x) * dy - (v - y) * dx) <= math.hypot(dx, dy)
                and (u - x) * (u - p[0]) + (v - y) * (v - p[1]) <= 0
            ):
                path.pop()
        path.append(p)
    return _digest(min(path, path[::-1]))


def reconcile_review(packet: dict, returned: str | dict) -> dict:
    """Verify an entire return before grouping case IDs. Leave raw labels unchanged.

    Prefer JSON text for duplicate-key detection. Eligible IDs still require
    engineering review. No group establishes physical feasibility or accuracy.
    """
    _verify(packet)
    data = (
        json.loads(returned, object_pairs_hook=_unique)
        if isinstance(returned, str)
        else returned
    )
    _fields(
        data, "format batch reviewer exportedAt current confirmed units view records"
    )
    cases = packet["cases"]
    _require(
        data["format"] == _FORMAT
        and data["batch"] == packet["batch"]
        and data["units"] == "mm"
        and data["view"] == "top_xy_y_down",
        "Wrong review format, frame or batch",
    )
    exported = _time(data["exportedAt"])
    _require(
        type(data["current"]) is int
        and 0 <= data["current"] < len(cases)
        and isinstance(data["records"], list)
        and len(data["records"]) == len(cases),
        "Invalid case count or cursor",
    )
    _require(
        isinstance(data["reviewer"], str)
        and len(data["reviewer"].encode("utf-16-le")) <= 160,
        "Invalid reviewer",
    )
    groups = {
        k: []
        for k in [
            "pending",
            "draft",
            "uncertain",
            "scope_mismatch",
            "special",
            "reroute",
            "duplicate",
            "conflict",
            "eligible",
        ]
    }
    candidates = defaultdict(list)
    count = 0
    for c, r in zip(cases, data["records"], strict=True):
        b = packet["boards"][c["project"]]
        _require(isinstance(r, dict) and "annotation" in r, "Missing annotation")
        a = r["annotation"]
        status = _annotation(a, exported)
        points = c["points"]
        expected = {
            "id": c["id"],
            "project": c["project"],
            "project_sha256": b["revision"],
            "board": b["board"],
            "pcb": b["pcb"],
            "check_sha256": b["check"],
            "net": c["net"],
            "layer": c["layer"],
            "lines_mm": c["lines"],
            "status": status,
            "annotation": a,
            "alternative_mm": [points[0], *a["bends"], points[-1]]
            if a["joined"]
            else None,
        }
        _require(_equal(expected, r), f"Record mismatch for {c['id']}")
        key = c["id"]
        if status != "confirmed":
            groups[status].append(key)
            continue
        count += 1
        flags = {
            "uncertain": a["decision"] == "unsure",
            "scope_mismatch": a["scope"] != "exact",
            "special": c.get("special", False) or a["special"],
            "reroute": a["reroute"] in ("yes", "unknown"),
        }
        for flag, value in flags.items():
            if value:
                groups[flag].append(key)
        if not any(flags.values()):
            candidates[_geometry(c)].append((key, a["decision"]))
    _require(
        type(data["confirmed"]) is int
        and data["confirmed"] == count
        and (not count or _text(data["reviewer"])),
        "Confirmation count or reviewer mismatch",
    )
    for items in candidates.values():
        if len({v for _, v in items}) > 1:
            groups["conflict"].extend(key for key, _ in items)
        else:
            groups["eligible"].append(items[0][0])
            groups["duplicate"].extend(key for key, _ in items[1:])
    return dict(batch=packet["batch"], confirmed=count, **groups)
