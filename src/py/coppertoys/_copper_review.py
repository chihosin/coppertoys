"""Copper contour and coverage observations in board millimetres."""

from cmath import phase
from collections import defaultdict
from itertools import groupby
from math import degrees

from shapely import MultiPolygon, Point, Polygon, STRtree, get_parts, prepare, union_all
from shapely.geometry.polygon import orient

from ._assessment import dimension
from ._notches import _validate
from .copper import CopperBoard
from .geometry import features, stroke
from .measurements import _require_physical


def track_coverage(board: CopperBoard) -> dict:
    """Find entire trace strokes covered by same-net zones on the same layer.

    Compare pre-drill footprints including round end caps. Zones include fixed
    fills and planes. The comparison freezes the existing fill. Coverage alone
    cannot predict a fresh repour, continuity, current capacity or redundancy.
    """
    _require_physical(board)
    fills = defaultdict(list)
    for net, layer, area in board.zones:
        if not area.is_valid or area.is_empty or layer not in board.layers:
            raise ValueError("Invalid zone or unknown copper layer")
        if net:
            fills[layer, net].append(area)
    merged = {}
    findings, unknown = [], []
    counts = {}
    for i, trace in enumerate(board.traces):
        key = trace.layer, trace.net
        row = {
            "net": trace.net,
            "layer": trace.layer,
            "xy": tuple((a + b) / 2 for a, b in zip(trace.a, trace.b)),
            "primitive_ids": [trace.primitive_id or f"track:{i}"],
        }
        if not trace.net or trace.layer not in board.layers:
            unknown.append(dict(row, reason="missing net or invalid layer"))
            continue
        shape = stroke(trace)
        count = counts.setdefault(
            key,
            {
                "layer": trace.layer,
                "net": trace.net,
                "traces": 0,
                "covered": 0,
                "partial": 0,
            },
        )
        count["traces"] += 1
        if key not in fills:
            continue
        if key not in merged:
            merged[key] = union_all(fills[key])
            prepare(merged[key])
        fill = merged[key]
        if fill.covers(shape):
            count["covered"] += 1
            findings.append(dict(row, width_mm=trace.width, area_mm2=shape.area))
        elif fill.intersects(shape) and fill.intersection(shape).area:
            count["partial"] += 1
    return {
        "evidence": board.evidence,
        "findings": findings,
        "unresolved": unknown,
        "coverage": {
            "traces": len(board.traces),
            "covered": len(findings),
            "by_layer_net": [counts[k] for k in sorted(counts)],
        },
    }


def _ray(points, i, step, distance):
    """Follow one incident edge across short chords to the requested scale."""
    origin = prev = points[i]
    remaining = distance
    for j in range(1, len(points)):
        end = points[(i + step * j) % len(points)]
        length = abs(end - prev)
        if length >= remaining:
            return prev - origin + (end - prev) * (remaining / length)
        remaining -= length
        prev = end
    return 0j


def _angle(a, b):
    return degrees(phase(a.conjugate() * b))


def _corners(area, probe, tolerance):
    limit = 90 - tolerance
    for poly in get_parts(area):
        part = orient(poly, sign=1)
        for ring in (part.exterior, *part.interiors):
            coords = [xy for xy, _ in groupby(ring.coords)][:-1]
            points = [complex(*xy) for xy in coords]
            for i, p in enumerate(points):
                # With copper to the left of the oriented ring, only a
                # positive turn between the outward rays is an empty wedge.
                a, b = points[i - 1] - p, points[(i + 1) % len(points)] - p
                if not tolerance < _angle(a, b) < limit:
                    continue
                left, right = (_ray(points, i, s, probe) for s in (-1, 1))
                far = _angle(left, right)
                if (
                    min(abs(left), abs(right)) < 0.9 * probe
                    or not tolerance < far < limit
                ):
                    continue
                u, v = (_ray(points, i, s, probe / 2) for s in (-1, 1))
                # Cancel the leading curvature term in each chord's direction.
                # Reject angles that depend on one facet of a polygonized arc.
                angle = _angle(4 * u - left, 4 * v - right)
                if tolerance < angle < limit and tolerance < _angle(u, v) < limit:
                    samples = []
                    for edge in (a, b):
                        sample = p + edge * min(0.5, probe / (2 * abs(edge)))
                        samples.append(Point(sample.real, sample.imag))
                    yield coords[i], angle, far, samples


def _contours(board, layer, image):
    if image is not None:
        sources = [
            (f.net, f.name, f.geometry)
            for f in features(board)
            if f.kind not in ("hole", "opening") and layer in f.layers
        ]
        yield layer, image, sources
        return
    groups = defaultdict(list)
    for net, side, shape, name, _ in board.conductors():
        if layer is None or layer == side:
            # Two terminals without net assignments have no common identity.
            key = (side, net, None if net else name)
            groups[key].append((net, name, shape))
    for (side, _, _), sources in groups.items():
        yield side, union_all([g for _, _, g in sources]), sources


def copper_notches(
    board: CopperBoard,
    *,
    layer: int | None = None,
    image: Polygon | MultiPolygon | None = None,
    probe_mm: float = 0.04,
    angle_tolerance_deg: float = 1.0,
    match_tolerance_mm: float = 0.0015,
) -> dict:
    """Find acute voids at joins on physical copper, with or without artwork.

    Scan post-drill same-net unions, or a caller-registered, polarity-resolved
    image on a named physical layer as supplied. Image attribution relies on
    nearby design edges within match_tolerance_mm. Uncertain nets stay unresolved.
    Require the void to persist along both sides at half and full probe_mm.
    Smaller details and angles near 0 or 90 degrees can be excluded. The
    reported angle estimates the local tangent, and probe_angle spans the
    full sample. These are geometric observations, independent of DRC.

    Intrinsic corners on a single object (often thermal reliefs) are summarized
    separately by count and sharpest example per layer and primitive.
    """
    _require_physical(board)
    _validate(angle_tolerance_deg, match_tolerance_mm)
    dimension(probe_mm, positive=True)
    if layer is not None and (type(layer) is not int or layer not in board.layers):
        raise ValueError("Unknown physical layer")
    if image is not None and (
        layer is None
        or not isinstance(image, (Polygon, MultiPolygon))
        or image.is_empty
        or not image.is_valid
    ):
        raise ValueError("Expected a physical layer and registered copper polygons")
    findings, unknown, intrinsic = [], [], {}
    distance = match_tolerance_mm if image is not None else 1e-8
    for side, contour, sources in _contours(board, layer, image):
        tree = STRtree([g.boundary for _, _, g in sources])
        for xy, angle, far, samples in _corners(contour, probe_mm, angle_tolerance_deg):
            # A trace ending at the vertex need not form either exposed edge.
            nearby = tree.query(Point(xy), predicate="dwithin", distance=distance)
            owners = [
                {i for i in nearby if tree.geometries[i].distance(q) <= distance}
                for q in samples
            ]
            ids = owners[0] | owners[1]
            nets = {sources[i][0] for i in ids}
            names = sorted({sources[i][1] for i in ids})
            net = next(iter(nets)) if len(nets) == 1 else None
            row = {
                "layer": side,
                "net": net,
                "xy": xy,
                "angle": angle,
                "probe_angle": far,
                "primitive_ids": names,
            }
            if not net or not all(owners):
                unknown.append(
                    dict(row, reason="missing or ambiguous copper attribution")
                )
            elif len(names) > 1:
                findings.append(row)
            else:
                key = side, net, names[0]
                sample = intrinsic.get(key)
                count = sample["count"] if sample else 0
                if sample and sample["angle"] <= angle:
                    row = sample
                intrinsic[key] = dict(row, count=count + 1)
    return {
        "evidence": board.evidence,
        "source": "image" if image is not None else "post_drill",
        "probe_mm": probe_mm,
        "angle_tolerance_deg": angle_tolerance_deg,
        "match_tolerance_mm": distance,
        "findings": sorted(findings, key=lambda r: (r["angle"], r["layer"], r["xy"])),
        "intrinsic": [intrinsic[k] for k in sorted(intrinsic)],
        "unresolved": unknown,
        "coverage": {
            "layers": list(board.layers) if layer is None else [layer],
            "joins": len(findings),
            "intrinsic": sum(row["count"] for row in intrinsic.values()),
            "unresolved": len(unknown),
        },
    }
