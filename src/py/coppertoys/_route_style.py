"""Inspect authored copper paths in millimetres, independently of chord sampling."""

import json
import math
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from itertools import pairwise

from shapely import LineString, Point, get_parts

from ._assessment import digest
from ._routing_review import _junction_anchor, _junction_side
from .design import MIL, records
from .geometry import _JUNCTION_TOLERANCE
from .pcb_graphics import arc_midpoint
from .profiles.pcb import ORDINARY, ROUNDED, STYLE_FIELDS, validate_style

FREE = "free-angle-rounded"
_EPS = 1e-9
_ANGLE = 1e-5


def direction(a, b):
    """Unoriented bearing and endpoint miss perpendicular to the closest axis."""
    x, y = b[0] - a[0], b[1] - a[1]
    if not math.hypot(x, y):
        raise ValueError("Empty segment")
    heading = math.degrees(math.atan2(y, x)) % 180
    error = math.remainder(heading, 45)
    axis = round((heading - error) / 45) * 45 % 180
    miss = min(abs(x), abs(y), abs(abs(x) - abs(y)) / math.sqrt(2))
    return {
        "heading_deg": heading,
        "nearest_axis_deg": axis,
        "deviation_deg": abs(error),
        "transverse_mm": miss,
    }


@dataclass(frozen=True)
class Stroke:
    uid: str
    net: str
    layer: int
    width: float
    a: tuple
    b: tuple
    sweep: float

    def tangent(self, side):
        """Heading away from this endpoint in the Y-down frame."""
        chord = math.degrees(math.atan2(self.b[1] - self.a[1], self.b[0] - self.a[0]))
        return (chord + (180 - self.sweep / 2 if side else self.sweep / 2)) % 360

    def measure(self):
        chord = math.dist(self.a, self.b)
        if not self.sweep:
            return dict(direction(self.a, self.b), length_mm=chord)
        angle = math.radians(abs(self.sweep))
        radius = chord / (2 * math.sin(angle / 2))
        return {
            "sweep_deg": self.sweep,
            "radius_mm": radius,
            "length_mm": radius * angle,
            "start_tangent_deg": self.tangent(0),
            "end_tangent_deg": (self.tangent(1) + 180) % 360,
        }

    def turn(self, side, other, joined):
        return 180 - abs(
            math.remainder(self.tangent(side) - other.tangent(joined), 360)
        )

    def location(self, xy):
        return {
            "net": self.net,
            "layer": self.layer,
            "primitive_ids": [self.uid],
            "xy": xy,
        }

    def midpoint(self):
        if self.sweep:
            return arc_midpoint(self.a, self.b, self.sweep)
        return tuple((x + y) / 2 for x, y in zip(self.a, self.b))


def sources(doc, layers):
    result = {}
    excluded = 0
    for h, r in doc:
        if h["type"] not in ("LINE", "ARC"):
            continue
        if type(r.get("layerId")) is not int:
            raise ValueError("Missing routing layer")
        if r["layerId"] not in layers:
            excluded += 1
            continue
        uid = h.get("id")
        if not isinstance(uid, str) or not uid or uid in result:
            raise ValueError("Ambiguous routing source")
        arc = h["type"] == "ARC"
        if arc and (
            r.get("arcType") != "DOT"
            or type(r.get("angle")) not in (float, int)
            or not 0 < abs(r["angle"]) < 360
        ):
            raise ValueError("Unsupported routing arc")
        if any(
            type(r.get(key)) not in (float, int)
            for key in ("startX", "startY", "endX", "endY", "width")
        ):
            raise ValueError("Invalid routing dimensions")
        result[uid] = Stroke(
            uid,
            r["netName"],
            r["layerId"],
            r["width"] * MIL,
            (r["startX"] * MIL, -r["startY"] * MIL),
            (r["endX"] * MIL, -r["endY"] * MIL),
            r["angle"] if arc else 0,
        )
        stroke = result[uid]
        if (
            stroke.a == stroke.b
            or stroke.width <= 0
            or not all(math.isfinite(v) for v in (*stroke.a, *stroke.b, stroke.width))
        ):
            raise ValueError("Invalid route geometry")
    return result, excluded


def _topology(details, strokes, index):
    parents = []
    for t in details["segments"]:
        name = t["primitive_id"]
        parent, sep, number = name.rpartition("/")
        if sep and number.isdigit() and parent in strokes and strokes[parent].sweep:
            if name in strokes:
                raise ValueError("Ambiguous sampled arc identity")
            name = parent
        parents.append(strokes[name])
    links = {}
    branches = set()
    junctions = defaultdict(set)
    for hit in details["junctions"]:
        i, j = hit["tracks"]
        first, second = parents[i], parents[j]
        xy = hit["xy"]
        if not first.net:
            continue
        if hit["degree"] != 2:
            branches.add((first.net, first.layer, xy))
            junctions[first.uid].add(xy)
            junctions[second.uid].add(xy)
            continue
        if first == second:
            continue
        left, right = _junction_side(first, xy), _junction_side(second, xy)
        if (
            left is None
            or right is None
            or _junction_anchor(index, first, second, left, right)
        ):
            continue
        a, b = (first.uid, left), (second.uid, right)
        links[a], links[b] = b, a
    return links, branches, junctions, parents


def _options(prefs, request):
    settings = {k: v for k, v in prefs.items() if k in STYLE_FIELDS}
    if request is None or request == "default":
        request = {}
    elif isinstance(request, str):
        request = {"style": request}
    if not isinstance(request, dict):
        raise TypeError("Expected a routing style")
    if any(k in settings and request[k] != settings[k] for k in request):
        raise ValueError("Conflicting routing preferences")
    options = {"style": ORDINARY, **settings, **request}
    validate_style(options, runtime=True)
    return deepcopy(options)


def _exceptions(options, revision, strokes, links):
    local = {}
    for item in options.get("paths", []):
        if not isinstance(item, dict) or set(item) != {
            "revision",
            "primitive_ids",
            "reason",
            "net",
            "layer",
        }:
            raise ValueError("Expected a bound exceptional path")
        ids = item["primitive_ids"]
        if (
            item["revision"] != revision
            or not isinstance(ids, list)
            or not ids
            or not isinstance(item["reason"], str)
            or not item["reason"].strip()
            or type(item["layer"]) is not int
            or not isinstance(item["net"], str)
            or not item["net"]
        ):
            raise ValueError("Stale or incomplete exceptional path")
        for uid in ids:
            s = strokes.get(uid) if isinstance(uid, str) else None
            if (
                not s
                or uid in local
                or (s.net, s.layer) != (item["net"], item["layer"])
            ):
                raise ValueError("Ambiguous exceptional path")
            local[uid] = item
        for a, b in pairwise(ids):
            if sum(links.get((a, i), (None,))[0] == b for i in (0, 1)) != 1:
                raise ValueError("Disconnected or ambiguous exceptional path")
    return local


def _pairs(design, overrides, missing):
    pairs = defaultdict(list)
    for h, r in records(design.doc, "NET"):
        if pair := r.get("differentialName"):
            pairs[pair].append(json.loads(h["id"])[1])
    for name, nets in pairs.items():
        if any(n in overrides for n in nets) and (
            len(nets) != 2 or len({overrides.get(n) for n in nets}) != 1
        ):
            missing.append(
                {
                    "reason": "conflicting_pair_styles",
                    "id": name,
                    "pair": name,
                    "nets": nets,
                }
            )

    return {net for nets in pairs.values() for net in nets}


def _rounded(arcs, strokes, links):
    pending = {row["primitive_ids"][0]: row for row in arcs if row["style"] == ROUNDED}
    while pending:
        uid, row = pending.popitem()
        chain = [row]
        ends = []
        for side in (0, 1):
            current = uid
            while True:
                s = strokes[current]
                adjacent = links.get((current, side))
                if adjacent:
                    other, j = adjacent
                    t = strokes[other]
                    if (
                        other in pending
                        and s.turn(side, t, j) <= _ANGLE
                        and (s.sweep if side else -s.sweep)
                        * (t.sweep if not j else -t.sweep)
                        > 0
                    ):
                        chain.append(pending.pop(other))
                        current, side = other, 1 - j
                        continue
                ends.append(s.tangent(side))
                break
        total = sum(abs(item["sweep_deg"]) for item in chain)
        for item in chain:
            item["bend_sweep_deg"] = total
        if min(abs(total - 45), abs(total - 90)) > _ANGLE:
            yield dict(row, kind="unexpected_sweep")
        elif any(abs(math.remainder(end, 45)) > _ANGLE for end in ends):
            yield dict(row, kind="off_axis_tangent")


def _exits(crossings, parents, strokes, links, index, junctions, steps):
    corners = defaultdict(list)
    for i, step in enumerate(steps):
        corners[step["net"], step["layer"], step["xy"]].append(i)
    for pos, entry, ray in crossings:
        first = parents[pos]
        start = entry["xy"]
        row = dict(entry, kind="pad_exit", primitive_ids=[first.uid])
        row["normal_deviation_deg"] = row.pop("deviation_deg")
        if first.sweep:
            row.update(termination="curved_exit", projection="sampled")
            yield row
            continue
        s = first
        side = int(((complex(*s.b) - complex(*s.a)) / ray).real > 0)
        row["heading_deg"] = math.degrees(math.atan2(ray.imag, ray.real)) % 360
        items, tree = index[s.net, s.layer]
        distance = 0.0
        seen = set()
        crossed = set()
        while True:
            if s.uid in seen:
                row["termination"] = "branch_or_loop"
                break
            seen.add(s.uid)
            end = (s.a, s.b)[side]
            axis = LineString([start, end])
            branch = min(
                (
                    axis.project(p)
                    for xy in junctions.get(s.uid, ())
                    if (p := Point(xy)).dwithin(axis, 2 * _JUNCTION_TOLERANCE)
                ),
                default=math.inf,
            )
            stops = []
            for k in tree.query(axis, predicate="intersects"):
                anchor, land = items[k]
                origin = (
                    len(seen) == 1
                    and getattr(anchor, "identity", None) == entry["pad"]
                    and getattr(anchor, "local_id", None) == entry["local_id"]
                )
                for part in get_parts(axis.intersection(land)):
                    gap = Point(start).distance(part)
                    if not origin or gap > _JUNCTION_TOLERANCE:
                        stops.append((gap, k))
            gap, k = min(stops, default=(math.inf, None))
            if branch < gap - 2 * _JUNCTION_TOLERANCE:
                row.update(termination="branch_or_loop", distance_mm=distance + branch)
                break
            if k is not None:
                if (
                    abs(branch - gap) <= 2 * _JUNCTION_TOLERANCE
                    or sum(abs(stop - gap) <= _JUNCTION_TOLERANCE for stop, _ in stops)
                    > 1
                ):
                    row["termination"] = "ambiguous_anchor"
                    break
                anchor = items[k][0]
                row["distance_mm"] = distance + gap
                if hasattr(anchor, "at"):
                    row.update(
                        termination="via",
                        via=anchor.primitive_id,
                        via_xy=anchor.at,
                        endpoint_in_drill=math.dist(end, anchor.at) < anchor.drill / 2,
                    )
                else:
                    row.update(termination="land", next_pad=anchor.identity)
                break
            distance += axis.length
            nxt = links.get((s.uid, side))
            if not nxt:
                row.update(termination="end", distance_mm=distance)
                break
            uid, joined = nxt
            s = strokes[uid]
            if s.sweep:
                row.update(termination="arc", distance_mm=distance)
                break
            side = 1 - joined
            start = (s.a, s.b)[joined]
            for vertex in (end, start):
                crossed.update(corners.get((s.net, s.layer, vertex), ()))
            row["primitive_ids"].append(uid)
        if crossed:
            row["step_indices"] = sorted(crossed)
        yield row


def _alignment(measure, grid):
    if measure["length_mm"] <= grid * math.sqrt(2):
        return "uncertain_heading"
    miss = measure["transverse_mm"]
    if miss <= _EPS:
        return "aligned"
    allowance = grid * (math.sqrt(2) if measure["nearest_axis_deg"] % 90 else 1)
    return "grid_compatible" if miss <= allowance + _EPS else "off_axis"


def _steps(jogs, eligible, sharp, grid):
    for jog in jogs:
        ids = jog["primitive_ids"]
        if not all(uid in eligible for uid in ids):
            continue
        pts = jog["points"]
        direct = dict(direction(pts[0], pts[-1]), length_mm=math.dist(pts[0], pts[-1]))
        keep = (
            _alignment(direct, grid) == "off_axis"
            and all(eligible[uid] for uid in ids)
            and not any(frozenset(pair) in sharp for pair in pairwise(ids))
        )
        yield dict(
            jog,
            step_lengths_mm=[math.dist(a, b) for a, b in zip(pts[1::2], pts[2::2])],
            direct_transverse_mm=direct["transverse_mm"],
            advice="retain_over_oblique_shortcut" if keep else "compare_constraints",
        )


@dataclass(frozen=True)
class RouteContext:
    geometry: object
    details: dict
    contacts: dict
    crossings: list
    jogs: list


def assess(design, prefs, request, *, target=None, context=None, gaps=()):
    options = _options(prefs, request)
    strokes, excluded = sources(design.doc, design.layers)
    if context:
        links, branches, junctions, parents = _topology(
            context.details, strokes, context.contacts
        )
    else:
        links = {}
    revision = digest(target if target else design.docs)
    local = _exceptions(options, revision, strokes, links)
    overrides = options.get("netStyles", {})
    styles = {
        uid: FREE if uid in local else overrides.get(s.net, options["style"])
        for uid, s in strokes.items()
    }
    missing = list(gaps)
    if context:
        missing.extend(context.details.get("unresolved", ()))
    findings = []
    lines = []
    eligible = {}
    sharp = set()
    arcs = []
    bends = []
    if not strokes:
        missing.append({"id": "routing", "reason": "empty_selection"})
    for net in sorted(set(overrides) - {s.net for s in strokes.values()}):
        missing.append({"id": net, "net": net, "reason": "no_routes_for_override"})
    paired = _pairs(design, overrides, missing)
    grid = options.get("inputGridMm", 0)
    base_source = "profile" if "style" in prefs else "request"
    for uid, s in strokes.items():
        source = (
            "path" if uid in local else "net" if s.net in overrides else base_source
        )
        row = dict(
            **s.location(s.midpoint()),
            style=styles[uid],
            style_source=source,
            width_mm=s.width,
            start=s.a,
            end=s.b,
        )
        if not s.net:
            missing.append(dict(**row, reason="missing_net"))
            continue
        if uid in local:
            row["reason"] = local[uid]["reason"]
        row.update(s.measure())
        if not s.sweep:
            alignment = _alignment(row, grid)
            eligible[uid] = styles[uid] == ORDINARY and alignment in (
                "aligned",
                "grid_compatible",
            )
            if alignment == "uncertain_heading":
                missing.append(dict(**row, reason=alignment))
            elif alignment == "grid_compatible":
                row["grid_compatible"] = True
            elif alignment == "off_axis" and styles[uid] != FREE:
                findings.append(dict(**row, kind=alignment))
            lines.append(row)
        else:
            arcs.append(row)
            if styles[uid] == ORDINARY:
                findings.append(dict(**row, kind="unexpected_arc"))
            if row["radius_mm"] + _EPS < options.get("minimumRadiusMm", 0):
                findings.append(dict(**row, kind="small_radius"))
    if context:
        findings.extend(_rounded(arcs, strokes, links))
    for item in options.get("paths", []):
        ids = item["primitive_ids"]
        if not any(strokes[uid].sweep for uid in ids):
            s = strokes[ids[0]]
            findings.append(
                dict(
                    **s.location(s.midpoint()),
                    kind="unrounded_exception",
                    style=FREE,
                    reason=item["reason"],
                )
            )
    for (a, i), (b, j) in links.items():
        if a > b:
            continue
        first, second = strokes[a], strokes[b]
        change = first.turn(i, second, j)
        row = first.location((first.a, first.b)[i])
        row.update(
            primitive_ids=[a, b],
            change_deg=change,
            inside_deg=180 - change,
            style=FREE if FREE in (styles[a], styles[b]) else styles[a],
        )
        bends.append(row)
        if (
            first.sweep
            or second.sweep
            or styles[a] != ORDINARY
            or styles[b] != ORDINARY
        ):
            row["tangent_error_deg"] = change
            if change > _ANGLE:
                findings.append(dict(**row, kind="non_tangent"))
        elif change >= 90 - _ANGLE:
            findings.append(dict(**row, kind="sharp_turn"))
            sharp.add(frozenset((a, b)))
    exits, steps = [], []
    if context:
        steps = list(_steps(context.jogs, eligible, sharp, grid))
        if steps and "detours" in options:
            from .route_alternatives import _compare_steps

            _compare_steps(
                design, context.geometry, steps, styles, paired, options["detours"]
            )
            for step in steps:
                if step["advice"] == "unresolved":
                    missing.append(
                        {
                            "reason": "unresolved_detour",
                            "primitive_ids": step["primitive_ids"],
                            "net": step["net"],
                            "layer": step["layer"],
                            "xy": step["xy"],
                        }
                    )
        exits = list(
            _exits(
                context.crossings,
                parents,
                strokes,
                links,
                context.contacts,
                junctions,
                steps,
            )
        )
    return {
        "evidence": context.geometry.evidence if context else "plan",
        "revision": revision,
        "options": options,
        "options_sha256": digest(options),
        "unresolved": missing,
        "exits": exits,
        "steps": steps,
        "coverage": {
            "exits": len(exits) if context else None,
            "steps": len(steps) if context else None,
            "lines": sum(not s.sweep for s in strokes.values()),
            "arcs": sum(bool(s.sweep) for s in strokes.values()),
            "bends": len(bends) if context else None,
            "branches": len(branches) if context else None,
            "excluded": excluded,
        },
        "lines": lines,
        "arcs": arcs,
        "bends": bends,
        "findings": findings,
    }
