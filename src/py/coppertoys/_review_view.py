"""Single-layer inspection views in top-view board coordinates."""

from html import escape
from math import dist, isfinite
from typing import NamedTuple

from shapely import LineString, Point, STRtree, box, total_bounds, union_all

from ._assessment import dimension, pad_id
from ._notches import _clip, _scan
from ._routing_review import _crossings
from .copper import CopperBoard, PlanGeometry
from .fab.illustration import Style, contour
from .fab.solid import polygons
from .fab.svg import _num
from .geometry import _JUNCTION_TOLERANCE, _primitives, features, track_details

_INK = {
    "pour": ("#bc713d", "#384962"),
    "track": ("#ffa85b", "#6682a2"),
    "pad": ("#ffda8b", "#86aac6"),
    "via": ("#ffe9af", "#a4bbd4"),
    "hole": ("#070e18", "#070e18"),
}


def _path(shape):
    rings = (
        ring.coords
        for poly in polygons(shape)
        for ring in (poly.exterior, *poly.interiors)
    )
    return contour(rings, Style(line_mode="lines"))


def _items(board, layer):
    if isinstance(board, PlanGeometry):
        layers = {1, 2, *(t.layer for t in board.traces)}
        for pad in board.pads:
            layers.update(pad.layers)
        source = _primitives(board, tuple(layers))
    else:
        layers = board.layers
        source = features(board)
    if type(layer) is not int or layer not in layers:
        raise ValueError("Select a known copper layer")
    return [f for f in source if layer in f.layers and f.kind in _INK]


def review_svg(
    board: CopperBoard | PlanGeometry,
    *,
    layer: int,
    xy: tuple[float, float] | None = None,
    focus: str | None = None,
    net: str | None = None,
    span_mm: float | None = None,
    pours: bool = True,
) -> str:
    """Draw a square, top-view copper crop with drill holes on a physical layer.

    Center on a pad (`REF.PIN` or `REF.PIN#local_id`) or board `xy` in mm.
    The local span defaults to 4 mm. Without a center, fit the selected net
    or the board. A focused pad highlights its own net unless overridden.
    `pours=False` hides all zone geometry, including fixed fills and planes,
    without changing the frame. Plan geometry contains no zones and only
    identifies outer layers and layers represented by pads or tracks.
    """
    evidence = board.evidence
    if type(pours) is not bool or (focus is not None and xy is not None):
        raise ValueError("Use a boolean pours flag and at most one center")
    items = _items(board, layer)
    if focus is not None:
        pads = [
            p
            for p in board.pads
            if focus in (p.identity, pad_id(p)) and layer in p.layers
        ]
        if len(pads) != 1:
            raise ValueError(f"Missing or ambiguous pad on layer {layer}: {focus}")
        xy = pads[0].center
        if net is None:
            net = pads[0].net or None
    if net is not None:
        shapes = [f.geometry for f in items if f.net == net and f.kind != "hole"]
        if not isinstance(net, str) or not net or not shapes:
            raise ValueError(f"Missing net on layer {layer}: {net}")
    if xy is None:
        a, b, c, d = board.edge.bounds if net is None else total_bounds(shapes).tolist()
        xy = ((a + c) / 2, (b + d) / 2)
        if span_mm is None:
            span_mm = 1.06 * max(c - a, d - b)
    if (
        not isinstance(xy, (tuple, list))
        or len(xy) != 2
        or not all(type(v) in (int, float) and isfinite(v) for v in xy)
    ):
        raise ValueError("Expected finite board coordinates in mm")
    label = " · ".join(s for s in (focus, net) if s) or "All nets"
    frame = _Frame.make(board, layer, xy, 4 if span_mm is None else span_mm)
    return frame.native(items, label, evidence, net, pours)


class _Frame(NamedTuple):
    layer: int
    xy: tuple
    span: float
    crop: object

    @classmethod
    def make(cls, board, layer, xy, span_mm):
        x, y = xy
        span = dimension(span_mm, positive=True)
        left, top = x - span / 2, y - span / 2
        crop = box(left, top, left + span, top + span).intersection(board.edge)
        if crop.area <= 0:
            raise ValueError("View outside the board")

        return cls(layer, tuple(xy), span, crop)

    def native(self, items, label, evidence, net, pours):
        mode = (
            "Unfilled plan"
            if evidence == "plan"
            else ("Zones shown" if pours else "Zones hidden")
        )
        crop = self.crop
        paths = []
        for kind, colors in _INK.items():
            if kind == "pour" and not pours:
                continue
            for f in items:
                if f.kind != kind or not f.geometry.intersects(crop):
                    continue
                d = _path(f.geometry.intersection(crop))
                if not d:
                    continue
                color = colors[net is not None and net != f.net]
                source, name = escape(f.name), escape(f.net or "")
                paths.append(
                    f'<path data-kind="{kind}" data-source="{source}" data-net="{name}" '
                    f'fill="{color}" d="{d}"><title>{kind} {source} {name}</title></path>'
                )
        return self.svg(label, evidence, mode, paths)

    def film(self, items, member, image):
        tolerance = 0.003
        ink = image.intersection(self.crop)
        expected = union_all(
            [
                item.geometry.intersection(self.crop)
                for item in items
                if item.kind != "hole" and item.geometry.intersects(self.crop)
            ]
        )
        interior = self.crop.buffer(-tolerance)
        if (
            not interior.area
            or not ink.area
            or expected.difference(ink.buffer(tolerance)).intersection(interior).area
            or ink.difference(expected.buffer(tolerance)).intersection(interior).area
        ):
            raise ValueError("Copper film does not match this location")
        path = f'<path data-kind="film" data-source="{escape(member)}" fill="#ffa85b" d="{_path(ink)}"/>'
        return self.svg(member, "film", "Pre-drill · All nets", [path])

    def svg(self, label, evidence, mode, paths):
        layer, (x, y), span, crop = self
        left, top = x - span / 2, y - span / 2
        caption = f"Layer {layer} · {evidence} · {mode}"
        scale = 960 / span
        out = [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="1072" '
                f'viewBox="0 0 960 1072" font-family="monospace" fill-rule="evenodd" '
                f'data-layer="{layer}" data-evidence="{evidence}" data-span-mm="{span}">'
            ),
            f"<title>{escape(label)} · {caption}</title>",
            '<rect width="960" height="1072" fill="#070e18"/>',
            f'<text x="24" y="40" font-size="24" fill="#ffda8b">{escape(label[:30])}</text>',
            f'<text x="936" y="39" text-anchor="end" font-size="18" fill="#c6d8ec">{caption}</text>',
            f'<g transform="translate(0 64) scale({scale}) translate({-left} {-top})">',
            f'<path d="{_path(crop)}" fill="#142236"/>',
        ]
        out.extend(paths)
        out.extend(
            [
                "</g>",
                '<path d="M24 1042v10m0 -5h192m0 -5v10" stroke="#c6d8ec" stroke-width="2"/>',
                f'<text x="228" y="1054" font-size="18" fill="#c6d8ec">{_num(span / 5)} mm</text>',
                (
                    '<text x="936" y="1054" text-anchor="end" font-size="18" fill="#c6d8ec">'
                    f"Top view · Center ({_num(x)}, {_num(y)}) mm</text>"
                ),
                "</svg>",
            ]
        )
        return "\n".join(out)


def _check_jog(traces, points):
    current, *turns = map(tuple, points)
    for trace in traces:
        start, end = sorted((trace.a, trace.b), key=lambda p: dist(current, p))
        if dist(start, current) > 2 * _JUNCTION_TOLERANCE or not turns:
            raise ValueError("Disconnected jog path")
        current = end
        if dist(end, turns[0]) <= 2 * _JUNCTION_TOLERANCE:
            turns.pop(0)
    if turns:
        raise ValueError("Incomplete jog path")


def _check_pad(
    board, family, row, point, objects, selected, contour=None, section=None
):
    layer = row["layer"]
    pads = [
        p
        for p in board.pads
        if layer in p.layers
        and p.net == row["net"]
        and p.local_id == row.get("local_id")
        and p.identity == row.get("pad", p.identity)
        and (p.ref, p.pin) == (row.get("ref", p.ref), row.get("pin", p.pin))
    ]
    if len(pads) != 1:
        raise ValueError("Missing or ambiguous pad")
    land = pads[0].land(layer)
    if family == "pad_entries":
        for _, trace in selected:
            crossings = _crossings(LineString([trace.a, trace.b]), land)
            if not any(p.dwithin(point, _JUNCTION_TOLERANCE) for p, _ in crossings):
                raise ValueError("Pad entry differs from the centerline crossing")
        return
    tracks = [
        ((row["net"], uid), objects[uid].geometry) for uid in row["primitive_ids"]
    ]
    if contour is not None:
        hits = _scan(
            contour,
            [(pads[0], land)],
            tracks,
            layer,
            dimension(section.get("angle_tolerance_deg")),
            dimension(section.get("match_tolerance_mm"), positive=True),
        )
        if not any(
            dist(hit["xy"], row["xy"]) <= 1e-8
            and abs(hit["angle"] - row["angle"]) <= 1e-5
            and hit["primitive_ids"] == list(row["primitive_ids"])
            for hit in hits
        ):
            raise ValueError("Pad notch differs from native copper")
    elif not land.dwithin(point, _JUNCTION_TOLERANCE) or any(
        not shape.dwithin(point, _JUNCTION_TOLERANCE) for _, shape in tracks
    ):
        raise ValueError("Pad contact differs from native copper")


def _check_site(board, site, rows, items, *, section=None):
    net, xy = site["net"], site["xy"]
    point = Point(xy)
    if not board.edge.covers(point):
        raise ValueError("Location outside the board")
    family = site["family"]
    ids = dict.fromkeys(uid for row in rows for uid in row["primitive_ids"])
    objects = {}
    for item in items:
        if item.kind == "hole" or item.name not in ids:
            continue
        if item.name in objects or item.net != net:
            raise ValueError(f"Ambiguous copper object or net: {item.name}")
        objects[item.name] = item
    if objects.keys() != ids.keys():
        raise ValueError("Missing copper object on the selected layer")
    if family != "copper_notches":
        traces = {
            t.primitive_id: (i, t)
            for i, t in enumerate(board.traces)
            if t.primitive_id in ids and t.layer == site["layer"] and t.net == net
        }
        if traces.keys() != objects.keys() or any(
            f.kind != "track" for f in objects.values()
        ):
            raise ValueError("Expected track identities")
    contour = None
    if family in ("copper_notches", "pad_notches", "pad_notches_preview"):
        from ._copper_review import _corners

        preview = site["source"] == "preview"
        holes = STRtree(
            [p.hole for p in board.pads if not p.hole.is_empty]
            if preview
            else [item.geometry for item in items if item.kind == "hole"]
        )
        probe = (
            dimension(section.get("probe_mm"), positive=True)
            if family == "copper_notches"
            else max(t.width for _, t in traces.values())
        )
        neighborhood = point.buffer(2 * probe)
        local = union_all(
            [
                part
                for item in items
                if item.kind != "hole"
                and (not preview or item.kind in ("pad", "track"))
                and item.net == net
                and item.geometry.intersects(neighborhood)
                for part in polygons(item.geometry.intersection(neighborhood))
            ]
        )
        contour = _clip(local, board.edge, holes)
        if not contour.area or not contour.boundary.dwithin(point, 1e-8):
            raise ValueError("Location is not on the exposed copper boundary")
        if family == "copper_notches":
            tolerance = dimension(section.get("angle_tolerance_deg"))
            if not any(
                dist(vertex, xy) <= 1e-8
                and all(
                    abs(angle - row["angle"]) <= 1e-5
                    and abs(far - dimension(row.get("probe_angle"))) <= 1e-5
                    for row in rows
                )
                for vertex, angle, far, _ in _corners(contour, probe, tolerance)
            ):
                raise ValueError("Notch angle differs from native copper")
            if any(
                not _clip(f.geometry, board.edge, holes).boundary.dwithin(point, 1e-8)
                for f in objects.values()
            ):
                raise ValueError("Copper object away from the selected contour")
            return list(ids)

    if family == "acute_junctions":
        scope = [t for t in board.traces if t.net == net and t.layer == site["layer"]]
        junctions = track_details(scope, shorter_than=0)["junctions"]
    for row in rows:
        selected = [traces[uid] for uid in row["primitive_ids"]]
        if family == "jogs":
            _check_jog([t for _, t in selected], row["points"])
        elif family == "track_coverage":
            trace = selected[0][1]
            if tuple(xy) != tuple((a + b) / 2 for a, b in zip(trace.a, trace.b)):
                raise ValueError("Expected a covered track midpoint")
            stroke = objects[trace.primitive_id].geometry
            zones = [
                f.geometry
                for f in items
                if f.kind == "pour" and f.net == net and f.geometry.intersects(stroke)
            ]
            if not union_all(zones).covers(stroke):
                raise ValueError("Selected native fill does not cover this track")
        elif family == "acute_junctions":
            if (
                not isinstance(row.get("tracks"), (list, tuple))
                or list(row["tracks"]) != [i for i, _ in selected]
                or len(selected) != 2
                or type(row.get("angle")) not in (int, float)
                or not any(
                    tuple(row["primitive_ids"]) == hit["primitive_ids"]
                    and dist(hit["xy"], xy) <= 2 * _JUNCTION_TOLERANCE
                    and hit["angle"] < 90 - 1e-5
                    and abs(hit["angle"] - row["angle"]) <= 1e-5
                    for hit in junctions
                )
            ):
                raise ValueError("Junction differs from native tracks")
        else:
            _check_pad(board, family, row, point, objects, selected, contour, section)
    return list(ids)


def _check_route_site(board, pcb, site, rows):
    from itertools import pairwise

    from ._route_style import sources

    xy = tuple(site["xy"])
    point = Point(xy)
    if not board.edge.covers(point):
        raise ValueError("Location outside the board")
    ids = dict.fromkeys(uid for r in rows for uid in r["primitive_ids"])
    strokes, _ = sources(
        ((a.header, a.body) for a in pcb.atoms if a.key[-1] in ids), board.layers
    )
    if strokes.keys() != ids.keys() or any(
        (s.net, s.layer) != (site["net"], site["layer"]) for s in strokes.values()
    ):
        raise ValueError("Mismatched route source")
    for row in rows:
        selected = [strokes[k] for k in row["primitive_ids"]]
        first = selected[0]
        if site["family"] == "route_steps":
            _check_jog(selected, row["points"])
            if tuple(row["points"][1]) != xy:
                raise ValueError("Mismatched route step")
        elif site["family"] == "route_exits":
            for a, b in pairwise(selected):
                if (
                    min(dist(u, v) for u in (a.a, a.b) for v in (b.a, b.b))
                    > 2 * _JUNCTION_TOLERANCE
                ):
                    raise ValueError("Disconnected exit path")
            parts = [
                t
                for t in board.traces
                if t.primitive_id == first.uid
                or (first.sweep and t.primitive_id.rpartition("/")[0] == first.uid)
            ]
            hits = [
                (0, t)
                for t in parts
                if LineString([t.a, t.b]).dwithin(point, _JUNCTION_TOLERANCE)
            ]
            if not hits:
                raise ValueError("Missing exit segment")
            candidates = [
                hit
                for hit in hits
                if hit[1].layer == site["layer"] and hit[1].net == site["net"]
            ]
            if not candidates:
                raise ValueError("Unmatched exit")
            _check_pad(board, "pad_entries", row, point, {}, candidates[:1])
        elif len(selected) == 2:
            second = selected[1]
            sides = [int(dist(s.a, xy) > dist(s.b, xy)) for s in selected]
            turn = first.turn(sides[0], second, sides[1])
            if (
                any(
                    min(dist(s.a, xy), dist(s.b, xy)) > 2 * _JUNCTION_TOLERANCE
                    for s in selected
                )
                or row.get("change_deg") != turn
                or row.get("inside_deg") != 180 - turn
                or row.get("tangent_error_deg", turn) != turn
            ):
                raise ValueError("Mismatched bend vertex")
        elif len(selected) != 1 or xy != first.midpoint():
            raise ValueError("Mismatched route geometry")
        elif row.get("kind") != "unrounded_exception" and (
            row.get("width_mm") != first.width
            or tuple(row["start"]) != first.a
            or tuple(row["end"]) != first.b
            or any(row.get(k) != v for k, v in first.measure().items())
        ):
            raise ValueError("Mismatched route measurements")
    return list(ids)
