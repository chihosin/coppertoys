"""Explicit Pro PLANE regions. A PLANE layer alone never implies copper."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .eprj3 import decode


@dataclass(frozen=True)
class PlaneRegion:
    uuid: str
    layer_id: int
    net_name: str
    path: tuple[tuple, ...]


class UnsupportedPlane(ValueError):
    def __init__(self, uid, layer, reason):
        self.gaps = [
            {
                "kind": "LAYER_FILL",
                "id": uid,
                "layer": layer,
                "owner": "",
                "reason": reason,
            }
        ]
        super().__init__(f"{reason} at plane region {uid!r} on layer {layer}")


def _path(raw):
    # PLANE vertices use mil coordinates and tenths of a degree. POURED
    # contours instead use 10 mil coordinates and degrees.
    if isinstance(raw, list) and raw and raw[0] in ("CIRCLE", "R"):
        if (
            len(raw) != (4 if raw[0] == "CIRCLE" else 7)
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in raw[1:])
            or (raw[0] == "CIRCLE" and raw[3] <= 0)
            or (
                raw[0] == "R"
                and (
                    min(raw[3:5]) <= 0
                    or not 0 <= 2 * raw[6] <= min(raw[3:5])
                    or raw[5] != 0
                )
            )
        ):
            raise ValueError("Invalid plane contour")
        return tuple(raw)
    if not isinstance(raw, list) or len(raw) < 6:
        raise ValueError("Missing plane path")
    data = raw.copy()
    for i, value in enumerate(data):
        if value == "ARC":
            if (
                i + 3 >= len(data)
                or type(data[i + 1]) not in (int, float)
                or not 0 < abs(data[i + 1]) < 3600
            ):
                raise ValueError("Invalid plane arc")
            data[i + 1] /= 10
        elif value != "L" and (
            type(value) not in (int, float) or not math.isfinite(value)
        ):
            raise ValueError("Unsupported plane path")
    if data[:2] != data[-2:]:
        raise ValueError("Open plane contour")
    return tuple(data)


def planes(records):
    active = {
        decode(key)[1]
        for (kind, key), body in records.items()
        if kind == "LAYER"
        and body.get("use") is True
        and body.get("layerType") == "PLANE"
    }
    seen = set()
    for (kind, key), body in records.items():
        if kind != "LAYER_FILL":
            continue
        tag, layer = decode(key)
        if tag != kind or type(layer) is not int or layer not in active:
            raise ValueError("Missing or inactive plane layer")
        active.remove(layer)
        for item in body["fill"]:
            uid = item.get("id")
            net = item.get("netName")
            if (
                not isinstance(uid, str)
                or not uid
                or uid in seen
                or item.get("layerId") != layer
                or item.get("fillStyle", "PLANE") != "PLANE"
                or not isinstance(net, str)
                or not net
                or item.get("width") != 0
                or not item.get("path")
                or item.get("isBridgingCopper")
                or item.get("networkList")
            ):
                raise UnsupportedPlane(
                    uid, layer, "Unsupported or ambiguous plane region"
                )
            seen.add(uid)
            try:
                paths = tuple(_path(p) for p in item["path"])
            except (TypeError, ValueError) as exc:
                raise UnsupportedPlane(uid, layer, str(exc)) from exc
            yield PlaneRegion(uid, layer, net, paths)


def document_planes(doc):
    selected = {}
    for h, row in doc:
        if h["type"] in ("LAYER_FILL", "LAYER"):
            key = (h["type"], h["id"])
            if key in selected:
                raise ValueError("Duplicate plane record")
            selected[key] = row
    return {p.uuid: p for p in planes(selected)}


def plane_shape(region):
    from shapely import Polygon

    from .design import path_points
    from .fab.paths import fill_groups

    try:
        # Pro emits the first PLANE path dark and *all* others clear.
        # XOR would turn a misplaced clearance into a new copper island.
        if fill_groups(region.path) != [tuple(range(len(region.path)))]:
            raise ValueError("Expected one plane shell containing every cutout")
        shell, *holes = (path_points(list(path)) for path in region.path)
        shape = Polygon(shell, holes)
        if not shape.is_valid or not shape.area:
            raise ValueError("Invalid plane copper")
        return shape
    except (IndexError, TypeError, ValueError) as exc:
        raise UnsupportedPlane(region.uuid, region.layer_id, str(exc)) from exc
