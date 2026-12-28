"""Positive board text measured from Pro's Text-only Gerber, never a substitute font."""

import base64
import math
from collections import defaultdict
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from shapely import box, get_parts, union_all

from ._desktop import EasyEDAError
from .native_films import _LAYER_FILMS, _gerber
from .stackup import MIL


def _window(bounds):
    x, y, u, v = (bounds[k] for k in ("minX", "minY", "maxX", "maxY"))
    if not all(
        type(n) in (int, float) and math.isfinite(n) for n in (x, y, u, v)
    ) or not (x < u and y < v):
        raise ValueError("Invalid native text bounds")
    # One Gerber coordinate step in the requested 4.5 mm format.
    return box(x * MIL, -v * MIL, u * MIL, -y * MIL).buffer(0.00001)


def text_shapes(design, evidence):
    boxes = defaultdict(set)
    seen = set()
    for h, row in design.doc:
        layer = row.get("layerId")
        if h["type"] != "STRING" or layer not in design.layers:
            continue
        uid = h.get("id")
        if (
            type(layer) is not int
            or not isinstance(uid, str)
            or not uid
            or uid in seen
            or row.get("reverse")
            or row.get("netName")
            or not isinstance(row.get("text"), str)
            or not row["text"].strip()
        ):
            raise ValueError(f"Unsupported copper text {uid}")
        boxes[layer].add(uid)
        seen.add(uid)
    if isinstance(evidence, dict) and evidence.get("error"):
        raise ValueError(f"Native copper text export failed: {evidence['error']}")
    if (
        not isinstance(evidence, dict)
        or not isinstance(evidence.get("boxes"), dict)
        or not evidence["boxes"]
    ):
        raise ValueError("Copper text requires verified glyph outlines")
    if set(evidence["boxes"]) != seen:
        raise ValueError("Native text IDs differ")
    result = {}
    try:
        from .artwork import gerber_geometry
    except ImportError as exc:
        raise ValueError("Install the films extra to verify copper text") from exc
    try:
        encoded = evidence["zip_base64"]
        if not isinstance(encoded, str) or len(encoded) > 24 * 1024**2:
            raise ValueError("Invalid text archive")
        with ZipFile(BytesIO(base64.b64decode(encoded, validate=True))) as archive:
            names = archive.namelist()
            if (
                len(set(names)) != len(names)
                or sum(f.file_size for f in archive.infolist()) > 64 * 1024**2
            ):
                raise ValueError("Ambiguous or oversized text archive")
            for layer, ids in boxes.items():
                if layer in (1, 2):
                    spec = _LAYER_FILMS["top" if layer == 1 else "bottom"]["copper"]
                else:
                    index = design.layers.index(layer)
                    spec = (f"Gerber_InnerLayer{index}.G{index}", f"InnerLayer{index}")
                header = [
                    line
                    for line in archive.read(spec[0]).splitlines()
                    if line.startswith(b"G04 Object Configs:")
                ]
                if header != [b"G04 Object Configs: Text*"]:
                    raise ValueError("Expected text-only Gerber")
                film, _ = _gerber(archive, spec, stack=design.layers)
                windows = {uid: _window(evidence["boxes"][uid]) for uid in ids}
                assigned = defaultdict(list)
                for part in get_parts(gerber_geometry(film)):
                    owners = [
                        uid
                        for uid, window in windows.items()
                        if window.intersects(part)
                    ]
                    if len(owners) != 1 or not windows[owners[0]].covers(part):
                        raise ValueError("Unassigned or ambiguous copper glyph")
                    assigned[owners[0]].append(part)
                if assigned.keys() != ids:
                    raise ValueError("Missing native glyphs")
                for uid, parts in assigned.items():
                    result[layer, uid] = union_all(parts)
    except (
        BadZipFile,
        EasyEDAError,
        KeyError,
        OSError,
        RuntimeError,
        SyntaxError,
        OverflowError,
        TypeError,
    ) as exc:
        raise ValueError("Invalid native text evidence") from exc
    return result
