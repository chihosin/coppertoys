"""Screen declared loads on explicit copper paths against project qualifications."""

from collections import Counter, defaultdict
from copy import deepcopy
from itertools import pairwise
from math import dist, fsum, isclose

from shapely import LineString

from ._assessment import assessment, dimension
from ._routes import Connections
from .geometry import _via_features
from .measurements import _require_physical, path_details


def _name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty name or source")
    return value


def _pin(key):
    if not isinstance(key, (list, tuple)) or len(key) != 2:
        raise ValueError("Expected a reference and pin")
    return _name(key[0]), _name(key[1])


def _positive(value):
    return dimension(value, positive=True)


def _current(spec):
    rms = _positive(spec.get("rms_a"))
    peak = _positive(spec.get("peak_a"))
    if peak < rms:
        raise ValueError("Peak current below RMS")
    return rms, peak


def _qualified(branch, key, value):
    table = "widths" if key == "layer" else "vias"
    rules = branch.get(table)
    if not isinstance(rules, (list, tuple)) or any(
        not isinstance(r, dict) for r in rules
    ):
        raise ValueError(f"Expected {table} for {key} {value}")
    entries = [r for r in rules if r.get(key) == value]
    if len(entries) != 1:
        raise ValueError(f"Expected one qualification for {key} {value}")
    rule = entries[0]
    _name(rule.get("source"))
    required = _current(branch)
    rated = _current(rule)
    if any(a > b for a, b in zip(required, rated, strict=True)):
        raise ValueError(f"Current outside qualification for {key} {value}")
    if key == "layer":
        if type(rule["layer"]) is not int or rule["layer"] <= 0:
            raise ValueError("Invalid copper layer")
        _positive(rule.get("min_copper_mm"))
        _positive(rule.get("width_mm"))
    return rule


def _loop(branch, returned):
    if (
        branch["role"] not in {"trunk", "load", "force"}
        or returned["role"] != "return"
        or _name(branch["id"]) == _name(returned["id"])
        or branch.get("return_id") != returned["id"]
        or branch["net"] == returned["net"]
        or any(_name(branch[k]) != _name(returned[k]) for k in ("condition", "load"))
        or _current(branch) != _current(returned)
    ):
        raise ValueError("Expected matching feed and return for one load and condition")


def power_channel(branch, returned, *, layer, outer_mm, gap_mm):
    """Build a measure_channels pair demand. Add id and cut_mm at the call site."""
    _loop(branch, returned)
    if len(outer_mm) != 2 or type(layer) is not int:
        raise ValueError("Expected two outer clearances and one layer ID")
    rules = [_qualified(b, "layer", layer) for b in (branch, returned)]
    return {
        "layer": layer,
        "kind": "pair",
        "nets": [_name(b["net"]) for b in (branch, returned)],
        "widths_mm": [r["width_mm"] for r in rules],
        "gap_mm": _positive(gap_mm),
        "outer_mm": [dimension(x) for x in outer_mm],
        "source": f"{branch['id']} + {returned['id']} ({branch['condition']}): "
        + ", ".join(r["source"] for r in rules),
    }


def _route(conn, branch, row, via_length):
    from .quality import _segment

    endpoints = branch.get("endpoints")
    if not isinstance(endpoints, (list, tuple)) or len(endpoints) != 2:
        raise ValueError("Expected two path endpoints")
    start, end = row["endpoints"] = tuple(map(_pin, endpoints))
    first, last = conn.pad(start), conn.pad(end)
    if first.net != branch["net"] or last.net != first.net:
        raise ValueError("Endpoint net mismatch")
    group = conn.component(start)
    if group != conn.component(end):
        raise ValueError("Disconnected after drilling")
    path = path_details(conn.board, start, end, via_length=via_length)
    if path["status"] != "routed":
        raise ValueError(path["status"])
    row["segments"] = [_segment(t) for t in path["segments"]]
    row["vias"] = path["via_steps"]
    row["pad_links_mm"] = path["pad_links"]
    if not row["segments"] or path["uncovered"]:
        raise ValueError(f"Incomplete trace evidence {path['uncovered']}")
    traces, vias = iter(row["segments"]), iter(row["vias"])
    chain = [first.identity]
    for a, b in pairwise(path["nodes"][1:-1]):
        uid = next(traces)["id"] if a[2] == b[2] else next(vias)["primitive_id"]
        if uid != chain[-1]:
            chain.append(uid)
    chain.append(last.identity)
    row["objects"] = chain
    return group


def _topology(conn, group, rows):
    """Resolve only trees of explicitly allocated paths joined at declared pads."""
    items = conn.items
    indices = conn.by_group[group]
    present = {items[i][3] for i in indices}
    chains = [r["objects"] for r in rows]
    assigned = Counter(uid for chain in chains for uid in chain[1:-1])
    pads = {uid for chain in chains for uid in (chain[0], chain[-1])}
    extra = sorted(present - pads - assigned.keys())
    via_ids = sorted({items[i][3] for i in indices if items[i][4] == "via"})
    for row in rows:
        row.update(other_copper=extra, component_vias=via_ids)
    if conn.shorted(group):
        return "Short on connected copper"
    if extra or len(pads) != len(chains) + 1 or any(n != 1 for n in assigned.values()):
        return "Unallocated, parallel or shared copper"
    if not assigned.keys() <= present or pads.intersection(assigned):
        return "Ambiguous path objects"
    neighbors = {frozenset(pair) for c in chains for pair in pairwise(c)}
    joints = defaultdict(list)
    for c in chains:
        joints[c[0]].append(c[1])
        joints[c[-1]].append(c[-2])
    seen = set()
    for i in indices:
        _, layer, shape, uid, kind = items[i]
        if kind == "pour" or (uid, layer) in seen:
            return f"Unresolved distributed or duplicated copper at {uid}"
        seen.add((uid, layer))
        if kind == "track" and len(conn.by_id[uid]) != 1:
            return "Split or ambiguous track"
        for j in conn.adjacent[i]:
            if i >= j:
                continue
            _, _, peer, other, _ = items[j]
            pair = frozenset((uid, other))
            if pair in neighbors:
                continue
            overlap = shape.intersection(peer)
            if not any(
                pair <= set(legs)
                and layer in conn.pad(key).layers
                and conn.pad(key).land(layer).covers(overlap)
                for key, legs in joints.items()
            ):
                return f"Unexpected contact between {uid} and {other}"
    for uid in present.intersection(conn.graph["walls"]):
        for j in conn.graph["walls"][uid]:
            other = items[j][3]
            if other != uid and frozenset((uid, other)) not in neighbors:
                return f"Unexpected plated contact between {uid} and {other}"


def _measure(conn, branch, row):
    stack = conn.board.stackup
    row["stackup_source"] = stack.source if stack else None
    row["necks"] = []
    row["violations"] = []
    length_over_area = []
    walls = {uid: hole for _, hole, uid in conn.board.walls() if uid in row["objects"]}
    for segment in row["segments"]:
        layer = segment["layer"]
        rule = _qualified(branch, "layer", layer)
        floor = rule["min_copper_mm"]
        actual = stack.copper_mm[stack.layers.index(layer)] if stack else None
        segment.update(qualification=rule, copper_mm=actual)
        if actual is None or not stack.source:
            raise ValueError("Missing copper thickness")
        if actual < floor:
            row["violations"].append(f"Copper below minimum on layer {layer}")
        if segment["width_mm"] < rule["width_mm"] - 1e-9:
            row["necks"].append(segment)
        strip = LineString([segment["a"], segment["b"]]).buffer(
            segment["width_mm"] / 2, cap_style="flat"
        )
        (index,) = conn.by_id[segment["id"]]
        copper = conn.items[index][2]
        for uid, hole in walls.items():
            if uid in conn.vias and all(
                dist(conn.vias[uid].at, p) > 1e-6 for p in (segment["a"], segment["b"])
            ):
                continue
            strip = strip.difference(hole)
        if not copper.buffer(1e-6).covers(strip):
            raise ValueError(f"Clipped track {segment['id']}")
        length_over_area.append(
            segment["length_mm"] / (segment["width_mm"] * min(actual, floor))
        )
    for step in row["vias"]:
        uid = step["primitive_id"]
        via = conn.vias[uid]
        step.update(drill_mm=via.drill, diameter_mm=via.diameter)
        rule = _qualified(branch, "id", uid)
        step["qualification"] = rule
        if not (
            isclose(via.drill, _positive(rule.get("drill_mm")), abs_tol=1e-9)
            and isclose(via.diameter, _positive(rule.get("diameter_mm")), abs_tol=1e-9)
        ):
            raise ValueError(f"Via geometry differs from qualification for {uid}")
        layers = (step["from_layer"], step["to_layer"])
        land, drill = _via_features([via], layers)
        annulus = land.geometry.difference(drill.geometry)
        for layer in layers:
            fragments = [
                conn.items[i] for i in conn.by_id[uid] if conn.items[i][1] == layer
            ]
            if len(fragments) != 1 or fragments[0][4] != "via":
                raise ValueError(
                    f"Missing or ambiguous via land {uid} on layer {layer}"
                )
            if not fragments[0][2].equals(annulus):
                raise ValueError(f"Clipped via land {uid} on layer {layer}")
    row["length_over_area_per_mm"] = fsum(length_over_area)


def _drop(branch, row, returned):
    spec = branch["drop"]
    if not isinstance(spec, dict) or not spec:
        raise ValueError("Expected a loop drop budget")
    _name(spec.get("source"))
    rho = _positive(spec.get("resistivity_ohm_mm"))
    limit = _positive(spec.get("max_peak_mv"))
    resistance = fsum(
        r["length_over_area_per_mm"] * rho * 1000
        + fsum(_positive(v["qualification"].get("resistance_mohm")) for v in r["vias"])
        for r in (row, returned)
    )
    row["loop_mohm"] = resistance
    row["peak_drop_mv"] = branch["peak_a"] * resistance
    if row["peak_drop_mv"] > limit:
        row["violations"].append("Peak loop drop exceeds budget")


def _kelvin(conn, check, specs, rows):
    force, sense = (specs[check[k]] for k in ("force", "sense"))
    fp, sp = (_pin(check[k]) for k in ("force_pin", "sense_pin"))
    first, second = (rows[b["id"]] for b in (force, sense))
    if not first.get("objects") or not second.get("objects"):
        raise ValueError("Missing force or sense path")
    if (
        force["role"] != "force"
        or sense["role"] != "sense"
        or force["condition"] != sense["condition"]
        or fp[0] != sp[0]
        or fp not in first["endpoints"]
        or sp not in second["endpoints"]
    ):
        raise ValueError("Expected force and sense paths at the specified shunt pins")
    if fp != sp:
        if conn.component(fp) == conn.component(sp):
            return "Distinct shunt pins joined on board"
    else:
        pad = conn.pad(fp)

        def fragments(path):
            return {
                i
                for uid in path["objects"]
                if uid != pad.identity
                for i in conn.by_id[uid]
            }

        sensing = fragments(second)
        for i in fragments(first):
            _, layer, g, a, _ = conn.items[i]
            for j in (conn.adjacent[i] | {i}) & sensing:
                _, _, h, b, _ = conn.items[j]
                if layer not in pad.layers or not pad.land(layer).covers(
                    g.intersection(h)
                ):
                    return f"Shared copper outside shunt pad: {a}, {b}"
    if any(r["status"] == "unresolved" for r in (first, second)):
        raise ValueError("Unresolved force or sense path")


def evaluate_power_paths(board, branches, *, kelvin=(), via_length=None):
    """Check per-condition tree branches and optional Kelvin terminal assignments.

    A measured row covers only supplied qualifications and explicit copper.
    The optional peak drop uses trace dimensions and qualified via resistance.
    """
    _require_physical(board)
    branches, kelvin = deepcopy(list(branches)), deepcopy(list(kelvin))
    specs = {_name(b["id"]): b for b in branches}
    if len(specs) != len(branches):
        raise ValueError("Expected unique branch IDs")
    conn = Connections(board)
    rows = {}
    groups = defaultdict(list)
    for uid, branch in specs.items():
        row = rows[uid] = {"check": "power_path", "branch": uid, "status": "unresolved"}
        try:
            for field in ("condition", "load", "net", "role"):
                row[field] = _name(branch.get(field))
            if branch["role"] not in {"trunk", "load", "return", "sense", "force"}:
                raise ValueError("Unknown branch role")
            if branch["role"] not in {"force", "load", "trunk"} and (
                "return_id" in branch or "drop" in branch
            ):
                raise ValueError("Only a feed can specify a return or loop budget")
            row["rms_a"], row["peak_a"] = _current(branch)
            group = _route(conn, branch, row, via_length)
            groups[branch["condition"], group].append(row)
        except (KeyError, ValueError) as exc:
            row["reason"] = str(exc)
    for (_, group), selected in groups.items():
        try:
            reason = _topology(conn, group, selected)
        except ValueError as exc:
            reason = str(exc)
        for row in selected:
            try:
                _measure(conn, specs[row["branch"]], row)
                if reason:
                    raise ValueError(reason)
                row["status"] = (
                    "failed" if row["necks"] or row["violations"] else "measured"
                )
            except (KeyError, ValueError) as exc:
                row["reason"] = str(exc)
    for uid, b in specs.items():
        row = rows[uid]
        if row["status"] == "unresolved" or not ("return_id" in b or "drop" in b):
            continue
        try:
            key = _name(b.get("return_id"))
            _loop(b, specs[key])
            if rows[key]["status"] == "unresolved":
                raise ValueError("Unresolved return")
            row["return_id"] = key
            if rows[key]["status"] == "failed":
                row["violations"].append("Return outside qualification")
            if "drop" in b:
                _drop(b, row, rows[key])
            if row["violations"]:
                row["status"] = "failed"
        except (KeyError, ValueError) as exc:
            row.update(status="unresolved", reason=str(exc))
    results = list(rows.values())
    for check in kelvin:
        row = {"check": "kelvin", "assignment": check}
        results.append(row)
        try:
            issue = _kelvin(conn, check, specs, rows)
            if issue:
                row.update(status="failed", reason=issue)
            else:
                row["status"] = "measured"
        except (KeyError, ValueError) as exc:
            row.update(status="unresolved", reason=str(exc))
    return assessment(board.evidence, [*branches, *kelvin], results)
