"""Build a neutral route review from selected source lines in saved projects."""

from math import dist
from pathlib import Path

from shapely import Point

from ._review_view import _path
from ._routing_review import _indices, _runs
from .copper import CopperBoard
from .design import Design, records
from .eprj3 import Project, decode, inventory
from .geometry import _JUNCTION_TOLERANCE, _plan_with_features, features, track_details
from .independent_review import build_review_packet
from .native import read_check, verified


def _drawing(design, copper, items):
    for t in copper.traces:
        yield ["line", t.net, [t.layer], t.primitive_id, t.a, t.b, t.width]
    for v in copper.vias:
        layers = [k for k in design.layers if k not in v.unused]
        yield ["via", v.net, layers, v.primitive_id, v.at, v.diameter, v.drill]
    for f in items:
        if f.kind not in {"pad", "hole", "fill", "pour"} or f.geometry.is_empty:
            continue
        kind = "fixed" if f.kind == "fill" else f.kind
        if kind == "pour":
            kind = "zone" if (f.layers[0], f.name) in copper.dynamic_pours else "fixed"
        g = f.geometry
        yield [kind, f.net, f.layers, f.name, g.centroid.coords[0], _path(g), g.bounds]
    for name, layer, kinds, g in design.keepouts():
        layers = design.layers if layer == 12 else [layer]
        if layer == 12 or layer in design.layers:
            yield [
                "limit",
                "",
                layers,
                name or ",".join(sorted(kinds)),
                g.centroid.coords[0],
                _path(g),
                g.bounds,
            ]


def _windows(name, copper, raw_ids, selections, lands):
    by_id = {t.primitive_id: t for t in copper.traces}
    contacts, _ = _indices(copper, include_vias=True)
    topology = track_details(copper.traces, shorter_than=0)
    ambiguous = {
        uid for hit in topology.get("unresolved", ()) for uid in hit["primitive_ids"]
    }
    runs = {}
    for _, points, groups in _runs(copper, contacts, topology):
        ids = [uid for group in groups for uid in group]
        if ambiguous.intersection(ids) or not raw_ids.issuperset(ids):
            continue
        context = []
        current = points[0]
        for uid in ids:
            t = by_id[uid]
            a, b = sorted((t.a, t.b), key=lambda pt: dist(pt, current))
            if dist(a, current) > 2 * _JUNCTION_TOLERANCE:
                break
            context.append({"id": uid, "a": a, "b": b, "width": t.width})
            current = b
        else:
            for i, uid in enumerate(ids):
                runs[uid] = context, i

    for window in selections:
        if window.keys() - {"primitive_ids", "spacing", "constraints", "special"}:
            raise ValueError("Supply only neutral review window fields")
        ids = window["primitive_ids"]
        if not isinstance(ids, list) or not ids or ids[0] not in runs:
            raise ValueError("Select an unambiguous open run of saved lines")
        context, start = runs[ids[0]]
        lines = context[start : start + len(ids)]
        if [s["id"] for s in lines] != ids:
            raise ValueError("Use an ordered contiguous window of one routing run")
        t = by_id[ids[0]]
        terminals = [
            [
                {"type": f.kind, "name": f.name}
                for f in lands
                if f.net == t.net
                and t.layer in f.layers
                and f.geometry.covers(Point(pt))
            ]
            for pt in (lines[0]["a"], lines[-1]["b"])
        ]
        yield {
            "project": name,
            "net": t.net,
            "layer": t.layer,
            "lines": lines,
            "context": context,
            "spacing": window["spacing"],
            "terminals": terminals,
            "constraints": window.get("constraints", ""),
            "special": window.get("special", False),
        }


def prepare_review(sources):
    """Read project selections and bind exact windows without exporting reviewer advice.

    Each source names a manifest and windows in routing_jogs order. Supply an
    optional board UUID and native check path. Without a check, show fixed
    copper only. The exported board drawings can contain private project data.
    """
    boards = {}
    cases = []
    snapshots = []
    for name, source in sources.items():
        if source.keys() - {"manifest", "board", "check", "windows"}:
            raise ValueError("Unknown review input")
        project = Project.read(source["manifest"])
        board = project.board(source.get("board"))
        if project.duplicates:
            raise ValueError("Ambiguous project records")
        pcb = board.pcb
        design = Design._from_stream(project.streams[pcb.atoms[0].path])
        check = source.get("check")
        receipt = None
        if check is None:
            copper, drawing = _plan_with_features(design)
        else:
            receipt = read_check(Path(check), project)
            copper = CopperBoard.from_project(project, board.uuid, evidence=receipt)
            drawing = features(copper)
        layer_names = {
            v["layerId"]: v.get("layerName")
            for _, v in records(design.doc, "LAYER")
            if v.get("layerId") in design.layers
        }
        items = list(drawing)
        boards[name] = {
            "project": name,
            "revision": project.digest,
            "board": board.uuid,
            "pcb": pcb.uuid,
            "check": receipt["sha256"] if receipt else None,
            "edge": _path(copper.edge),
            "bounds": copper.edge.bounds,
            "layers": [
                {"id": k, "name": layer_names.get(k) or str(k)} for k in design.layers
            ],
            "features": list(_drawing(design, copper, items)),
        }
        raw_ids = {row.key[-1] for row in pcb.of("LINE")}
        lands = [f for f in items if f.kind in {"via", "pad"}]
        cases.extend(_windows(name, copper, raw_ids, source["windows"], lands))
        snapshots.append(
            (project.manifest.parent, project.files, check, boards[name]["check"])
        )
    packet = build_review_packet(boards, cases)
    for root, files, check, expected in snapshots:
        if inventory(root) != files:
            raise ValueError("Changed review evidence")
        if check is not None:
            current = decode(Path(check).read_bytes())
            if (
                not isinstance(current, dict)
                or verified(current, "native-check/2")["sha256"] != expected
            ):
                raise ValueError("Changed review evidence")
    return packet
