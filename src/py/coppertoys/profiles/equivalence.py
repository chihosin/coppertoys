"""Compare exact saved records, terminal graphs and independent Pro evidence."""

from __future__ import annotations

import math

from ..eprj3 import Project, _same_value, compact, decode
from ..native import compare_connections, project_digest
from ..schematic import Schematic, attributes, value
from ..schematic_graph import compare_netlist
from .references import fingerprint

STYLE = frozenset({"color", "fontSize", "fontWeight"})
POSE = frozenset({"x", "y", "rotation"})
PATH = frozenset({"startX", "startY", "endX", "endY"})


def _saved_changes(before, after, approved):
    changes = []
    moves = {}
    for name in sorted(before.files.keys() | after.files.keys()):
        if before.files.get(name) == after.files.get(name):
            continue
        if name not in before.streams or name not in after.streams:
            changes.append({"file": name})
            continue
        a, b = before.streams[name], after.streams[name]
        if len(a.lines) != len(b.lines) or [v.line for v in a.atoms] != [
            v.line for v in b.atoms
        ]:
            changes.append({"file": name, "reason": "record sequence"})
            continue
        records = {r.line: (r, s) for r, s in zip(a.atoms, b.atoms, strict=True)}
        for i, (left, right) in enumerate(zip(a.lines, b.lines, strict=True), 1):
            if left == right:
                continue
            delta = {"file": name, "line": i}
            if i in records:
                old, new = records[i]
                delta.update(old.location())
                if old.body is not None and new.body is not None:
                    keys = sorted(
                        k
                        for k in old.body.keys() | new.body.keys()
                        if k not in old.body
                        or k not in new.body
                        or compact(old.body[k]) != compact(new.body[k])
                    )
                    delta["fields"] = keys
                    allow = approved.get((name, i))
                    if (
                        allow
                        and _same_value(old.header, new.header)
                        and old.key == new.key
                        and name.endswith(".esch2")
                        and old.key[0] in before.profile["sheets"]
                        and old in a.active[old.key[0]]
                    ):
                        kind = old.key[1]
                        permitted = (
                            STYLE
                            if kind == "ATTR"
                            else STYLE | {"value"}
                            if kind == "TEXT"
                            else POSE
                            if kind == "COMPONENT"
                            else PATH
                            if kind == "LINE"
                            else set()
                        )
                        if (
                            keys
                            and set(keys) <= permitted
                            and not old.body.get("locked")
                            and compact(old.body | allow) == compact(new.body)
                        ):
                            from ..transaction import _replace_body

                            if _replace_body(left, old.body, new.body) == right:
                                if kind == "COMPONENT" and set(keys) <= {"x", "y"}:
                                    moves[old.key[0], old.key[2]] = tuple(
                                        {k: body[k] for k in ("x", "y")}
                                        for body in (old.body, new.body)
                                    )
                                continue
            changes.append(delta)
    return changes, moves


def _netlist(data, project):
    if data.get("projectId") != project or not isinstance(data.get("components"), dict):
        raise ValueError("Unbound native netlist")
    return {k: v for k, v in data.items() if k != "projectId"}


def _pcb_evidence(project, report):
    """Bind each physical pad, including multiple pads sharing one pin number."""
    board = project.board().pcb
    attrs = attributes(board)
    saved = {row.key[2]: row for row in board.of("COMPONENT")}
    nets = {}
    for row in board.of("PAD_NET"):
        kind, owner, number, local = decode(row.key[2])
        key = owner, number, local
        if kind != "PAD_NET" or key in nets:
            raise ValueError(f"Ambiguous saved pad at {row.location()}")
        nets[key] = row.body["padNet"]
    components = {}
    holes = []
    refs = set()
    identifiers = set()
    for part in report["components"]:
        uid, ref = part["PrimitiveId"], part["Designator"]
        if uid not in saved or not ref or ref in refs:
            raise ValueError(f"Ambiguous PCB component {uid}/{ref}")
        refs.add(ref)
        fields = attrs[uid]
        props = saved.pop(uid).body.get("attrs", {})
        binding = project.binding(fields, "Footprint")
        identifier = props.get("Unique ID") or value(fields, "Unique ID")
        footprint = part["Footprint"]
        if (
            not identifier
            or identifier in identifiers
            or identifier != part["UniqueId"]
            or ref != value(fields, "Designator")
            or binding != footprint["uuid"]
        ):
            raise ValueError(f"Saved PCB identity mismatch on {ref}")
        identifiers.add(identifier)
        definitions = project.documents[binding][0].of("PAD")
        expected = {}
        for pad in definitions:
            local = pad.key[2]
            number = pad.body["num"]
            expected[uid + local] = (number, nets.pop((uid, number, local)))
        pads = {pad["PrimitiveId"]: pad for pad in part["pads"]}
        if len(pads) != len(part["pads"]) or expected != {
            k: (v["PadNumber"], v["Net"]) for k, v in pads.items()
        }:
            raise ValueError(f"Physical pad mismatch on {ref}")
        if identifier not in report["pcbNetlist"]["components"]:
            # Pro omits PCB-only non-plated mounting holes from both netlists.
            # Keep them in the full comparison, including coordinates and footprint.
            if (
                props.get("Add into BOM") != "no"
                or props.get("Convert to PCB") != "no"
                or not pads
                or any(v != ("", "") for v in expected.values())
                or any(
                    p.body.get("plated") is not False
                    or not p.body.get("hole")
                    or p.body.get("netName") != ""
                    for p in definitions
                )
            ):
                raise ValueError(f"Missing electrical identity on {ref}")
            holes.append(ref)
        # Only the local library identifier follows the disposable project path.
        local = footprint.get("libraryUuid") == report["project"]
        if local:
            footprint = {k: v for k, v in footprint.items() if k != "libraryUuid"}
        components[uid] = {
            "project_local": local,
            "part": part | {"Footprint": footprint, "pads": pads},
        }
    if saved or nets:
        raise ValueError(f"Missing PCB components or pads: {list(saved)}, {list(nets)}")
    return components, sorted(holes)


def _erc(rows, page, pages, moves, side, locations):
    """Compare all terminal details independently of enumeration order."""
    if not isinstance(rows, list):
        raise TypeError(f"Missing ERC on {page}")
    findings = []
    for row in rows:
        items = row.get("primitives")
        if not row.get("rule") or not isinstance(items, list) or not items:
            raise ValueError(f"Unidentified ERC on {page}")
        primitives = []
        for item in items:
            key = item.get("sheet", page), item.get("primitiveId")
            if key[0] not in pages or not key[1]:
                raise ValueError(f"Unknown ERC target on {page}")
            moved = key in moves and all(
                item.get(k) == v for k, v in moves[key][side].items()
            )
            if moved:
                if side == 1:
                    locations.append(
                        {
                            "page": page,
                            "rule": row["rule"],
                            "sheet": key[0],
                            "id": key[1],
                            "before": moves[key][0],
                            "after": moves[key][1],
                        }
                    )
                item = {k: v for k, v in item.items() if k not in ("x", "y")}
            primitives.append((moved, item))
        findings.append(row | {"primitives": sorted(primitives, key=fingerprint)})
    return sorted(findings, key=fingerprint)


def _require_named_connections(report):
    """A matching partition can still hide a generated channel or net rename."""
    pcb = report["pcbNetlist"]["components"]
    for page, reading in report["sheets"].items():
        for uid, part in reading["netlist"]["components"].items():
            board = pcb[uid]
            if part["props"].get("Channel ID") != board["props"].get("Channel ID"):
                raise ValueError(f"Netlist channel mismatch on {page}/{uid}")
            for pin, info in part["pinInfoMap"].items():
                other = board["pinInfoMap"][pin]
                if info["net"] != other["net"]:
                    raise ValueError(
                        f"Netlist name mismatch on {page}/{uid}/{pin}: {info['net']!r} vs {other['net']!r}"
                    )
    for finding in report.get("drc", {}).get("violations", []):
        if (
            finding.get("ruleName") == "Import Changes"
            or finding.get("errorType") == "Netlist Error"
        ):
            raise ValueError(f"Netlist discrepancy in native DRC: {finding}")


def _native(project, graph, report, moves, side):
    if (
        not report
        or report.get("project_sha256") != project.digest
        or not report.get("session")
        or not report.get("version")
    ):
        raise ValueError("Missing independent native evidence or digest mismatch")
    board = project.board()
    if (
        report["board"] != board.title
        or report["pcb"] != board.pcb.uuid
        or not report.get("project")
    ):
        raise ValueError("Native target mismatch")
    pages = {s.uuid for s in board.sheets}
    if set(report["sheets"]) != pages or set(report["consistency"]) != pages:
        raise ValueError("Incomplete page coverage")
    pcb = _netlist(report["pcbNetlist"], report["project"])
    components, holes = _pcb_evidence(project, report)
    result = {
        "pcb": pcb,
        "pages": {},
        "components": components,
        "holes": holes,
        "locations": [],
    }
    for page, reading in report["sheets"].items():
        wait = report["consistency"][page]
        elapsed = wait.get("elapsedMs")
        if (
            "failedPage" in report
            or wait.get("ok") is not True
            or wait.get("timeout") is not False
            or type(wait.get("timeoutMs")) is not int
            or wait["timeoutMs"] <= 0
            or type(elapsed) not in (int, float)
            or not math.isfinite(elapsed)
            or elapsed < 0
            or ("startTime" in wait or "endTime" in wait)
            and wait["endTime"] - wait["startTime"] != elapsed
        ):
            raise ValueError(f"Page {page} consistency unresolved: {wait}")
        result["pages"][page] = {
            "netlist": _netlist(reading["netlist"], report["project"]),
            "erc": _erc(reading["erc"], page, pages, moves, side, result["locations"]),
        }
    electrical = [c for c in report["components"] if c["Designator"] not in holes]
    for check in (
        compare_netlist(graph, report),
        compare_connections(report | {"components": electrical}),
    ):
        if check["differences"]:
            raise ValueError(f"Unreconciled native terminals: {check['differences']}")
    _require_named_connections(report)
    return result


def _connections(graph):
    return sorted(
        [
            {
                "names": g["names"],
                "pins": sorted(
                    (
                        p["component"],
                        p["ref"],
                        p["pin"],
                        p["instance"],
                        p["nc"],
                        sorted((pad["pad"], pad["net"]) for pad in p["pads"]),
                    )
                    for p in g["pins"]
                ),
            }
            for g in graph["groups"]
        ],
        key=fingerprint,
    )


def compare_circuit(before, after, *, reports=(None, None), approved=None):
    """Approved keys are (relative file, line). Every replacement value must match."""
    projects = (Project.read(before), Project.read(after))
    changes, moves = _saved_changes(*projects, approved or {})
    unresolved = []
    graphs = []
    native = []
    for index, (project, report) in enumerate(zip(projects, reports, strict=True)):
        side = ("before", "after")[index]
        try:
            graph = Schematic(project).graph()
            graphs.append(graph)
            if graph["diagnostics"]:
                unresolved.append({"side": side, "graph": graph["diagnostics"]})
            native.append(_native(project, graph, report, moves, index))
        except (
            AttributeError,
            KeyError,
            TypeError,
            ValueError,
            IndexError,
            OverflowError,
        ) as error:
            unresolved.append({"side": side, "reason": str(error)})
    if len(graphs) == 2:
        left, right = graphs
        for name in ("instances", "settings", "pcb", "board", "buses"):
            if left[name] != right[name]:
                changes.append({"graph": name})
        a, b = map(_connections, graphs)
        if a != b:
            changes.append(
                {
                    "terminals_before": [g for g in a if g not in b],
                    "terminals_after": [g for g in b if g not in a],
                }
            )
    evidence = {}
    if len(native) == 2:
        if native[0]["holes"] or native[1]["holes"]:
            evidence["pcb_only_holes"] = sorted(
                set(native[0]["holes"] + native[1]["holes"])
            )
        if native[1]["locations"]:
            evidence["erc_locations"] = native[1]["locations"]
        if reports[0]["session"] == reports[1]["session"] or reports[0].get(
            "version"
        ) != reports[1].get("version"):
            unresolved.append(
                {"reason": "Require separate sessions on one client version"}
            )
        for key in ("pcb", "pages", "components"):
            a, b = (n[key] for n in native)
            for uid in sorted(a.keys() | b.keys()):
                if uid not in a or uid not in b or not _same_value(a[uid], b[uid]):
                    changes.append(
                        {
                            "native": key,
                            "id": uid,
                            "before": a.get(uid),
                            "after": b.get(uid),
                        }
                    )
    for side, project in zip(("before", "after"), projects, strict=True):
        if project_digest(project.manifest) != project.digest:
            unresolved.append(
                {"side": side, "reason": "Project changed during comparison"}
            )
    return {
        "status": "different"
        if changes
        else "incomplete"
        if unresolved
        else "equivalent",
        **evidence,
        "changes": changes,
        "unresolved": unresolved,
    }
