"""Measure actual native films, separate from design geometry. Millimetres, Y down."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
from math import cos, isfinite, pi, ulp
from zipfile import ZipFile

from gerbonara import graphic_primitives as gp
from gerbonara.utils import MM, approximate_arc
from shapely import LineString, Point, Polygon, STRtree, box, get_parts, union_all
from shapely.affinity import rotate, scale

from .native_films import _LAYER_FILMS, _drill, _gerber, _inner_films

_ARC_ERROR = 0.001
_QUADRANT_SEGMENTS = 64


def _open_archive(archive):
    return nullcontext(archive) if isinstance(archive, ZipFile) else ZipFile(archive)


def _shape(prim, tolerance):
    if isinstance(prim, gp.Circle):
        return Point(prim.x, prim.y).buffer(prim.r, quad_segs=_QUADRANT_SEGMENTS)
    if isinstance(prim, gp.Rectangle):
        x, y, w, h = prim.x, prim.y, prim.w / 2, prim.h / 2
        angle = prim.rotation
        if angle % pi == pi / 2:
            angle = -angle
        return rotate(
            box(x - w, y - h, x + w, y + h),
            angle,
            origin=(x, y),
            use_radians=True,
        )
    if isinstance(prim, gp.ArcPoly):
        pts = (
            prim.approximate_arcs(max_error=tolerance).outline
            if any(prim.arc_centers)
            else prim.outline
        )
        poly = Polygon(pts)
        if not poly.is_valid:
            # Native compound pours can walk an internal cutline twice in opposite
            # directions. Accept only zero-area seams, never guess at a crossing.
            from shapely import make_valid

            repaired = union_all([g for g in get_parts(make_valid(poly)) if g.area > 0])
            if abs(repaired.area - poly.area) > 1e-8 or repaired.is_empty:
                raise ValueError("Ambiguous Gerber region")
            return repaired
        return poly
    if isinstance(prim, gp.Arc):
        points = list(
            approximate_arc(
                prim.cx,
                prim.cy,
                prim.x1,
                prim.y1,
                prim.x2,
                prim.y2,
                prim.clockwise,
                max_error=tolerance,
            )
        )
    elif isinstance(prim, gp.Line):
        points = [(prim.x1, prim.y1), (prim.x2, prim.y2)]
    else:
        raise TypeError(f"Unsupported primitive {type(prim).__name__}")
    return LineString(points).buffer(prim.width / 2, quad_segs=_QUADRANT_SEGMENTS)


def film_geometry(
    archive, side, kind, *, arc_error=_ARC_ERROR, expected_layer=None, _precision=None
):
    """Resolve dark and clear runs in draw order, including zero-offset flashes."""
    from math import isfinite

    if not isfinite(arc_error) or arc_error <= 0:
        raise ValueError("Invalid arc tolerance")
    with _open_archive(archive) as z:
        spec = _LAYER_FILMS[side][kind]
        if z.namelist().count(spec[0]) != 1:
            raise ValueError("Expected one native film")
        film, _ = _gerber(z, spec, expected_layer=expected_layer)
    return gerber_geometry(film, arc_error=arc_error, _precision=_precision)


def inner_copper(archive, layers):
    """Read Pro inner films in physical order, keyed by saved copper layer ID."""
    specs = _inner_films(layers)
    images = {}
    with _open_archive(archive) as z:
        names = [name for name in z.namelist() if name.startswith("Gerber_InnerLayer")]
        if sorted(names) != sorted(name for name, _ in specs.values()):
            raise ValueError("Unexpected, missing or duplicate inner copper film")
        for layer, spec in zip(layers[1:-1], specs.values(), strict=True):
            film, _ = _gerber(z, spec, stack=layers)
            images[layer] = gerber_geometry(film)
    return images


def _chord_error(prim, tolerance):
    if isinstance(prim, gp.ArcPoly):
        return tolerance if any(prim.arc_centers) else 0.0
    if isinstance(prim, gp.Rectangle):
        return 0.0
    radius = prim.r if isinstance(prim, gp.Circle) else prim.width / 2
    sagitta = radius * (1 - cos(pi / (4 * _QUADRANT_SEGMENTS)))
    return sagitta + (tolerance if isinstance(prim, gp.Arc) else 0.0)


def gerber_geometry(film, *, arc_error=_ARC_ERROR, _precision=None):
    """Resolve an independently parsed Gerber film, preserving draw polarity."""
    from itertools import groupby
    from math import isfinite

    if not isfinite(arc_error) or arc_error <= 0:
        raise ValueError("Invalid arc tolerance")
    image = Polygon()
    primitives = (p for obj in film.objects for p in obj.to_primitives(MM))
    for dark, run in groupby(primitives, key=lambda p: p.polarity_dark):
        shapes = []
        for p in run:
            shapes.append(_shape(p, arc_error))
            if _precision is not None:
                _precision["curve_error"] = max(
                    _precision.get("curve_error", 0), _chord_error(p, arc_error)
                )
        if any(s.is_empty or not s.is_valid for s in shapes):
            raise ValueError("Invalid or unsupported film geometry")
        batch = union_all(shapes)
        image = image.union(batch) if dark else image.difference(batch)
    if image.is_empty or not image.is_valid:
        raise ValueError("Missing positive image")
    return scale(image, yfact=-1, origin=(0, 0))


def aperture_map(image, targets, *, omitted=()):
    """Map window connectivity to caller-selected pad IDs or expected windows.

    No per-pad clipping before connectivity analysis. Multiple targets on one
    window and missing windows are evidence for a recipe to classify.
    """
    omitted = set(omitted)
    if image.is_empty and not omitted:
        raise ValueError("Empty aperture check")
    return _aperture_map(image, targets, omitted)


def _aperture_map(image, targets, omitted):
    if not omitted <= targets.keys():
        raise ValueError("Unknown omitted target")
    if not targets or not image.is_valid:
        raise ValueError("Empty aperture check")
    windows = list(get_parts(image))
    index = STRtree(windows)
    groups = [[] for _ in windows]
    entries = {}
    for key, shape in targets.items():
        if shape.is_empty or not shape.is_valid or shape.area <= 0:
            raise ValueError(f"Invalid target {key}")
        ids = sorted(
            int(i)
            for i in index.query(shape)
            if windows[i].intersection(shape).area > 1e-10
        )
        for i in ids:
            groups[i].append(key)
        entries[key] = {"windows": ids, "uncovered_area": shape.difference(image).area}
    expected = union_all([g for k, g in targets.items() if k not in omitted])
    actual = union_all([g for g, names in zip(windows, groups) if names])
    return {
        "targets": entries,
        "shared": [g for g in groups if len(g) > 1],
        "missing": [
            k for k, v in entries.items() if not v["windows"] and k not in omitted
        ],
        "omitted": sorted(omitted),
        "unexpected": sorted(k for k in omitted if entries[k]["windows"]),
        "count": sum(bool(g) for g in groups),
        "extra_area": actual.difference(expected).area,
        "missing_area": expected.difference(actual).area,
    }


def drill_geometry(archive, role):
    """Return native Excellon hole extents as (x, y, width, height) including slots."""
    with _open_archive(archive) as z:
        film, _ = _drill(z, role)
    result = []
    for item in film.objects:
        (x, y), (u, v) = item.bounding_box(MM)
        result.append(((x + u) / 2, -(y + v) / 2, u - x, v - y))
    return result


def overlap_patches(intersection):
    """Return all positive-area film intersections in mm, including tiny slivers."""
    if not intersection.is_valid:
        raise ValueError("Invalid film intersection")

    def patches(shape):
        if shape.geom_type in ("GeometryCollection", "MultiPolygon"):
            for part in get_parts(shape):
                yield from patches(part)
        elif shape.area > 0:
            yield {
                "bounds": shape.bounds,
                "xy": shape.representative_point().coords[0],
                "area_mm2": shape.area,
            }

    return sorted(patches(intersection), key=lambda row: row["bounds"])


@dataclass(frozen=True)
class Drill:
    """Physical tool sweep in board mm, independent of Excellon record order."""

    source: str
    plated: bool
    diameter: float
    ends: tuple[tuple[float, float], ...]

    def __post_init__(self):
        if (
            len(self.ends) not in (1, 2)
            or len(set(self.ends)) != len(self.ends)
            or type(self.plated) is not bool
            or not isfinite(self.diameter)
            or self.diameter <= 0
            or any(len(p) != 2 or not all(map(isfinite, p)) for p in self.ends)
        ):
            raise ValueError(f"Invalid drill {self.source}")

    @property
    def _axis(self):
        return Point(self.ends[0]) if len(self.ends) == 1 else LineString(self.ends)

    @property
    def _roundoff(self):
        return 2 * (ulp(self.diameter) + max(ulp(v) for p in self.ends for v in p))

    def _gap(self, image):
        if image.is_empty:
            return float("inf")
        gap = self._axis.distance(image) - self.diameter / 2
        return 0.0 if abs(gap) <= self._roundoff else gap

    @property
    def sweep(self):
        return self._axis.buffer(self.diameter / 2, quad_segs=96)


def _window_hits(hit, sweep, index, curve_error):
    distance = hit.diameter / 2 + curve_error + hit._roundoff
    positive, uncertain = {}, []
    touching = False
    for i in sorted(
        map(int, index.query(hit._axis, predicate="dwithin", distance=distance))
    ):
        window = index.geometries[i]
        gap = hit._gap(window)
        if curve_error and abs(gap) <= curve_error:
            uncertain.append(i)
        elif gap < 0:
            overlap = sweep.intersection(window)
            if overlap.area > 0:
                positive[i] = overlap
            else:
                uncertain.append(i)
        elif gap == 0:
            touching = True
    return positive, uncertain, touching


def _paste_drills(
    image, targets, stencil, vias, excluded, evidence, *, reason=None, curve_error=0.0
):
    """Measure one registered face. Each saved via owns one physical operation."""
    from ._assessment import assessment

    sources = list(vias)
    if reason is not None:
        return {
            **assessment(
                evidence,
                sources,
                [],
                unresolved=[{"reason": reason}],
                excluded=excluded,
            ),
            "eligible": len(vias),
            "checked": 0,
            "affected": None,
            "unassigned": None,
            "lands": {},
            "treatment": "unknown",
        }

    hits = list(vias.values())
    sweeps = [hit.sweep for hit in hits]
    index = STRtree(sweeps)
    windows = list(get_parts(image))
    window_index = STRtree(windows)
    unresolved = []
    overlaps = []
    rows = []
    for source, hit, sweep in zip(sources, hits, sweeps, strict=True):
        positive, uncertain, touching = _window_hits(
            hit, sweep, window_index, curve_error
        )
        overlap = union_all(list(positive.values())) if positive else Polygon()
        if positive:
            relation, status = "positive_area", "review"
            if uncertain:
                unresolved.append(
                    {
                        "check": "paste_drill",
                        "layer": evidence["layer"],
                        "objects": [source],
                        "operation": hit.source,
                        "windows": uncertain,
                        "reason": "unresolved_precision",
                    }
                )
        elif uncertain:
            relation, status = "unresolved_precision", "unresolved"
        elif touching:
            relation, status = "touching", "measured"
        else:
            relation, status = "disjoint", "measured"
        overlaps.append(overlap)
        rows.append(
            {
                "check": "paste_drill",
                "layer": evidence["layer"],
                "objects": [source],
                "operation": hit.source,
                "ends": hit.ends,
                "drill_mm": hit.diameter,
                "status": status,
                "relation": relation,
                "overlap_mm2": None if status == "unresolved" else overlap.area,
                "windows": list(positive),
                **({"uncertain_windows": uncertain} if uncertain else {}),
                "treatment": "unknown",
            }
        )

    lands = {}
    for key, land in targets.items():
        target = stencil["targets"][key]
        drills = []
        affected = []
        printed = land.intersection(image)
        for i in sorted(index.query(land)):
            if hits[i]._gap(land) < 0 and sweeps[i].intersection(land).area > 0:
                drills.append(sources[i])
                if (
                    overlaps[i].area
                    and hits[i]._gap(printed) < 0
                    and overlaps[i].intersection(land).area > 0
                ):
                    affected.append(sources[i])
                    rows[i]["objects"].insert(-1, key)
        lands[key] = {
            "windows": target["windows"],
            "area_mm2": land.area,
            "covered_mm2": printed.area,
            "drills": drills,
            "affected": affected,
            "omitted": key in stencil["omitted"],
        }

    result = assessment(
        evidence, sources, rows, unresolved=unresolved, excluded=excluded
    )
    checked = sum(row["status"] != "unresolved" for row in rows)
    return {
        **result,
        "eligible": len(vias),
        "curve_error_mm": curve_error,
        "checked": checked,
        "affected": len(result["advisory"]) if checked else None,
        "unassigned": [
            row["objects"][0] for row in result["advisory"] if len(row["objects"]) == 1
        ],
        "lands": lands,
        "treatment": "unknown",
    }


def drill_operations(archive, role):
    """Decode round hits and individual straight routes. Reject curved routes."""
    from gerbonara.graphic_objects import Flash, Line

    from .native_films import _DRILL_FILMS

    with _open_archive(archive) as z:
        film, _ = _drill(z, role)
    result = []
    for i, raw in enumerate(film.objects):
        source = f"{_DRILL_FILMS[role][0]}:{i + 1}"
        item = raw.converted(MM)
        if isinstance(item, Flash):
            ends = ((item.x, -item.y),)
        elif isinstance(item, Line):
            ends = ((item.x1, -item.y1), (item.x2, -item.y2))
        else:
            raise ValueError(f"Unsupported drill route {source}")  # noqa: TRY004
        result.append(
            Drill(
                source, item.aperture.plated, item.aperture.equivalent_width(MM), ends
            )
        )
    return result


def design_drills(project):
    """Recover exact transformed axes from the saved pad and cutout paths."""
    from .fab import FabView

    return _view_drills(FabView.from_project(project))


def _view_drills(view):
    from .fab.films import drill

    groups = {"plated": [], "non_plated": [], "via_subset": []}
    for layer in ("DRILLS", "SLOTS"):
        for item in view.layers[layer]:
            diameter, ends = drill(item)
            hit = Drill(item.source, item.plated, diameter, tuple(ends))
            groups["plated" if item.plated else "non_plated"].append(hit)
            if item.kind == "via":
                groups["via_subset"].append(hit)
    return groups
