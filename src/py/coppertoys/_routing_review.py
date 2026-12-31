"""Advisory centerline measurements on a plan or a physical copper board."""

from collections import defaultdict
from math import asin, degrees, dist

from shapely import LineString, Point, STRtree, get_coordinates, get_parts

from ._assessment import dimension
from ._notches import _local_edge, _tangent
from .design import finite
from .geometry import _JUNCTION_TOLERANCE, track_details


def _in_scope(board, trace):
    layers = getattr(board, "layers", None)
    return bool(trace.net) and (layers is None or trace.layer in layers)


def _indices(board, *, include_vias=False):
    layers, unresolved = set(), []
    for i, trace in enumerate(board.traces):
        finite(*trace.a, *trace.b)
        dimension(trace.width, positive=True)
        if trace.a == trace.b or type(trace.layer) is not int or trace.layer <= 0:
            raise ValueError("Invalid trace")
        if not _in_scope(board, trace):
            unresolved.append(
                {
                    "net": trace.net,
                    "layer": trace.layer,
                    "xy": trace.a,
                    "primitive_ids": [trace.primitive_id or f"track:{i}"],
                    "reason": "missing net or invalid layer",
                }
            )
            continue
        layers.add(trace.layer)
    groups = defaultdict(list)
    for pad in board.pads:
        if pad.net and (pad.plated or pad.hole.is_empty):
            for layer in layers.intersection(pad.layers):
                groups[pad.net, layer].append((pad, pad.land(layer)))
    if include_vias:
        for via in board.vias:
            land = Point(via.at).buffer(via.diameter / 2)
            for layer in layers.difference(via.unused):
                groups[via.net, layer].append((via, land))
    index = {
        key: (items, STRtree([land for _, land in items]))
        for key, items in groups.items()
    }
    return index, unresolved


def _deviation(land, point, direction):
    """Angle away from normal. Use the nearer normal at an exact corner."""
    ring = min(get_parts(land.boundary), key=point.distance)
    location = ring.project(point)
    xy = complex(point.x, point.y)
    angles = []
    for step in (-1e-8, 1e-8):
        edge = _local_edge(ring, ring.interpolate((location + step) % ring.length))
        _, tangent = _tangent(edge.arc, xy, edge.chord, xy)
        sine = abs((direction.conjugate() * tangent).real) / abs(tangent)
        angles.append(degrees(asin(min(sine, 1))))
    return min(angles)


def _crossings(axis, land):
    # Include a trace split exactly at the land edge once, on its outside leg.
    # Tangential contacts and centerlines wholly inside the land are out of scope.
    for part in get_parts(axis.difference(land)):
        if part.length <= _JUNCTION_TOLERANCE:
            continue
        a, b = part.coords[0], part.coords[-1]
        for xy, outside in ((a, b), (b, a)):
            point = Point(xy)
            if point.distance(land.boundary) > 1e-9:
                continue
            ray = complex(*outside) - complex(*xy)
            direction = ray / abs(ray)
            inside = complex(*xy) - 1e-7 * direction
            if land.contains(Point(inside.real, inside.imag)):
                yield point, direction


def pad_entries(board, *, max_offset_fraction=0.25, max_deviation_deg=30.0):
    """Locate offset or oblique same-net centerlines crossing a land boundary.

    Offset is the perpendicular distance from the pad center to the crossing
    line, divided by half the projected land span transverse to that line.
    Deviation is measured from the local normal. Limits are review preferences,
    not electrical constraints. Use pad_side_contacts for stroke-only overlaps.
    """
    return _pad_entries(board, max_offset_fraction, max_deviation_deg)


def _pad_entries(
    board, max_offset_fraction=0.25, max_deviation_deg=30.0, crossings=None
):
    if dimension(max_offset_fraction) > 1 or dimension(max_deviation_deg) > 90:
        raise ValueError("Expected offset fraction in [0, 1] and angle in [0, 90]")
    evidence = board.evidence
    index, unresolved = _indices(board)
    findings = []
    entries = 0
    for i, t in enumerate(board.traces):
        group = index.get((t.net, t.layer))
        if not group:
            continue
        items, tree = group
        axis = LineString([t.a, t.b])
        for j in sorted(tree.query(axis, predicate="intersects")):
            pad, land = items[j]
            for point, direction in _crossings(axis, land):
                entries += 1
                base = {
                    "kind": "pad_entry",
                    "net": t.net,
                    "layer": t.layer,
                    "xy": point.coords[0],
                    "primitive_ids": [t.primitive_id or f"track:{i}"],
                    "pad": pad.identity,
                    "ref": pad.ref,
                    "pin": pad.pin,
                    "local_id": pad.local_id,
                    "center": pad.center,
                }
                if not land.covers(Point(pad.center)):
                    unresolved.append(dict(base, reason="center outside land"))
                    continue
                projections = [
                    (complex(x, y) / direction).imag for x, y in get_coordinates(land)
                ]
                span = max(projections) - min(projections)
                offset = abs(((complex(*pad.center) - complex(*t.a)) / direction).imag)
                fraction = 2 * offset / span
                angle = _deviation(land, point, direction)
                off_center = fraction > max_offset_fraction + 1e-9
                oblique = angle > max_deviation_deg + 1e-7
                if off_center or oblique or crossings is not None:
                    row = dict(
                        base,
                        offset_mm=offset,
                        offset_fraction=fraction,
                        deviation_deg=angle,
                        off_center=off_center,
                        oblique=oblique,
                        width_mm=t.width,
                    )
                    if off_center or oblique:
                        findings.append(row)
                    if crossings is not None:
                        crossings.append((i, row, direction))
    return {
        "evidence": evidence,
        "coverage": {"segments": len(board.traces), "entries": entries},
        "max_offset_fraction": max_offset_fraction,
        "max_deviation_deg": max_deviation_deg,
        "findings": findings,
        "unresolved": unresolved,
    }


def pad_side_contacts(board, *, min_run_widths=1.0):
    """Locate sustained same-net flank overlaps missed by centerline crossings.

    Exclude round end caps and short clips near a turn. Measure each connected
    overlap separately along one trace body, before drilling and zone union.
    A contact can be intentional. This does not establish connectivity.
    """
    dimension(min_run_widths)
    index, unresolved = _indices(board)
    findings = []
    for i, trace in enumerate(board.traces):
        group = index.get((trace.net, trace.layer))
        if not group:
            continue
        items, tree = group
        axis = LineString([trace.a, trace.b])
        radius = trace.width / 2
        for j in sorted(tree.query(axis, predicate="dwithin", distance=radius)):
            pad, land = items[j]
            if land.relate_pattern(axis, "T********") or any(_crossings(axis, land)):
                continue
            body = axis.buffer(radius, cap_style="flat")
            for patch in get_parts(body.intersection(land)):
                if patch.area <= 0:
                    continue
                direction = (complex(*trace.b) - complex(*trace.a)) / axis.length
                along = [
                    (complex(x, y) / direction).real for x, y in get_coordinates(patch)
                ]
                run = max(along) - min(along)
                if run + 1e-9 < trace.width * min_run_widths:
                    continue
                findings.append(
                    {
                        "kind": "pad_side_contact",
                        "net": trace.net,
                        "layer": trace.layer,
                        "xy": patch.representative_point().coords[0],
                        "primitive_ids": [trace.primitive_id or f"track:{i}"],
                        "pad": pad.identity,
                        "local_id": pad.local_id,
                        "width_mm": trace.width,
                        "axis_gap_mm": axis.distance(patch),
                        "overlap_area_mm2": patch.area,
                        "run_mm": run,
                    }
                )
    return {
        "evidence": board.evidence,
        "coverage": {"segments": len(board.traces)},
        "min_run_widths": min_run_widths,
        "findings": findings,
        "unresolved": unresolved,
    }


def _junction_side(trace, xy):
    distances = dist(trace.a, xy), dist(trace.b, xy)
    if min(distances) <= 2 * _JUNCTION_TOLERANCE:
        return int(distances[1] < distances[0])
    return None


def _junction_anchor(index, first, second, i, j):
    group = index.get((first.net, first.layer))
    if not group:
        return False
    a, b = (first.a, first.b)[i], (second.a, second.b)[j]
    join = Point(a) if a == b else LineString([a, b])
    return bool(len(group[1].query(join, predicate="intersects")))


def _runs(board, index, data):
    """Walk unbranched, open chains in either record orientation."""
    traces = board.traces
    links = {}
    blocked = set()
    for hit in data["junctions"]:
        ends = []
        for i in hit["tracks"]:
            side = _junction_side(traces[i], hit["xy"])
            if side is None:
                blocked.add(i)  # A branch splits an unsplit source segment.
            else:
                ends.append((i, side))
        if hit["degree"] != 2 or len(ends) != 2:
            continue
        a, b = ends
        if traces[a[0]].width != traces[b[0]].width:
            continue
        if _junction_anchor(index, traces[a[0]], traces[b[0]], a[1], b[1]):
            continue
        links[a], links[b] = b, a
    links = {
        a: b for a, b in links.items() if a[0] not in blocked and b[0] not in blocked
    }
    seen = set()
    for start, trace in enumerate(traces):
        if start in seen or not _in_scope(board, trace):
            continue
        for side in (0, 1):
            if (start, side) in links:
                continue
            i = start
            points = [(trace.a, trace.b)[side]]
            ids = []
            while i not in seen:
                seen.add(i)
                t = traces[i]
                xy = (t.b, t.a)[side]
                name = t.primitive_id or f"track:{i}"
                if len(points) > 1 and _parallel(
                    complex(*points[-1]) - complex(*points[-2]),
                    complex(*xy) - complex(*points[-1]),
                ):
                    points.pop()
                    ids[-1].append(name)
                else:
                    ids.append([name])
                points.append(xy)
                step = links.get((i, 1 - side))
                if step is None:
                    break
                i, side = step
            if points[0] > points[-1]:
                points.reverse()
                ids = [part[::-1] for part in reversed(ids)]
            yield trace, points, ids
            break


def _parallel(a, b):
    # Allow small angular noise from rounded native coordinates.
    relative = a.conjugate() * b
    return relative.real > 0 and abs(relative.imag) <= 1e-4 * abs(relative)


def _shift(points, width, limit):
    a, b, c, d = (complex(*p) for p in points)
    arm, step, exit_arm = b - a, c - b, d - c
    if not _parallel(arm, exit_arm):
        return None
    if min(abs(arm), abs(exit_arm)) < max(width * 2, abs(step)):
        return None
    relative = arm.conjugate() * step / abs(arm)
    if relative.real < -1e-6 or abs(relative.imag) > width * limit + 1e-9:
        return None
    return relative.imag


def _anchored(group, a, b):
    return group and len(group[1].query(LineString([a, b]), predicate="intersects"))


def routing_jogs(board, *, max_offset_widths=2.0):
    """Find small lateral steps in open, equal-width centerline runs.

    Each step joins parallel arms at least two track widths long and at
    least as long as the step. Consecutive steps sharing an arm are grouped.
    The threshold is in track widths. Review obstacles, return paths, pair
    coupling and length tuning before deciding whether to simplify a run.
    """
    dimension(max_offset_widths, positive=True)
    return _jogs(
        board,
        track_details(board.traces, shorter_than=0),
        _indices(board, include_vias=True),
        max_offset_widths,
    )


def _jogs(board, details, contacts, max_offset_widths=2.0):
    evidence = board.evidence
    index, unresolved = contacts
    unresolved = [*unresolved, *details.get("unresolved", ())]
    findings = []
    windows = 0
    for t, points, ids in _runs(board, index, details):
        steps = {}
        group = index.get((t.net, t.layer))
        for i in range(len(points) - 3):
            windows += 1
            offset = _shift(points[i : i + 4], t.width, max_offset_widths)
            if offset is None:
                continue
            if _anchored(group, points[i + 1], points[i + 2]):
                continue
            steps[i] = offset
        for i in list(steps):
            if i not in steps:
                continue
            last = i
            offsets = [steps.pop(i)]
            while last + 2 in steps and not _anchored(
                group, points[last + 2], points[last + 3]
            ):
                last += 2
                offsets.append(steps.pop(last))
            findings.append(
                {
                    "kind": "jog" if i == last else "compound_jog",
                    "net": t.net,
                    "layer": t.layer,
                    "xy": points[i + 1],
                    "primitive_ids": [
                        uid for group_ids in ids[i : last + 3] for uid in group_ids
                    ],
                    "points": points[i : last + 4],
                    "width_mm": t.width,
                    "offsets_mm": offsets,
                }
            )
    return {
        "evidence": evidence,
        "coverage": {"segments": len(board.traces), "windows": windows},
        "max_offset_widths": max_offset_widths,
        "findings": findings,
        "unresolved": unresolved,
    }
