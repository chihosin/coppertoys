"""Target discovery for physical pad attachments and native board legends."""

from __future__ import annotations

from collections import Counter, defaultdict

from ._assembly_geometry import pad_connections
from ._assessment import dimension, pad_id
from .design import MIL, records
from .electrical import thermal_defaults
from .measurements import _require_physical


def silk_inventory(design, *, expected=None):
    """Count board-level text, visible attributes and artwork on each legend.

    Match expected board STRINGs by physical layer and exact text, including
    repeated labels. A graphic is never proof of a label or of its absence.
    Footprint artwork and exported readability are outside this inventory.
    """
    strings, attributes, artwork = [], [], Counter()
    for head, row in design.doc:
        kind, layer = head["type"], row.get("layerId")
        if layer not in (3, 4):
            continue
        if kind in {"FILL", "POLY", "ARC", "LINE", "IMAGE"}:
            artwork[layer, kind] += 1
            continue
        if kind == "STRING":
            text = row["text"]
        elif kind == "ATTR" and (row.get("valueVisible") or row.get("keyVisible")):
            text = ": ".join(
                str(row[k]) for k in ("key", "value") if row.get(k + "Visible")
            )
        else:
            continue
        xy = (
            (row["x"] * MIL, -row["y"] * MIL)
            if row.get("x") is not None and row.get("y") is not None
            else None
        )
        (strings if kind == "STRING" else attributes).append(
            {
                "id": head["id"],
                "layer": layer,
                "text": text,
                "xy": xy,
                "angle": row.get("angle"),
                "font": row.get("fontFamily"),
                "bold": row.get("bold"),
                "mirror": row.get("mirror"),
                "locked": row.get("locked", False),
            }
        )
    missing = []
    if expected is not None:
        if not isinstance(expected, (list, tuple)):
            raise ValueError("Expected a list of board labels")
        actual = Counter((r["layer"], r["text"]) for r in strings)
        for item in expected:
            if (
                not isinstance(item, dict)
                or set(item) != {"layer", "text"}
                or type(item["layer"]) is not int
                or item["layer"] not in (3, 4)
                or not isinstance(item["text"], str)
                or not item["text"].strip()
            ):
                raise ValueError("Expected label with layer 3 or 4 and nonempty text")
            key = item["layer"], item["text"]
            if actual[key]:
                actual[key] -= 1
            else:
                missing.append(dict(item))
    return {
        "evidence": "records",
        "strings": strings,
        "attributes": attributes,
        "graphics": [
            {"layer": l, "kind": k, "count": n} for (l, k), n in sorted(artwork.items())
        ],
        "expected": len(expected) if expected is not None else None,
        "missing": missing,
    }


def _pad_bodies(design):
    for ref, (_, _, lib) in design.parts.items():
        for h, r in records(lib, "PAD"):
            yield (ref, h["id"]), r
    for h, r in records(design.doc, "PAD"):
        yield ("", h["id"]), r


def pour_connections(
    board, rule_set, *, pad_bodies=None, window_mm=2.0, tolerance_mm=0.002
):
    """Screen plated through lands within one thermal gap of same-net fills.

    Supply native ruleSet and optional PAD bodies keyed by (ref, local_id).
    Missing or region-dependent settings remain unresolved. The measurement
    is of the fill itself. Separate tracks and fixed copper can still conduct.
    On supplied boards without dynamic_pours, all zones are treated as pours.
    """
    _require_physical(board)
    dimension(window_mm, positive=True)
    dimension(tolerance_mm)
    zones = defaultdict(list)
    for i, (net, layer, area) in enumerate(board.zones):
        if board.dynamic_pours is not None:
            name = board.pour_ids[i] if board.pour_ids else f"pour:{i}"
            if (layer, name) not in board.dynamic_pours:
                continue
        if net and not area.is_empty:
            zones[net, layer].append(area)
    requests, unknown, sites = [], [], {}
    for pad in board.pads:
        if not pad.net or not pad.plated or len(pad.layers) < 2:
            continue
        layers = [l for l in pad.layers if (pad.net, l) in zones]
        if not layers:
            continue
        key = pad_id(pad)
        base = {"net": pad.net, "xy": pad.center, "pad": pad.identity}
        try:
            if not rule_set:
                raise ValueError("Supply native ruleSet to measure thermal connections")
            if any(
                r.get("Copper Zone") not in (None, "default")
                for r in rule_set["region"]
            ):
                raise ValueError(
                    "Region-specific copper settings need explicit selection"
                )
            defaults = thermal_defaults(
                rule_set,
                pad.net,
                multi=True,
                pad=(pad_bodies or {}).get((pad.ref, pad.local_id)),
            )
            gap = next(row["gap"] for row in reversed(defaults) if "gap" in row)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            unknown.append(dict(base, reason=str(exc)))
            continue
        for layer in layers:
            distance = min(
                zone.distance(pad.land(layer)) for zone in zones[pad.net, layer]
            )
            if distance > gap + tolerance_mm:
                continue
            sites[key, layer] = dict(base, zone_distance_mm=distance)
            requests.append({"pad": key, "layer": layer, "defaults": defaults})
    rows = []
    if requests:
        result = pad_connections(
            board, requests, window=window_mm, pour_keys=board.dynamic_pours
        )
        for row in result["evaluated"]:
            row = row | sites[row["objects"][0], row["layer"]]
            if (
                row["attachment"] == "relieved"
                and row["spokes"] == 1
                and (
                    row["settings"].get("attachment") == "solid"
                    or row["width_mm"]
                    > row["settings"].get("width", float("inf")) + tolerance_mm
                )
            ):
                # A single wide crossing at the edge of a zone need not be a spoke.
                row.update(
                    status="unresolved",
                    attachment="ambiguous",
                    reason="Partial direct feed or a single thermal spoke",
                )
                unknown.append(row)
            rows.append(row)
        unknown.extend(result["unresolved"])
    return {
        "evidence": board.evidence,
        "findings": [r for r in rows if r["status"] == "failed"],
        "coverage": {
            "requested": len(requests),
            "evaluated": len(rows),
            "tolerance_mm": tolerance_mm,
        },
        "unresolved": unknown,
    }
