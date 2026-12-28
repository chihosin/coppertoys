"""Empty wedges between exposed pad and trace edges, in board mm."""

from cmath import phase
from collections import defaultdict
from itertools import pairwise
from math import cos, degrees, pi, sqrt
from typing import NamedTuple

from shapely import Point, STRtree, get_parts, union_all
from shapely.geometry.polygon import orient

from ._assessment import dimension, pad_id
from .geometry import _via_features, stroke
from .measurements import _require_physical


def _sources(board, layer=None):
    lands, tracks = defaultdict(list), defaultdict(list)
    for p in board.pads:
        if not p.net or (not p.plated and not p.hole.is_empty):
            continue
        for number in p.layers:
            if layer is None or number == layer:
                lands[number, p.net].append((p, p.land(number)))
    for i, t in enumerate(board.traces):
        if t.net and (t.layer, t.net) in lands:
            tracks[t.layer, t.net].append(
                ((t.net, t.primitive_id or f"track:{i}"), stroke(t))
            )
    for key in sorted(tracks):
        yield key, lands[key], tracks[key]


class _Edge(NamedTuple):
    start: complex
    chord: complex
    arc: tuple | None

    def normal_offset(self, mid):
        # A flat pad provides a local reference for registration across
        # the pad edge. A curved pad has no single normal along the chord.
        if self.arc:
            return 0j
        return 1j * self.chord * ((self.start - mid) / self.chord).imag

    def direction_error(self, mid, ray):
        # Compare unit directions independent of winding and chord length.
        # Film and source may sample the same arc at different resolutions.
        _, axis = _tangent(self.arc, mid, self.chord, mid)
        return abs((axis.conjugate() * ray).imag) / abs(axis)


def _local_edge(boundary, sample):
    """Find the chord containing the projection on the uncut source."""
    ring = min(get_parts(boundary), key=sample.distance)
    points = [complex(x, y) for x, y in ring.coords]
    chords = [b - a for a, b in pairwise(points)]
    offset = ring.project(sample)
    for i, chord in enumerate(chords):
        offset -= abs(chord)
        if offset <= 0:
            break
    return _Edge(points[i], chord, _arc(points, chords, i))


def _arc(points, chords, i):
    """Recover the local ellipse from the original, uncut boundary.

    Equal angular steps on a circle remain equal parameter steps after
    scaling and rotation. Successive chords obey a + c = 2 cos(step) b.
    Require the same relation twice, including at a straight/arc join.
    """
    if len(points) < 9:
        return None
    for start in (i - 1, i - 2, i, i - 3):
        a, b, c, d = (chords[k % len(chords)] for k in range(start, start + 4))
        if not b or not c:
            continue
        step = (a + c) / (2 * b)
        cosine = step.real
        # Require at least four segments per quadrant. Coarser motifs
        # such as an octagonal pad retain their actual flat facets.
        if (
            abs(step.imag) > 1e-9
            or not cos(pi / 8) - 1e-9 <= cosine < 1 - 1e-9
            or abs((b + d) / (2 * c) - cosine) > 1e-9
        ):
            continue
        # At the vertex between a and b the ellipse is C + u cos(t) + v sin(t)
        # with t=0. Complex numbers represent XY vectors in the board plane.
        u = (a - b) / (2 * (1 - cosine))
        v = (a + b) / (2 * sqrt(1 - cosine**2))
        if (u.conjugate() * v).imag:
            return points[(start + 1) % len(chords)] - u, u, v
    return None


def _tangent(arc, vertex, ray, estimate):
    """Return the foot and oriented direction of the tangent near estimate."""
    if arc is None:
        return vertex, ray
    center, u, v = arc
    # Invert the two axes, project onto the unit circle, then transform
    # the radius and its perpendicular back to the board plane.
    z = estimate - center
    hit = (
        complex((z.conjugate() * v).imag, (u.conjugate() * z).imag)
        / (u.conjugate() * v).imag
    )
    if not hit:
        return vertex, ray
    hit /= abs(hit)
    foot = center + u * hit.real + v * hit.imag
    tangent = v * hit.real - u * hit.imag
    return foot, tangent if (ray.conjugate() * tangent).real >= 0 else -tangent


def _gap(point, a, b, first, second):
    """Intersect the local tangents until both touch at the same point."""
    if not first and not second:
        return degrees(phase(a.conjugate() * b))
    estimate = point
    for _ in range(12):
        p, left = _tangent(first, point, a, estimate)
        q, right = _tangent(second, point, b, estimate)
        cross = (left.conjugate() * right).imag
        if not cross:
            return 0
        hit = p + left * ((q - p).conjugate() * right).imag / cross
        if abs(hit - estimate) < 1e-10:
            return degrees(phase(left.conjugate() * right)) % 360
        estimate = hit
    # An intersection of chords alone does not prove a curved notch.
    return 0


def _edges(image):
    for part in get_parts(image):
        if part.area <= 0:
            continue
        poly = orient(part, sign=1)
        for ring in (poly.exterior, *poly.interiors):
            vertices = list(ring.coords)[:-1]
            for i, xy in enumerate(vertices):
                q = complex(*xy)
                a = complex(*vertices[i - 1]) - q
                b = complex(*vertices[(i + 1) % len(vertices)]) - q
                # A positive cross product selects empty wedges below 180
                # degrees, including inside holes. Outward copper tips fail it.
                if (a.conjugate() * b).imag > 0:
                    yield xy, q, a, b


def _owners(tree, point, samples, directions, tolerance, offset=0j):
    """Match the incident half-edge, even for sub-tolerance film chords."""
    for i in tree.query(point, predicate="dwithin", distance=tolerance):
        boundary = tree.geometries[i]
        matches = []
        for side, sample in enumerate(samples):
            if boundary.distance(sample) > tolerance:
                continue
            # Keep both distance checks in the original film coordinates.
            if offset:
                sample = Point(sample.x + offset.real, sample.y + offset.imag)
            edge = _local_edge(boundary, sample)
            # The source ring may run in either direction. Its local chord
            # must align more closely with this ray than with the other.
            alignment = [abs((edge.chord.conjugate() * d).real) for d in directions]
            if alignment[side] > alignment[1 - side]:
                matches.append((i, side, edge))
        if len(matches) == 1:
            yield matches[0]


def _scan(image, lands, tracks, layer, angle_tol, match):
    pads = STRtree([g.boundary for _, g in lands])
    strokes = STRtree([g.boundary for _, g in tracks])
    hits = {}
    for xy, point, a, b in _edges(image):
        q = Point(xy)
        midpoints = point + a / 2, point + b / 2
        samples = [Point(p.real, p.imag) for p in midpoints]
        directions = a / abs(a), b / abs(b)
        for i, side, pad_edge in _owners(pads, q, samples, directions, match):
            pad, land = lands[i]
            offset = pad_edge.normal_offset(midpoints[side])
            candidates = []
            for j, other, track_edge in _owners(
                strokes, q, samples, directions, match, offset
            ):
                if side == other:
                    continue
                (net, name), track = tracks[j]
                if net != pad.net or not land.relate_pattern(track, "2********"):
                    continue
                mid = midpoints[other] + offset
                error = track_edge.direction_error(mid, directions[other])
                candidates.append((error, name, track_edge.arc))
            # Resolve competing strokes before testing the angle. A nearby
            # round cap can be within tolerance of a short straight entry.
            if not candidates:
                continue
            best = min(error for error, _, _ in candidates)
            for error, name, track_arc in candidates:
                # Keep numerical ties, including reversed copies of a stroke.
                if error > best + 1e-9:
                    continue
                arcs = (track_arc, pad_edge.arc) if side else (pad_edge.arc, track_arc)
                angle = _gap(point + offset, a, b, *arcs)
                if not angle_tol < angle < 90 - angle_tol:
                    continue
                key = (net, pad_id(pad), xy)
                if key not in hits:
                    hits[key] = {
                        "ref": pad.ref,
                        "pin": pad.pin,
                        "local_id": pad.local_id,
                        "layer": layer,
                        "net": net,
                        "xy": xy,
                        "angle": angle,
                        "pad_edge_mm": abs((a, b)[side]),
                        "track_edge_mm": abs((b, a)[side]),
                        "primitive_ids": set(),
                    }
                hits[key]["primitive_ids"].add(name)
    for key in sorted(hits):
        hit = hits[key]
        yield dict(hit, primitive_ids=sorted(hit["primitive_ids"]))


def _validate(angle, match):
    if dimension(angle) >= 45:
        raise ValueError("Expected an angular tolerance below 45 degrees")
    dimension(match, positive=True)


def _clip(area, edge, drills):
    if not edge.covers(area):
        area = area.intersection(edge)
    indices = drills.query(area, predicate="intersects")
    if len(indices):
        area = area.difference(union_all(drills.geometries[indices]))
    return area


def pad_notches(board, *, angle_tolerance_deg=0.01, match_tolerance_mm=1e-6):
    """Check pad-to-trace gaps on named nets. Plans have no exposed result.

    Preview includes lands and stroked tracks. Exposed copper also includes
    physical fills, via lands and via drills. Both respect the board profile
    and pad drills.
    """
    _validate(angle_tolerance_deg, match_tolerance_mm)
    evidence = board.evidence
    preview = []
    exposed = None if evidence == "plan" else []
    holes = [p.hole for p in board.pads if not p.hole.is_empty]
    pad_drills = STRtree(holes)
    via_holes = []
    extra = defaultdict(list)
    if exposed is not None:
        for item in _via_features(board.vias, board.layers):
            if item.kind == "hole":
                via_holes.append(item.geometry)
            else:
                for layer in item.layers:
                    extra[layer, item.net].append(item.geometry)
        for net, layer, area in board.zones:
            extra[layer, net].append(area)
    via_drills = STRtree(via_holes)
    drills = STRtree(holes + via_holes) if via_holes else pad_drills
    for key, lands, tracks in _sources(board):
        args = lands, tracks, key[0], angle_tolerance_deg, match_tolerance_mm
        base = union_all([g for _, g in lands + tracks])
        outline = _clip(base, board.edge, pad_drills)
        hits = list(_scan(outline, *args))
        preview.extend(hits)
        if exposed is None:
            continue
        if extra[key] or len(via_drills.query(outline, predicate="intersects")):
            metal = union_all([base, *extra[key]])
            hits = _scan(_clip(metal, board.edge, drills), *args)
        exposed.extend(hits)
    return {
        "evidence": evidence,
        "preview": preview,
        "exposed": exposed,
        "angle_tolerance_deg": angle_tolerance_deg,
        "match_tolerance_mm": match_tolerance_mm,
    }


def artwork_pad_notches(
    board, layer, image, *, angle_tolerance_deg=0.01, match_tolerance_mm=0.0015
):
    """Scan one registered, polarity-resolved copper image in board mm.

    Use design edges for attribution. The image alone has no net identity.
    When several strokes match, compare their local directions with the
    film edge before measuring the gap. Report positions in film coordinates.
    """
    _require_physical(board)
    _validate(angle_tolerance_deg, match_tolerance_mm)
    if (
        type(layer) is not int
        or layer not in board.layers
        or image.is_empty
        or not image.is_valid
        or image.geom_type not in {"Polygon", "MultiPolygon"}
    ):
        raise ValueError("Expected registered copper on a physical layer")
    lands, tracks = [], []
    for _, pads, traces in _sources(board, layer):
        lands.extend(pads)
        tracks.extend(traces)
    if not lands:
        return []
    return list(
        _scan(image, lands, tracks, layer, angle_tolerance_deg, match_tolerance_mm)
    )
