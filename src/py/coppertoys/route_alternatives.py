"""Read-only, same-endpoint comparisons of planar routes in board millimetres."""

from collections import Counter, defaultdict
from dataclasses import replace
from itertools import pairwise
from math import dist

from shapely import LineString, Point, STRtree, union_all

from ._assessment import dimension, pad_id, witnesses
from ._detours import appearance, compare
from ._route_contacts import ContactBaseline
from ._route_style import direction
from ._routing_review import _indices, _junction_side, _runs
from .copper import CopperBoard, PlanGeometry, fixed_copper
from .design import finite, records
from .geometry import (
    _JUNCTION_TOLERANCE,
    Feature,
    _physical_features,
    _primitives,
    track_details,
)
from .planning._space import keepouts
from .planning.paths import _connections
from .profiles.pcb import ORDINARY


def _ids(values):
    if isinstance(values, str):
        raise TypeError("Supply a sequence of names")
    names = list(values)
    if any(not isinstance(name, str) or not name for name in names) or len(
        set(names)
    ) != len(names):
        raise ValueError("Expected distinct, nonempty names")
    return names


def _span(board, tracks, seed, locked, expand, same_net):
    """Find a contiguous interval of the same runs used by routing_jogs."""
    first = tracks[seed[0]]
    traces = [
        t for t in tracks.values() if (t.net, t.layer) == (first.net, first.layer)
    ]
    scope = PlanGeometry(board.pads, traces, board.vias, board.edge)
    details = track_details(traces, shorter_than=0)
    contacts, _ = _indices(scope, include_vias=True)
    neighbors = defaultdict(set)
    interior = set()
    for hit in details["junctions"]:
        for i in hit["tracks"]:
            t = traces[i]
            uid = t.primitive_id
            if _junction_side(t, hit["xy"]) is None:
                interior.add(uid)
            neighbors[uid].update(
                other for other in hit["primitive_ids"] if other != uid
            )

    run = None
    for _, points, groups in _runs(scope, contacts, details):
        names = [uid for group in groups for uid in group]
        if seed[0] not in names:
            continue
        start = names.index(seed[0])
        if len(seed) > 1 and start and names[start - 1] == seed[1]:
            names.reverse()
            points.reverse()
            start = names.index(seed[0])
        end = start + len(seed)
        if names[start:end] == seed:
            run = names, points[0], start, end
        break
    if run is None or locked.intersection(seed):
        return {
            "reason": "seed crosses an anchor, lock, width change, cycle or disconnected junction",
            "choices": sorted(
                {n for uid in seed for n in neighbors[uid] if n and n not in seed}
            ),
        }

    names, current, start, end = run
    if expand:
        while start and names[start - 1] not in locked:
            start -= 1
        while end < len(names) and names[end] not in locked:
            end += 1
    selected = names[start:end]
    for hit in details.get("unresolved", ()):
        if set(selected).intersection(hit["primitive_ids"]):
            return hit
    for uid in selected:
        if uid in interior or ("/" in uid and uid.rsplit("/", 1)[1].isdigit()):
            return {
                "reason": "interior junction or sampled arc",
                "primitive_ids": [uid],
                "choices": sorted(n for n in neighbors[uid] if n),
            }
    segments = []
    for uid in names[:end]:
        t = tracks[uid]
        a, b = sorted((t.a, t.b), key=lambda p: dist(p, current))
        if dist(a, current) > 2 * _JUNCTION_TOLERANCE:
            return {"reason": "ambiguous run orientation", "primitive_ids": [uid]}
        segments.append((a, b))
        current = b
    segments = segments[start:]
    lands = [f for f in same_net if f.kind in ("pad", "via")]
    anchors = []
    for uid, xy in ((selected[0], segments[0][0]), (selected[-1], segments[-1][1])):
        others = sorted(
            n
            for n in neighbors[uid]
            if n
            and n not in selected
            and LineString([tracks[n].a, tracks[n].b]).distance(Point(xy))
            <= 2 * _JUNCTION_TOLERANCE
        )
        at_end = [f for f in lands if f.geometry.covers(Point(xy))]
        if at_end:
            kind = at_end[0].kind if len(at_end) == 1 else "multiple lands"
        elif len(others) > 1 or any(
            _junction_side(tracks[n], xy) is None for n in others
        ):
            kind = "branch"
        elif locked.intersection(others):
            kind = "locked"
        elif others and not expand:
            kind = "window"
        elif others:
            return {
                "reason": "unresolved continuation or width change",
                "choices": others,
                "point_mm": xy,
            }
        else:
            kind = "open"
        anchors.append(
            {
                "kind": kind,
                "point_mm": xy,
                "lands": [f.name for f in at_end],
                "tracks": others,
            }
        )
    return {"primitive_ids": selected, "anchors": anchors, "segments": segments}


def _choices(segments, paths):
    a, b = segments[0][0], segments[-1][1]
    yield "original", segments
    yield "direct", [(a, b)]
    for name, points in zip(("diagonal_first", "axial_first"), _connections(a, b)):
        if len(points) == 3:
            yield name, list(pairwise(points))
    for name, points in paths.items():
        if (
            not isinstance(name, str)
            or not name
            or name in {"original", "direct", "diagonal_first", "axial_first"}
        ):
            raise ValueError("Supply a distinct candidate name")
        points = [tuple(p) for p in points]
        if len(points) < 2 or (points[0], points[-1]) != (a, b):
            raise ValueError(
                "Candidate endpoints must match the reviewed path in order"
            )
        for x, y in points:
            finite(x, y)
        if any(p == q for p, q in pairwise(points)):
            raise ValueError("Empty candidate segment")
        yield name, list(pairwise(points))


class _Obstacles:
    """Measure from centerlines so round caps cannot gain clearance from faceting."""

    def __init__(self, items, scene):
        self.items = items
        self.axes = [scene.axes.get((f.kind, f.name), (f.geometry, 0)) for f in items]
        self.radius = max((r for _, r in self.axes), default=0)
        self.tree = STRtree([axis for axis, _ in self.axes])

    def _near(self, line, reach):
        for i in sorted(
            self.tree.query(line, predicate="dwithin", distance=reach + self.radius)
        ):
            axis, radius = self.axes[i]
            yield line.distance(axis) - radius, i

    def nearest(self, line, radius):
        if not self.items:
            return None, None
        bound = line.distance(self.axes[self.tree.nearest(line)][0])
        distance, i = min(self._near(line, bound + 1e-9))
        f = self.items[i]
        axis, _ = self.axes[i]
        a, b = witnesses(line, axis)
        gap = max(0.0, distance - radius)
        length = dist(a, b)
        if length:

            def along(d):
                return tuple(x + (y - x) * d / length for x, y in zip(a, b))

            start = min(radius, length)
            a, b = along(start), along(start + gap)
        return gap, {
            "kind": f.kind,
            "name": f.name,
            "net": f.net,
            "points_mm": (a, b),
        }

    def intersecting(self, line, radius):
        for distance, i in self._near(line, radius + 1e-12):
            if distance <= radius + 1e-12:
                yield self.items[i]

    def contacts(self, line, radius, points):
        for f in self.intersecting(line, radius):
            yield {
                "name": f.name,
                "net": f.net,
                "vertices": [
                    i for i, p in enumerate(points) if f.geometry.covers(Point(p))
                ],
            }


def _projected_copper(board, items, layers, layer, protected, refs):
    if not protected:
        return [], {}
    if board.evidence == "plan":
        return [
            (f.net, peer, f.geometry, f.name, f.kind, protected[f.net])
            for f in items
            if f.kind not in ("hole", "opening") and f.net in protected
            for peer in f.layers
            if peer != layer
        ], {}
    project = []
    reference = {(l, n): [] for l in layers for n in refs}
    for n, l, g, name, kind in board.conductors():
        if n in protected and l != layer:
            project.append((n, l, g, name, kind, protected[n]))
        if (l, n) in reference:
            reference[l, n].append(g)
    return project, {key: union_all(parts) for key, parts in reference.items()}


def _projections(lines, strokes, ids, seed, protected, references, layers, layer):
    for i, (line, shape) in enumerate(zip(lines, strokes)):
        for net, peer, g, name, kind, policy in protected:
            if not shape.intersects(g):
                continue
            center = line.intersection(g)
            overlap = shape.intersection(g)
            region = overlap if center.is_empty else center
            between = None
            if layers:
                lo, hi = sorted((layers.index(peer), layers.index(layer)))
                between = layers[lo + 1 : hi]
            yield {
                "segment": i,
                "primitive_id": ids[i] if ids else None,
                "in_window": ids[i] in seed if ids else None,
                "net": net,
                "layer": peer,
                "name": name,
                "kind": kind,
                "policy": policy,
                "centerline_intersects": not center.is_empty,
                "overlap_mm2": overlap.area,
                "point_mm": region.representative_point().coords[0],
                "intervening_layers": between,
                "references": [
                    {
                        "net": ref,
                        "layer": l,
                        "covers_centerline": None
                        if center.is_empty
                        else metal.covers(center),
                        "covers_overlap": metal.covers(overlap),
                    }
                    for (l, ref), metal in references.items()
                    if between and l in between
                ],
            }


def _findings(net, minimum_mm, gap, on_board, contacts, hits, holes, vertices):
    rejected, warnings = [], []
    if contacts:
        warnings.append("new same-net contact")
    if gap is not None and (gap == 0 or gap + 1e-9 < minimum_mm):
        rejected.append("fixed copper clearance")
    if not on_board:
        rejected.append("outside board")
    if any(hit["policy"] == "required" for hit in hits):
        rejected.append("required projection avoidance")
    if any(hit["policy"] == "preferred" for hit in hits):
        warnings.append("preferred projection avoidance")
    if any(h["net"] != net for h in holes):
        rejected.append("foreign drill")
    if any(0 < i < vertices - 1 for h in holes for i in h["vertices"]):
        warnings.append("corner inside drill")
    return rejected, warnings


def _geometry(board, plan_layers, repeated):
    if board.evidence != "plan":
        if plan_layers:
            raise ValueError("Use the physical board stackup")
        return board.layers, list(_physical_features(board, repeated))
    observed = {1, 2, *(t.layer for t in board.traces)}
    for pad in board.pads:
        observed.update(pad.layers)
    layers = plan_layers or tuple(sorted(observed))
    if (
        (plan_layers and (layers[0], layers[-1]) != (1, 2))
        or len(set(layers)) != len(layers)
        or any(type(layer) is not int or layer <= 0 for layer in layers)
    ):
        raise ValueError("Invalid plan layers")
    return layers, list(_primitives(board, layers, repeated))


def review_route_alternatives(
    board: CopperBoard | PlanGeometry,
    primitive_ids,
    *,
    minimum_mm,
    protected_nets=None,
    reference_nets=(),
    locked_ids=(),
    paths=None,
    expand=True,
    plan_layers=(),
    parallel_range_mm=None,
    track_keepouts=None,
):
    """Compare an ordered jog or run with replacements at its original width.

    Pass net names mapped to 'required' or 'preferred' for projected avoidance.
    Named paths include both endpoints. Pass track keepout polygons on this
    layer and an edge-gap range for comparing neighboring parallel tracks.
    Advice applies only to the tested replacements and never edits a route.
    """
    scene = _Scene(board, tuple(plan_layers))
    return _review(
        scene,
        primitive_ids,
        minimum_mm,
        parallel_range_mm,
        track_keepouts,
        protected_nets=protected_nets,
        reference_nets=reference_nets,
        locked_ids=locked_ids,
        paths=paths,
        expand=expand,
    )


class _Scene:
    def __init__(self, board, plan_layers, design=None):
        self.board = board
        counts = Counter(p.identity for p in board.pads)
        repeated = {uid for uid, count in counts.items() if count > 1}
        land_ids = counts.keys() - repeated
        for pad in board.pads:
            if pad.identity in repeated:
                uid = pad_id(pad)
                if uid in land_ids or uid in repeated:
                    raise ValueError("Ambiguous pad ID")
                land_ids.add(uid)
        self.layers, self.items = _geometry(board, plan_layers, repeated)
        self.plan_layers = plan_layers
        self.tracks = {
            t.primitive_id or f"track:{i}": t
            if t.primitive_id
            else replace(t, primitive_id=f"track:{i}")
            for i, t in enumerate(board.traces)
        }
        self.axes = {
            ("track", uid): (LineString((t.a, t.b)), t.width / 2)
            for uid, t in self.tracks.items()
        }
        for i, v in enumerate(board.vias):
            uid = v.primitive_id or f"via:{i}"
            if uid in land_ids or uid in repeated:
                raise ValueError("Ambiguous via ID")
            land_ids.add(uid)
            self.axes["via", uid] = Point(v.at), v.diameter / 2
            self.axes["hole", uid] = Point(v.at), v.drill / 2
        self.has_fills = design is not None
        if design is not None and board.evidence == "plan":
            self.items.extend(
                Feature("fill", uid, net, (layer,), shape)
                for (layer, uid), (net, shape) in fixed_copper(design).items()
            )


def _compare_steps(design, board, steps, styles, paired, options):
    layers = design.layers if board.evidence == "plan" else ()
    scene = _Scene(board, layers, design)
    locked = [
        h["id"]
        for h, r in records(design.doc, "LINE")
        if r.get("locked") and h["id"] in scene.tracks
    ]
    prohibited = defaultdict(list)
    for _, layer, kinds, area in keepouts(design):
        if kinds & {"TRACK", "COPPER"}:
            prohibited[layer].append(area)
    for step in steps:
        ids = step["primitive_ids"]
        step["shortcut_advice"] = step["advice"]
        if step["net"] in paired or any(styles[uid] != ORDINARY for uid in ids):
            step["comparison"] = {
                "decision": "review",
                "alternatives": [],
                "reason": "paired net or special route style",
            }
        else:
            step["comparison"] = _review(
                scene,
                ids,
                options["minimumMm"],
                options["parallelRangeMm"],
                prohibited[step["layer"]] + prohibited[12],
                locked_ids=locked,
                expand=False,
            )
        step["advice"] = step["comparison"]["decision"]


def _review(
    scene,
    primitive_ids,
    minimum_mm,
    parallel_range_mm,
    track_keepouts,
    *,
    protected_nets=None,
    reference_nets=(),
    locked_ids=(),
    paths=None,
    expand,
):
    board, plan_layers = scene.board, scene.plan_layers
    dimension(minimum_mm)
    if parallel_range_mm is not None:
        dimension(parallel_range_mm, positive=True)
    keepouts = [] if track_keepouts is None else list(track_keepouts)
    if any(
        g.geom_type not in ("Polygon", "MultiPolygon") or not g.is_valid or g.is_empty
        for g in keepouts
    ):
        raise ValueError("Invalid track keepout")
    if type(expand) is not bool or isinstance(primitive_ids, (set, frozenset)):
        raise ValueError("Expected ordered line IDs and a boolean expand flag")
    seed = _ids(primitive_ids)
    locked = set(_ids(locked_ids))
    refs = _ids(reference_nets)
    protected = {} if protected_nets is None else dict(protected_nets)
    _ids(protected)
    if any(p not in ("required", "preferred") for p in protected.values()):
        raise ValueError("Unknown projection policy")
    tracks = scene.tracks
    if (
        not seed
        or len(tracks) != len(board.traces)
        or (set(seed) | locked) - tracks.keys()
    ):
        raise ValueError("Missing or ambiguous track IDs")
    first = tracks[seed[0]]
    net, layer, width = first.net, first.layer, first.width
    plan = board.evidence == "plan"
    layers, items = scene.layers, scene.items
    known = {f.net for f in items if f.kind not in ("hole", "opening")}
    if (
        not net
        or layer not in layers
        or any(set(f.layers) - set(layers) for f in items)
        or net in protected
        or set(protected) - known
        or (not plan and set(refs) - known)
    ):
        raise ValueError("Invalid route, protected or reference net")
    result = {
        "evidence": board.evidence,
        "window_ids": seed,
        "expand": expand,
        "net": net,
        "layer": layer,
        "width_mm": width,
        "minimum_mm": minimum_mm,
        "parallel_range_mm": parallel_range_mm,
        "decision": "unresolved",
        "alternatives": [],
        "protected_nets": protected,
        "reference_nets": refs,
        "locked_ids": sorted(locked),
        "status": "unresolved",
        "candidates": [],
    }
    dynamic = () if plan else board.dynamic_pours or ()
    same_net = [
        f
        for f in items
        if f.net == net
        and layer in f.layers
        and f.kind in ("track", "pad", "via", "fill", "pour")
        and not (f.kind == "pour" and (layer, f.name) in dynamic)
    ]
    span = _span(board, tracks, seed, locked, expand, same_net)
    if "reason" in span:
        return dict(result, unresolved=[span])
    segments = span.pop("segments")
    result.update(span)
    ids = span["primitive_ids"]
    if segments[0][0] == segments[-1][1]:
        return dict(result, unresolved=[{"reason": "closed path"}])
    retained = set(ids)
    other = _Obstacles(
        [f for f in same_net if f.kind != "track" or f.name not in retained], scene
    )
    baseline = ContactBaseline(span["anchors"], tracks, width, other)
    lands = {f.name: f.geometry for f in same_net if f.kind in ("pad", "via")}
    peers = {uid: t for uid, t in tracks.items() if t.layer == layer and t.net != net}
    drill = _Obstacles([f for f in items if f.kind == "hole"], scene)
    fixed = _Obstacles(
        [
            f
            for f in items
            if layer in f.layers
            and f.net != net
            and f.kind not in ("opening", "hole")
            and not (f.kind == "pour" and (layer, f.name) in dynamic)
        ],
        scene,
    )
    project, metals = _projected_copper(board, items, layers, layer, protected, refs)
    for name, pairs in _choices(segments, paths or {}):
        lines = [LineString(pair) for pair in pairs]
        strokes = [line.buffer(width / 2, quad_segs=32) for line in lines]
        shape = union_all(strokes)
        points = [pairs[0][0], *(q for _, q in pairs)]
        line = LineString(points)
        gap, limiting = fixed.nearest(line, width / 2)
        hole_gap, hole = drill.nearest(line, width / 2)
        hits = list(
            _projections(
                lines,
                strokes,
                ids if name == "original" else None,
                seed,
                project,
                metals,
                layers if not plan or plan_layers else (),
                layer,
            )
        )
        delta, ambiguous = baseline.compare(shape, line, original=name == "original")
        if ambiguous:
            return dict(
                result,
                unresolved=[
                    {
                        "reason": "same-net contact outside identified anchors",
                        "objects": ambiguous,
                    }
                ],
            )
        holes = list(drill.contacts(line, width / 2, points))
        rejected, warnings = _findings(
            net,
            minimum_mm,
            gap,
            board.edge.covers(line)
            and line.distance(board.edge.boundary) + 1e-9 >= width / 2,
            delta["new_contacts"],
            hits,
            holes,
            len(points),
        )
        if any(h["net"] == net and h["name"] not in baseline.ends for h in holes):
            rejected.append("nonterminal drill")
        if any(line.distance(g) <= width / 2 for g in keepouts):
            rejected.append("track keepout")
        result["candidates"].append(
            {
                "name": name,
                "points_mm": points,
                "segments_mm": pairs,
                "length_mm": sum(line.length for line in lines),
                "axial_or_45": all(
                    direction(a, b)["transverse_mm"] < 1e-9 for a, b in pairs
                ),
                "clearance_mm": gap,
                "clearance_margin_mm": gap - minimum_mm if gap is not None else None,
                "limiting_feature": limiting,
                "drill_mm": hole_gap,
                "limiting_drill": hole,
                "drill_contacts": holes,
                **delta,
                "appearance": appearance(
                    pairs,
                    span["anchors"],
                    tracks,
                    lands,
                    first,
                    peers,
                    parallel_range_mm,
                ),
                "projections": hits,
                "rejections": rejected,
                "warnings": warnings,
            }
        )
    result["status"] = "reviewed"
    result["unverified"] = [
        "length constraints",
        "refill",
        "same-net zones and post-drill connectivity",
        "native rules",
        "coupling, return path and impedance",
    ]
    if parallel_range_mm is None:
        result["unverified"].append("parallel spacing")
    if track_keepouts is None:
        result["unverified"].append("keepouts")
    if plan:
        result["unverified"].extend(
            [
                "pours" if scene.has_fills else "fixed fills and pours",
                "reference copper coverage",
                "physical stackup",
            ]
        )
    elif not board.stackup:
        result["unverified"].append("physical stackup")
    if not plan and board.dynamic_pours is None and board.zones:
        result["unverified"].append("pour classification, all zones treated as fixed")
    compare(result)
    return result
