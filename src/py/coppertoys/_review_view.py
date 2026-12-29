"""Single-layer inspection views in top-view board coordinates."""

from html import escape
from math import isfinite

from shapely import box, total_bounds

from ._assessment import dimension, pad_id
from .copper import CopperBoard, PlanGeometry
from .fab.illustration import Style, contour
from .fab.solid import polygons
from .fab.svg import _num
from .geometry import _primitives, features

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
    x, y = xy
    span = 4 if span_mm is None else dimension(span_mm, positive=True)
    left, top = x - span / 2, y - span / 2
    crop = box(left, top, left + span, top + span).intersection(board.edge)
    if crop.area <= 0:
        raise ValueError("View outside the board")

    label = " · ".join(s for s in (focus, net) if s) or "All nets"
    mode = (
        "Unfilled plan"
        if evidence == "plan"
        else ("Zones shown" if pours else "Zones hidden")
    )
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
            out.append(
                f'<path data-kind="{kind}" data-source="{source}" data-net="{name}" '
                f'fill="{color}" d="{d}"><title>{kind} {source} {name}</title></path>'
            )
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
