"""Simulate explicit functional groups on detached sheets, with complete PCB evidence."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path

from ..drawing import draw_page
from ..eprj3 import Project
from ..native import read_check, require_copper
from ..schematic import Schematic, SymbolKind
from ..schematic_graph import _number, connection_key
from .board import publish_files
from .document import load_profile
from .equivalence import PATH, POSE, _connections
from .references import fingerprint


def _simulate(schematic, groups):
    baseline = schematic.graph()
    connection_key(baseline)
    proposed = deepcopy(schematic)
    moves = []
    seen = set()
    blocks = set()
    occurrences = Counter(p.document.uuid for p in proposed.pages.values())
    wires = {
        k: {w.key[2]: w for w in page.document.of("WIRE")}
        for k, page in proposed.pages.items()
    }
    segments = {
        k: {r.key[2]: r for r in page.document.of("LINE")}
        for k, page in proposed.pages.items()
    }
    for group in groups:
        if (
            set(group) != {"name", "moves"}
            or not isinstance(group["name"], str)
            or not isinstance(group["moves"], list)
        ):
            raise ValueError("Specify only a block name and its reviewed moves")
        name = group["name"].strip()
        if not name or name in blocks or not group["moves"]:
            raise ValueError("Select distinct nonempty blocks")
        blocks.add(name)
        for move in group["moves"]:
            if (
                set(move) != {"instance", "kind", "id", "set"}
                or not isinstance(move["set"], dict)
                or not move["set"]
            ):
                raise ValueError("Unexpected move fields")
            instance = move["instance"]
            if instance not in proposed.pages:
                raise ValueError(f"Unknown sheet {instance}")
            page = proposed.pages[instance]
            if occurrences[page.document.uuid] != 1:
                raise ValueError("Cannot move a shared page occurrence")
            kind, uid = move["kind"], move["id"]
            if kind == "COMPONENT":
                if uid not in page.components:
                    raise ValueError(f"Unknown component {uid}")
                comp = page.components[uid]
                if comp.kind != SymbolKind.PART:
                    raise ValueError("Keep frames, ports and flags fixed")
                row = comp.record
                allowed = POSE
            elif kind == "LINE":
                row = segments[instance].get(uid)
                wire = wires[instance].get(row.body.get("lineGroup")) if row else None
                if not wire or wire.body.get("locked"):
                    raise ValueError("Select an unlocked wire segment")
                allowed = PATH
            else:
                raise ValueError(f"Unsupported redraw object {kind}")
            if row.key in seen or row.body.get("locked") or set(move["set"]) - allowed:
                raise ValueError(f"Duplicate, locked or unauthorized move {uid}")
            seen.add(row.key)
            changes = {
                k: v for k, v in move["set"].items() if _number(v) != row.body[k]
            }
            if "rotation" in changes and changes["rotation"] not in (0, 90, 180, 270):
                raise ValueError("Expected a quarter-turn pose")
            if not changes:
                continue
            if kind == "LINE":
                a, b = row.body, row.body | changes
                if (a["startX"] == a["endX"] and a["startY"] == a["endY"]) != (
                    b["startX"] == b["endX"] and b["startY"] == b["endY"]
                ):
                    raise ValueError("Preserve same-point connections")
            moves.append(
                {
                    "block": name,
                    "source": row.location(),
                    "instance": page.path,
                    "before": {k: row.body[k] for k in changes},
                    "after": changes,
                }
            )
            row.body.update(changes)
    after = proposed.graph()
    previous, current = _connections(baseline), _connections(after)
    if after["diagnostics"] or previous != current:
        left = {fingerprint(g): g for g in previous}
        right = {fingerprint(g): g for g in current}
        delta = {
            "before": [v for k, v in left.items() if k not in right],
            "after": [v for k, v in right.items() if k not in left],
            "diagnostics": after["diagnostics"],
        }
        raise ValueError(f"Changed connections: {delta}")
    return proposed, moves


def review_redraw(profile, manifest, *, check, groups, preview=None):
    """Review existing pages only. A complete bound native check is mandatory."""
    project = Project.read(manifest)
    receipt = read_check(Path(check), project)
    if receipt["summary"]["status"] != "passed":
        raise ValueError("Resolve outstanding PCB or sheet checks before redraw")
    require_copper(project, receipt)
    selected = load_profile(profile)
    if "schematic" not in selected.data["files"]:
        raise ValueError("Missing schematic conventions")
    groups = list(groups)
    original = Schematic(project)
    proposed, moves = _simulate(original, groups)
    files = {}
    for index, instance in enumerate(dict.fromkeys(m["instance"] for m in moves), 1):
        for tag, source in (("before", original), ("after", proposed)):
            files[f"page-{index:03}-{tag}.svg"] = draw_page(
                source.pages[instance], project=source.project, styles={}
            ).svg
    result = {
        "operation": "redraw",
        "moves": moves,
        "eligible": False,
        "previews": list(files),
        "review_id": fingerprint(
            [
                "redraw",
                str(project.manifest),
                project.digest,
                str(selected.path),
                selected.digest,
                groups,
                moves,
                files,
            ]
        ),
        "blocked": "Native equivalence and per-page approval required",
    }
    if preview and files:
        publish_files(
            preview, files, project.manifest.parent, project.digest, profile=selected
        )
    return result
