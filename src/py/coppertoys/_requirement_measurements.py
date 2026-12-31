"""Adapt explicit circuit bindings to drilled copper queries."""

from collections import defaultdict
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from shapely import LineString, union_all

from ._assessment import _describe, assessment, digest
from ._routes import Connections, bypass_paths
from .copper import CopperBoard, CopperEvidenceError, UnsupportedCopper
from .eprj3 import Project, inventory
from .geometry import reference_details
from .measurements import matched_lengths, path_details
from .native import read_check, verified
from .profiles.document import load_profile
from .profiles.requirements import _COVERAGE, _ROLES, _verify_binding


def _physical_board(project, identity, proof):
    selected = project.board(identity["board"])
    if (
        project.digest != identity["project_sha256"]
        or selected.pcb.uuid != identity["pcb"]
    ):
        raise ValueError("Stale circuit requirement project or PCB")
    if proof is not None:
        if (
            not isinstance(proof, dict)
            or not isinstance(proof.get("report"), dict)
            or not isinstance(proof.get("summary"), dict)
        ):
            raise ValueError("Expected a full native-check/2 receipt")
        verified(proof, "native-check/2")
        report = proof["report"]
        if (
            proof.get("files") != project.files
            or report.get("project_sha256") != project.digest
            or report.get("board") != selected.title
            or report.get("pcb") != selected.pcb.uuid
            or set(report.get("sheets", {})) != {s.uuid for s in selected.sheets}
        ):
            raise ValueError("Native circuit proof does not match this project")
    saved = Project.read(project.manifest)
    if saved.digest != project.digest:
        raise ValueError("Changed circuit project")
    pcb = saved.board(selected.uuid).pcb
    names = {
        a.body["parentId"]: a.body["value"]
        for a in pcb.of("ATTR")
        if a.body["key"] == "Designator"
    }
    refs = [names[c.key[2]] for c in pcb.of("COMPONENT")]
    if len(set(refs)) != len(refs):
        return None, "physical copper model cannot distinguish duplicate designators"
    return CopperBoard.from_project(saved, selected.uuid, evidence=proof), None


def _pad_key(endpoint):
    return endpoint["ref"], endpoint["pin"], endpoint["pad"]


def _routes(board, row):
    from .quality import route_profile

    kind = row["kind"]
    pads = [row["endpoints"][role] for role in _ROLES[kind]]
    full = [_pad_key(p) for p in pads]
    keys = [k[:2] for k in full]
    settings = row.get("settings", {})
    via = settings.get("via_length_mm")
    if kind == "bypass" and settings.get("return_layer") in board.layers:
        assignment = {
            "load": full[0],
            "supply": full[1],
            "ground": full[2],
            "net": pads[0]["net"],
            "reference": pads[2]["net"],
            "layer": settings["return_layer"],
            **{
                k: settings[k]
                for k in ("plane", "anchor", "start_layer")
                if k in settings
            },
        }
        result = bypass_paths(
            board, [assignment], fitted={p["ref"] for p in pads}, via_length=via
        )["evaluated"][0]
        if "supply" not in result:
            raise ValueError(result["reason"])
        return {"supply": result.pop("supply")}, result
    selected = [
        p
        for p in board.pads
        if (p.ref, p.pin) not in keys or (p.ref, p.pin, p.local_id) in full
    ]
    if len(selected) != len(board.pads):
        board = replace(board, pads=selected)
    if kind == "differential":
        paths = {"positive": keys[:2], "negative": keys[2:]}
        if row["limit"]["metric"] == "skew_mm" and "maximum" in row["limit"]:
            pair = matched_lengths(
                board, paths, tolerance=row["limit"]["maximum"], via_length=via
            )
            return pair["paths"], None
        return {
            name: path_details(board, *pair, via_length=via)
            for name, pair in paths.items()
        }, None
    name = "supply" if kind == "bypass" else "path"
    return {name: route_profile(board, *keys[:2], via_length=via)}, None


def _off_path(conn, path, endpoints):
    """Check only the drilled component containing both endpoint lands."""
    keys = [k for k in endpoints if k[:2] in path["endpoints"]]
    groups = {conn.component(k) for k in keys}
    if len(keys) != 2 or len(groups) != 1:
        raise ValueError("disconnected or ambiguous physical endpoints")
    lands = defaultdict(list)
    terminals = set()
    for key in keys:
        p = conn.pad(key)
        terminals.update(conn.fragments(p))
        for layer in p.layers:
            lands[layer].append(p.land(layer))
    path_vias = {step["primitive_id"] for step in path["via_steps"]}
    connected = set()
    group = groups.pop()
    if conn.shorted(group):
        raise ValueError("Short on connected copper")
    for i in conn.by_group[group]:
        _, _, _, uid, kind = conn.items[i]
        if kind == "track":
            connected.add(uid)
        elif (
            kind == "pour"
            or (kind == "via" and uid not in path_vias)
            or (kind == "pad" and i not in terminals)
        ):
            yield uid
    segments = defaultdict(list)
    for t in path["segments"]:
        segments[t.primitive_id].append(LineString((t.a, t.b)))
    for t in conn.board.traces:
        if t.primitive_id not in connected or t.net != path["net"]:
            continue
        rest = LineString((t.a, t.b))
        if t.primitive_id in segments:
            rest = rest.difference(union_all(segments[t.primitive_id]).buffer(1e-6))
        if (
            rest.length > 2e-6
            and rest.difference(union_all(lands[t.layer])).length > 2e-6
        ):
            yield t.primitive_id


def _actual(conn, request, result, paths, returned):
    from .quality import _segment, pair_geometry

    settings = request.get("settings", {})
    metric = result["check"]
    result["paths"] = {
        name: {**path, "segments": [_segment(t) for t in path.get("segments", ())]}
        for name, path in paths.items()
    }
    if returned:
        result["return"] = returned
    if metric == "return_length_mm":
        if not returned or not returned["first"]:
            raise ValueError(
                returned.get("reason", "missing return exit")
                if returned
                else "missing return layer"
            )
        return returned["first"][0]["length_mm"]
    traces = []
    lengths = []
    off_path = []
    for path in paths.values():
        if path["status"] != "routed":
            raise ValueError(path["status"])
        if path["uncovered"]:
            raise ValueError(", ".join(path["uncovered"]))
        endpoints = {_pad_key(p) for p in request["endpoints"].values()}
        off_path.extend(_off_path(conn, path, endpoints))
        traces.extend(path["segments"])
        lengths.append(path["planar"] + sum(v["physical"] for v in path["via_steps"]))
    if off_path:
        result["off_path"] = sorted(set(off_path))
        raise ValueError(
            "additional connected copper leaves branch or parallel path unresolved"
        )
    if metric in ("length_mm", "supply_length_mm"):
        return lengths[0]
    if metric == "skew_mm":
        return max(lengths) - min(lengths)
    if metric == "min_width_mm":
        return paths["path"]["min_width_mm"]
    if metric == "parallel_fraction":
        target = [settings.get(k) for k in ("width_mm", "gap_mm", "band_mm")]
        geometry = pair_geometry(
            {"paths": paths}, *target, request["limit"].get("minimum")
        )
        result["geometry"] = geometry
        return geometry["fraction"]
    if metric in _COVERAGE and traces:
        layers = settings.get("reference_layers")
        coverage = reference_details(
            conn.board,
            traces,
            settings.get("reference"),
            reference_layers=None
            if layers is None
            else {int(k): v for k, v in layers.items()},
        )
        result["reference"] = _describe(coverage)
        if metric == "unreferenced_mm2":
            result["largest_gap_mm2"] = max(
                (gap["area"] for layer in coverage.values() for gap in layer["gaps"]),
                default=0.0,
            )
            return sum(r["missing_area"] for r in coverage.values())
        return sum(r["missing_length"] for r in coverage.values())
    raise ValueError("no explicit traces for requested metric")


def measure_requirements(project, bound, *, evidence=None):
    """Measure a resolved batch on saved copper or a matching native-check/2.

    Length includes pad links and physical via separation. Return length ends
    at the first connected exit via, before its barrel. Missing or ambiguous
    paths remain unresolved. Assertions cannot provide a measured value.
    """
    bound = deepcopy(bound)
    _verify_binding(bound)
    identity = bound["evidence"]
    profile = load_profile(bound["profile"]) if bound["profile"] else None
    if profile and profile.digest != identity["profile_sha256"]:
        raise ValueError("Stale circuit profile")
    source = Path(evidence) if isinstance(evidence, (str, Path)) else None
    proof = read_check(source, project) if source else deepcopy(evidence)
    try:
        board, unavailable = _physical_board(project, identity, proof)
    except (CopperEvidenceError, UnsupportedCopper) as exc:
        if (
            proof is not None
            or isinstance(exc, CopperEvidenceError)
            and exc.code != "MISSING_COPPER"
        ):
            raise
        board = None
        unavailable = str(exc)
    facts = {
        **identity,
        "binding_sha256": bound["binding_sha256"],
        "copper": board.evidence if board else None,
        "check_sha256": proof["sha256"] if proof else None,
    }
    missing = {r["id"]: r["reason"] for r in bound["unresolved"]}
    conn = None
    routes = {}
    actuals = {}
    rows = []
    gaps = []
    for request in bound["requirements"]:
        uid, kind, limit = request["id"], request["kind"], request["limit"]
        result = {
            **request,
            "check": limit["metric"],
            "status": "unresolved",
            "value": None,
        }
        rows.append(result)
        if uid in missing:
            result["reason"] = missing[uid]
            continue
        if board is None:
            result["reason"] = unavailable
            continue
        if conn is None:
            conn = Connections(board)
        settings = request.get("settings", {})
        key = digest(
            [
                kind,
                request["endpoints"],
                {
                    k: settings[k]
                    for k in (
                        "via_length_mm",
                        "return_layer",
                        "start_layer",
                        "plane",
                        "anchor",
                    )
                    if k in settings
                },
            ]
        )
        if key not in routes:
            try:
                routes[key] = _routes(board, request)
            except ValueError as error:
                routes[key] = str(error)
        if isinstance(routes[key], str):
            result["reason"] = routes[key]
            continue
        paths, returned = routes[key]
        if (
            kind == "bypass"
            and result["check"] == "supply_length_mm"
            and (not returned or not returned["first"])
        ):
            gaps.append(
                {
                    "id": uid,
                    "check": "return",
                    "reason": returned.get("reason", "missing return exit")
                    if returned
                    else "missing return layer",
                }
            )
        metric = result["check"]
        identity_key = (
            key,
            metric,
            digest(settings),
            limit.get("minimum") if metric == "parallel_fraction" else None,
        )
        if identity_key not in actuals:
            observed = {"check": metric}
            try:
                observed["value"] = _actual(conn, request, observed, paths, returned)
            except ValueError as error:
                observed["reason"] = str(error)
            actuals[identity_key] = observed
        result.update(actuals[identity_key])
        value = result["value"]
        if value is None:
            result.setdefault("reason", "missing physical measurement")
            continue
        epsilon = 1e-9 if request["units"] == "mm" else 1e-12
        if (
            limit.get("minimum", 0) - epsilon
            <= value
            <= limit.get("maximum", float("inf")) + epsilon
        ):
            result["status"] = "measured"
        else:
            result["status"] = (
                "failed" if request["strength"] == "required" else "review"
            )
    if profile:
        profile.verify()
    if inventory(project.manifest.parent) != project.files or (
        source and read_check(source, project) != proof
    ):
        raise ValueError("Changed circuit evidence")
    return assessment(facts, bound["requirements"], rows, unresolved=gaps)
