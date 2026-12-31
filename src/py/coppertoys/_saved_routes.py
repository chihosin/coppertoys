import json
import math
from collections import Counter
from fractions import Fraction

from ._assessment import digest, dimension
from ._revision import _require_same_target
from .eprj3 import Project, _same_value
from .fab import LAYERS
from .native import read_check
from .route_checks import _shape
from .stackup import COPPER, _layers, copper_ids, through_span

_FAMILIES = {"LINE": "lines", "VIA": "vias"}


class _Unsupported(ValueError):
    pass


def _snapshot(project):
    disk = Project.read(project.manifest)
    board, current = project.board(), disk.board()
    if (
        disk.digest != project.digest
        or disk.files != project.files
        or not _same_value(project.manifest_data, disk.manifest_data)
        or board != current
        or any(
            not _same_value(a.body, b.body) or not _same_value(a.header, b.header)
            for a, b in zip(board.pcb.atoms, current.pcb.atoms, strict=True)
        )
        or project.streams.keys() != disk.streams.keys()
        or any(
            project.streams[name].lines != stream.lines
            for name, stream in disk.streams.items()
        )
        or disk.duplicates
    ):
        raise ValueError("Stale or ambiguous saved project")
    return disk


def _routes(pcb, layers, families):
    definitions = _layers(((a.header, a.body) for a in pcb.atoms), "LAYER")
    for layer in layers:
        if layer in definitions and definitions[layer].get("use", True) is not True:
            raise _Unsupported(f"Disabled copper layer {layer}")
    rows = {}
    for atom in pcb.atoms:
        _, kind, uid = atom.key
        if kind not in families:
            continue
        if not uid or (kind, uid) in rows:
            raise ValueError("Ambiguous route identity")
        if kind in ("LINE", "ARC"):
            layer = atom.body.get("layerId")
            if type(layer) is not int:
                raise _Unsupported(f"Unknown {kind} layer on {uid}")
            if layer not in layers:
                kind_name = (
                    definitions[layer].get("layerType")
                    if layer in definitions
                    else LAYERS.get(layer)
                )
                if (
                    not isinstance(kind_name, str)
                    or not kind_name
                    or kind_name in COPPER
                ):
                    raise _Unsupported(f"Unknown or disabled {kind} layer on {uid}")
                continue
        rows[kind, uid] = atom.body
    return rows


def _apply(pcb, rows, preview, layers, families):
    actions = preview.get("actions")
    if not isinstance(actions, list) or not all(isinstance(a, dict) for a in actions):
        raise ValueError("Expected a PCB action preview")
    other = [name for name in preview if name.endswith("_actions") and preview[name]]
    other.extend(str(a.get("type")) for a in actions if a.get("type") not in families)
    if other:
        raise _Unsupported("Unsupported actions: " + ", ".join(sorted(set(other))))
    if preview.get("status") != ("planned" if actions else "no_changes"):
        raise ValueError("Inconsistent preview status")
    index = {a.key[1:]: a for a in pcb.atoms}
    seen, additions = set(), set()
    for action in actions:
        kind, uid = action["type"], action.get("id")
        key = kind, uid
        if not isinstance(uid, str) or not uid or key in seen:
            raise ValueError("Ambiguous preview action")
        seen.add(key)
        old = index.get(key)
        location = (
            old.location()
            if old
            else {
                "path": pcb.atoms[0].path,
                "document": pcb.uuid,
                "type": kind,
                "id": uid,
            }
        )
        if (
            action.keys() != location.keys() | {"expected", "value"}
            or not all(_same_value(action[k], v) for k, v in location.items())
            or not _same_value(action["expected"], old.body if old else None)
        ):
            raise ValueError(f"Stale or mismatched action for {uid}")
        value = action["value"]
        if old and key not in rows:
            raise _Unsupported(f"Outside copper layers: {uid}")
        if value is None:
            if not old:
                raise ValueError(f"Missing route for removal: {uid}")
            del rows[key]
            continue
        if not isinstance(value, dict) or not value:
            raise ValueError(f"Invalid proposed value for {uid}")
        if kind in ("LINE", "ARC") and value.get("layerId") not in layers:
            raise _Unsupported(f"Outside copper layers: {uid}")
        rows[key] = value
        if old is None:
            additions.add(key)
    return additions


def _route_shape(kind, uid, body, layers):
    net = body.get("netName")
    if not isinstance(net, str) or not net:
        raise _Unsupported(f"Missing net on {uid}")

    def number(field):
        n = body.get(field)
        if type(n) not in (int, float) or not math.isfinite(n):
            raise _Unsupported(f"Invalid {field} on {uid}")
        return int(n) if n == int(n) else n

    if kind in ("LINE", "ARC"):
        width = number("width")
        if type(body.get("layerId")) is not int or width <= 0:
            raise _Unsupported(f"Invalid {kind} on {uid}")
        start = number("startX"), number("startY")
        end = number("endX"), number("endY")
        if start == end:
            raise _Unsupported(f"Collapsed {kind} on {uid}")
        if kind == "ARC":
            angle = number("angle")
            if body.get("arcType") != "DOT" or not 0 < abs(angle) < 360:
                raise _Unsupported(f"Unsupported ARC on {uid}")
            if start > end:
                start, end, angle = end, start, -angle
            return json.dumps(
                {
                    "Net": net,
                    "Layer": body["layerId"],
                    "LineWidth": width,
                    "ends": [start, end],
                    "Angle": angle,
                },
                sort_keys=True,
            )
        return _shape(
            {
                "Net": net,
                "Layer": body["layerId"],
                "LineWidth": width,
                "StartX": start[0],
                "StartY": start[1],
                "EndX": end[0],
                "EndY": end[1],
            }
        )
    try:
        span = through_span(body, layers, uid)
    except ValueError as exc:
        raise _Unsupported(str(exc)) from exc
    hole, diameter = number("holeDiameter"), number("viaDiameter")
    if not 0 < hole < diameter or body.get("unusedInnerLayers", []) != []:
        raise _Unsupported(f"Unsupported VIA on {uid}")
    return _shape(
        {
            "Net": net,
            "Layers": span,
            "Diameter": diameter,
            "HoleDiameter": hole,
            "X": number("centerX"),
            "Y": number("centerY"),
        }
    )


def _on_grid(raw, step):
    def nearest(value):
        scaled = Fraction(str(value)) / step
        if scaled.denominator == 2:
            raise _Unsupported("Ambiguous half-grid input")
        result = round(scaled) * step
        if result.denominator == 1:
            return int(result)
        rounded = float(result)
        if Fraction(str(rounded)) != result:
            raise _Unsupported("Input grid exceeds numeric precision")
        return rounded

    shape = json.loads(raw)
    if "ends" in shape:
        ends = [[nearest(x), nearest(y)] for x, y in shape["ends"]]
        if "Angle" in shape and ends[0] > ends[1]:
            shape["Angle"] = -shape["Angle"]
        shape["ends"] = sorted(ends)
        shape["LineWidth"] = nearest(shape["LineWidth"])
        if shape["ends"][0] == shape["ends"][1] or not shape["LineWidth"]:
            raise _Unsupported(
                "Grid collapses an ARC" if "Angle" in shape else "Grid collapses a LINE"
            )
    else:
        for name in ("X", "Y", "Diameter", "HoleDiameter"):
            shape[name] = nearest(shape[name])
        if not 0 < shape["HoleDiameter"] < shape["Diameter"]:
            raise _Unsupported("Grid collapses a VIA")
    return json.dumps(shape, sort_keys=True)


def _reopen(saved, path, saved_session, reopened_session):
    if path is None:
        if saved_session is not None or reopened_session is not None:
            raise ValueError("Missing native check for session comparison")
        return {"disconnected_nets": None, "reopen": None}
    check = read_check(path, saved)
    report, summary = check["report"], check["summary"]
    session = report.get("session")
    disconnected = summary.get("geometry", {}).get("disconnected")
    drc = summary.get("pcb_drc")
    if (
        not isinstance(session, str)
        or not session
        or not isinstance(report.get("project"), str)
        or not report["project"]
        or (
            saved_session is not None
            and (
                not isinstance(saved_session, str)
                or not saved_session
                or saved_session == session
            )
        )
        or (reopened_session is not None and reopened_session != session)
        or summary.get("status") not in ("passed", "warnings", "failed")
        or not isinstance(disconnected, dict)
        or type(drc) is not int
        or drc < 0
        or drc != report.get("drc", {}).get("totalCount")
    ):
        raise ValueError("Incomplete or mismatched native reopen evidence")
    return {
        "disconnected_nets": len(disconnected),
        "reopen": {
            "sha256": check["sha256"],
            "session": session,
            "project": report["project"],
            "status": summary["status"],
            "pcb_drc": drc,
            "disconnected": sorted(disconnected),
        },
    }


def _counts(expected, actual):
    return {
        "expected": expected.total(),
        "saved": actual.total(),
        "missing": (expected - actual).total(),
        "extra": (actual - expected).total(),
    }


def _normalized(rows, layers):
    return {key: _route_shape(*key, body, layers) for key, body in rows.items()}


def _project(raw, additions, step):
    projected, originals = {}, {}
    for key, source in raw.items():
        shape = _on_grid(source, step) if key in additions else source
        if originals.setdefault(shape, source) != source:
            raise _Unsupported("Ambiguous input grid collision")
        projected[key] = shape
    return projected, originals


def _families(rows, families):
    return {
        kind: Counter(shape for (family, _), shape in rows.items() if family == kind)
        for kind in families
    }


def compare(
    before,
    saved,
    preview,
    reopened,
    grid,
    examples,
    saved_session,
    reopened_session,
    include_arcs,
):
    if type(include_arcs) is not bool:
        raise ValueError("Expected boolean include_arcs")
    families = _FAMILIES | {"ARC": "arcs"} if include_arcs else _FAMILIES
    if type(examples) is not int or examples < 0:
        raise ValueError("Expected a non-negative example limit")
    step = Fraction(str(dimension(grid, positive=True))) if grid is not None else None
    before, saved = _snapshot(before), _snapshot(saved)
    _require_same_target(before, saved)
    if preview.get("baseline") != before.digest:
        raise ValueError("Preview baseline mismatch")
    old, new = before.board(), saved.board()
    result = {
        "check": "saved_routes",
        "comparison": "exact_geometry",
        "units": "mil",
        "preview_sha256": digest(preview),
        "baseline": before.digest,
        "saved": saved.digest,
        "board": old.uuid,
        "pcb": old.pcb.uuid,
        "input_grid_mil": grid,
        **_reopen(saved, reopened, saved_session, reopened_session),
    }
    layers, after_layers = (
        copper_ids([(a.header, a.body) for a in pcb.atoms])
        for pcb in (old.pcb, new.pcb)
    )
    if layers != after_layers:
        raise ValueError("Changed copper layer stack")
    try:
        intended, actual = (
            _routes(pcb, layers, families) for pcb in (old.pcb, new.pcb)
        )
        additions = _apply(old.pcb, intended, preview, layers, families)
        raw = _normalized(intended, layers)
        observed = _families(_normalized(actual, layers), families)
        originals = {}
        expected = _families(raw, families)
        if step:
            result["raw"] = {
                name: _counts(expected[kind], observed[kind])
                for kind, name in families.items()
            }
            projected, originals = _project(raw, additions, step)
            expected = _families(projected, families)
    except _Unsupported as exc:
        return {**result, "status": "unsupported", "reason": str(exc)}

    nets, samples = set(), []
    for kind, name in families.items():
        target, found = expected[kind], observed[kind]
        result[name] = _counts(target, found)
        for side, changes in (("missing", target - found), ("extra", found - target)):
            for shape, count in sorted(changes.items()):
                row = json.loads(shape)
                nets.add(row["Net"])
                if len(samples) >= examples:
                    continue
                sample = {"type": kind, "difference": side, "count": count, **row}
                if side == "missing" and originals.get(shape, shape) != shape:
                    sample["raw"] = json.loads(originals[shape])
                samples.append(sample)
    return {
        **result,
        "status": "failed" if nets else "passed",
        "changed_nets": len(nets),
        "nets": sorted(nets),
        "examples": samples,
    }
