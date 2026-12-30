"""Compare project-specific PCB proposals and save decisions outside a closed project."""

from __future__ import annotations

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from ..eprj3 import Project, decode, digest, inventory
from ..stackup import Stackup, copper_ids
from ..transaction import publish_directory
from .brief import with_brief
from .capture import capture_board
from .document import load_profile
from .pcb import (
    ROLES,
    SOURCES,
    TARGETS,
    decision_targets,
    links,
    preset,
    process_review,
    resolve_targets,
)
from .references import Inputs, fingerprint
from .review import observe_targets, observed_sizes, stack_measurements, target_changes


def _select(manifest, path):
    if path is None:
        parent = manifest.parent.parent
        for root in (parent / (manifest.stem + ".design"), parent):
            doc = root / "DESIGN.md"
            if root.is_symlink():
                raise ValueError("Choose a regular profile directory")
            if doc.exists() or doc.is_symlink():
                path = doc
                break
            _check_links(root, {})
    if path is None:
        return None
    selected = load_profile(path)
    if selected.path.is_dir():
        raise ValueError(
            "Select DESIGN.md for planning. Compare exported bundles with profile diff."
        )
    _check_links(selected.path.parent, selected.data["files"])
    return selected


def _check_links(root, files):
    for role in ROLES:
        path = root / "easyeda" / f"{role}.json"
        if role not in files and (path.exists() or path.is_symlink()):
            raise ValueError(f"Link {path.name} from DESIGN.md before planning")


def _hints(board):
    names = {decode(a.key[2])[1] for a in board.pcb.of("NET")}
    names.update(
        a.body.get("value")
        for sheet in board.sheets
        for a in sheet.of("ATTR")
        if a.body.get("key") == "NET"
    )
    patterns = {
        "rf": r"RF(?:_.*)?|ANT(?:_.*)?|LNA_IN",
        "usb": r"USB\d*[_-]?D?[PMN+-]|D[PM+-]",
        "crystal": r"(?:XTAL|OSC|XIN|XOUT)(?:[0-9]+|_.*)?",
        "switch": r"SW\d*|LX\d*|PHASE\d*|FB\d*",
        "power": r"VBUS|VBAT|VDD.*|VCC.*|V?\d+V\d*|VIN|VOUT",
    }
    return {
        k: matches
        for k, pattern in patterns.items()
        if (
            matches := sorted(
                n
                for n in names
                if isinstance(n, str) and re.fullmatch(pattern, n, re.IGNORECASE)
            )
        )
    }


def _proposal(selected, layers, priority, saved, populated, hints):
    local = selected.data["files"] if selected else {}
    for role, fmt in {**TARGETS, "pcb": "easyeda.pcb-intent.v1"}.items():
        if role in local and local[role].get("format") != fmt:
            raise ValueError(
                f"{role} is a capture or draft. Use profile diff for read-only review and select editable targets for planning."
            )
    pcb = local.get("pcb", {})
    roles = pcb.get("layerRolesTopToBottom")
    if "stackup" in local:
        count = len(local["stackup"]["copperOz"])
        layer_origin = ("profile", "stackup.copperOz")
    elif roles:
        count = len(roles)
        layer_origin = ("profile", "pcb.layerRolesTopToBottom")
    elif layers is not None:
        count = layers
        layer_origin = ("option", "layers")
    elif "rf" in hints and not populated and saved == 2:
        count = 4
        layer_origin = ("derived", "hints.rf")
    else:
        count = saved
        layer_origin = ("derived", "saved.layers")
    if layers is not None and layers != count:
        raise ValueError(
            "Requested layer count conflicts with the selected profile. Edit a copy first."
        )
    if priority and (
        pcb.get("layoutPreferences", {}).get("priority", priority) != priority
        or ("rankFeasibleLayoutsBy" in pcb and "layoutPreferences" not in pcb)
    ):
        raise ValueError(
            "Requested priority conflicts with the selected profile. Edit a copy first."
        )
    if count not in (2, 4) and not ("stackup" in local and roles):
        raise ValueError(
            "Supply explicit stackup and layer roles outside the 2- and 4-layer starters"
        )
    docs = preset(
        count if count in (2, 4) else 2,
        priority or pcb.get("layoutPreferences", {}).get("priority", "compact"),
    )
    for role in TARGETS:
        if role in local:
            docs[role] = local[role]
    rules_origin = "profile" if "rules" in local else "starter"
    stack_origin = "profile" if "stackup" in local else "starter"
    origins = {
        "layers": layer_origin,
        "stackThicknessMm": (stack_origin, "stackup.thicknessMm"),
        "dielectricMm": (stack_origin, "stackup.dielectrics"),
        **{
            field: (rules_origin, f"rules.defaults.{field}")
            for field in docs["rules"]["defaults"]
        },
    }
    if pcb and "routingPreferences" not in pcb:
        # Older profiles already inherit the review defaults at measurement time.
        docs["pcb"].pop("routingPreferences")
    docs["pcb"]["layoutPreferences"].update(pcb.get("layoutPreferences", {}))
    docs["pcb"].update({k: v for k, v in pcb.items() if k != "layoutPreferences"})
    if "rules" not in local and "ordinarySignal" in pcb:
        signal = pcb["ordinarySignal"]
        for field, width in (
            ("track_min_mil", "escapeWidthMil"),
            ("track_mil", "preferredWidthMil"),
        ):
            docs["rules"]["defaults"][field] = signal[width]
            origins[field] = ("derived", f"pcb.ordinarySignal.{width}")
    resolve_targets(docs)
    return docs, origins


def _publish(selected, docs, destination, verify, *, plan=None):
    out = Path(destination)
    root = out.resolve()
    if (
        out.exists()
        or out.is_symlink()
        or out.parent.is_symlink()
        or ".." in out.parts
        or any(any(p.glob("*.eprj3")) for p in root.parents)
    ):
        raise ValueError("Choose a new profile directory outside all EPRJ3 folders")
    contents, sources = {}, {}
    text = "# PCB design profile"
    if selected:
        data = selected.data
        sources = data["sources"]
        inputs = Inputs(selected.path.parent)
        for name in data["hashes"]:
            contents[name] = inputs.read(name)
        if inputs.finish() != selected.digest:
            raise ValueError("Stale profile")
        contents.pop(selected.path.name)
        text = selected.text
    if plan is not None:
        extra = [role for role in ROLES if role not in sources]
        if extra:
            text += links(extra)
        text = with_brief(text, plan)
    contents["DESIGN.md"] = text.encode()
    for role, doc in docs.items():
        name = sources[role]["file"] if role in sources else f"easyeda/{role}.json"
        if role == "pcb":
            # Preserve explicit policies, but keep inherited values linked to their source.
            declared = inputs.json(name) if role in sources else {}
            doc = {
                k: v
                for k, v in doc.items()
                if k in declared or k not in ("ordinarySignal", "rankFeasibleLayoutsBy")
            }
        contents[name] = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode()
    with TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / "profile"
        for name, body in contents.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(body)
        actual = load_profile(stage / "DESIGN.md").data["files"]
        if any(actual.get(k) != v for k, v in docs.items()):
            raise ValueError("Published proposal failed to round-trip")
        verify()
        publish_directory(stage, root)
    return str(root / "DESIGN.md")


def plan_pcb(
    manifest,
    *,
    profile=None,
    layers=None,
    priority=None,
    native=False,
    client=None,
    workspace=None,
    destination=None,
    approved=None,
    explain=False,
):
    """Preview targets and optionally record a decision in a new profile.

    Set explain=True to compare each target with board defaults or the stack.
    These observations do not resolve net, layer or region overrides.
    """
    if layers is not None and (type(layers) is not int or layers not in (2, 4)):
        raise ValueError("Choose 2 or 4 starter layers")
    if approved is not None and destination is None:
        raise ValueError("Recording approval requires a new output directory")
    project = Project.read(manifest)
    board = project.board()
    identity = {"digest": project.digest, "board": board.uuid, "pcb": board.pcb.uuid}
    selected = _select(project.manifest, profile)
    atoms = [(a.header, a.body) for a in board.pcb.atoms]
    copper = copper_ids(atoms)
    saved = len(copper)
    hints = _hints(board)
    populated = any(
        a.key[1] in ("COMPONENT", "VIA", "POUR", "POURED", "RULE_SELECTOR")
        or a.key[1] in ("LINE", "ARC", "FILL", "POLY")
        and a.body.get("layerId") in copper
        for a in board.pcb.atoms
    )
    docs, origins = _proposal(selected, layers, priority, saved, populated, hints)
    decision = docs["pcb"].pop("decision", None)
    # Placement decisions have their own scope. Preserve existing rule review IDs.
    placement = docs["pcb"].pop("placementReview")
    conflicts, pending = process_review(docs)
    outline = any(
        a.key[1] in ("LINE", "ARC", "POLY") and a.body.get("layerId") == 11
        for a in board.pcb.atoms
    )
    if not outline:
        pending.append(
            "No saved board outline. Confirm board dimensions, fixed connector locations and mechanical clearances"
        )
    current = {"layers": saved, "outlineRecords": outline}
    protected = {}
    native_conflicts = []
    if native:
        capture = capture_board(project.manifest, client=client, workspace=workspace)
        if any(capture.target[k] != v for k, v in identity.items()) or capture.target[
            "path"
        ] != str(project.manifest):
            raise ValueError("PCB review target changed")
        pending.extend(capture.issues)
        current.update(observe_targets(capture, pending, protected, TARGETS))
        current["client"] = capture.target["build"]
        if current["layers"] != saved:
            raise ValueError("Native and saved layer counts disagree")
    else:
        try:
            current.update(stack_measurements(Stackup.read(atoms)))
        except ValueError:
            pending.append("Physical stack unavailable from the saved PCB")
        pending.append(
            "Read back Pro defaults and scoped exceptions on an isolated copy"
        )
    bounds = {}
    partial = {}
    fallback = capture if native and explain else None
    for key, minimum, value, limit, upper in observed_sizes(current, fallback=fallback):
        if "defaults" not in current:
            partial[key] = value
            partial[minimum] = limit
        requested = docs["rules"]["defaults"][key]
        bounds[key] = {"minimum": limit, "maximum": upper}
        if requested > upper:
            bounds[key]["relation"] = "above_maximum"
            if "defaults" in current:
                conflicts.append(f"{key} exceeds the current native maximum")
        if requested < limit:
            bounds[key]["relation"] = "below_minimum"
            if "defaults" in current:
                native_conflicts.append(
                    f"{key} {requested} mil violates the current {minimum} of {limit} mil. Change and verify Pro rules before use"
                )
    if hints:
        pending.append(
            "Confirm hinted nets, crystal keepouts, impedance geometry, return paths and power constraints against the circuit"
        )
    if "rf" in hints and len(docs["stackup"]["copperOz"]) == 4 and not populated:
        pending.append(
            "Review four layers for RF reference continuity versus two layers for cost"
        )
    if saved != len(docs["stackup"]["copperOz"]):
        pending.append(
            "Verify the intended layer change in Pro before placing components"
        )
    if populated:
        pending.append(
            "Preserve existing geometry and review affected placements and routes"
        )
    comparison = [] if explain else None
    changes = target_changes(docs, current, comparison=comparison, partial=partial)

    def review_id(targets):
        return fingerprint(
            [
                identity,
                targets,
                current,
                protected,
                native,
                hints,
                sorted(pending),
                conflicts,
                native_conflicts,
            ]
        )

    key = review_id(decision_targets(docs))
    # Older receipts included the exact routing reminder settings.
    if decision and decision == {"reviewId": review_id(docs), **identity}:
        key = decision["reviewId"]
    docs["pcb"]["placementReview"] = placement
    if approved is not None and (approved != key or conflicts):
        raise ValueError(
            "Stale or conflicting PCB proposal. Review the current proposal first."
        )
    confirmed = (
        approved is not None
        or decision == {"reviewId": key, **identity}
        and not conflicts
    )
    if confirmed:
        docs["pcb"]["decision"] = {"reviewId": key, **identity}
    report = {
        "operation": "plan",
        "status": "conflict" if conflicts else "confirmed" if confirmed else "proposed",
        "review_id": key,
        "target": identity,
        "profile": str(selected.path) if selected else None,
        "readback": "native" if native else "saved",
        "current": current,
        "proposed": docs,
        "changes": changes,
        "protected": protected,
        "nativeEvidence": capture.evidence if native else None,
        "nativeConflicts": native_conflicts,
        "requiresNativeChanges": (
            bool(changes)
            if native and "defaults" in current and "stackThicknessMm" in current
            else None
        ),
        "hints": hints,
        "pending": pending,
        "conflicts": conflicts,
        "references": SOURCES if docs["stackup"]["manufacturer"] == "JLC" else {},
        "warnings": selected.data["warnings"] if selected else [],
    }
    if native_conflicts:
        report["warnings"].append(
            "Pro would reject proposed dimensions under the current rules. Review nativeConflicts before placement."
        )
    if decision and not confirmed:
        report["warnings"].append(
            "Previous decision does not cover the current inputs or readback"
        )

    def verify():
        if selected:
            selected.verify()
        if digest(inventory(project.manifest.parent)) != project.digest:
            raise ValueError("Stale target")

    if destination is not None:
        report["output"] = _publish(selected, docs, destination, verify, plan=report)
    else:
        verify()
    if comparison is not None:
        for row in comparison:
            field = row["field"]
            row["origin"], row["source"] = origins[field]
            row["readback"] = report["readback"]
            if field == "layers" and "stackThicknessMm" not in current:
                row["readback"] = "saved"
            row.update(bounds.get(field, {}))
        report["comparison"] = comparison
    return report
