"""Review project-script placements without generating copper or editing the board."""

from __future__ import annotations

import math
import re
from copy import deepcopy
from pathlib import Path

from ..eprj3 import Project, digest, inventory
from .pcb import ROLES, _label, _positive, decision_targets
from .planning import _publish, _select
from .references import Inputs, fingerprint


def _point(values):
    return (
        isinstance(values, list)
        and len(values) == 2
        and all(type(x) in (float, int) and math.isfinite(x) for x in values)
    )


def _candidate(facts):
    if not isinstance(facts, dict) or set(facts) - {
        "target",
        "outlineMm",
        "parts",
        "adjustableMm",
    }:
        raise ValueError("Expected placement facts")
    target = facts.get("target")
    if (
        not isinstance(target, dict)
        or set(target) != {"digest", "board", "pcb"}
        or not all(map(_label, target.values()))
        or not re.fullmatch("[a-f0-9]{64}", target["digest"])
    ):
        raise ValueError("Invalid placement target")
    outline = facts.get("outlineMm")
    if (
        not isinstance(outline, list)
        or not all(map(_point, outline))
        or len(set(map(tuple, outline))) < 3
    ):
        raise ValueError("Expected outlineMm in board coordinates")
    parts = facts.get("parts")
    if not isinstance(parts, dict) or not parts:
        raise ValueError("Expected placement parts")
    for ref, pose in parts.items():
        if (
            not _label(ref)
            or not isinstance(pose, list)
            or len(pose) != 4
            or not _point(pose[:2])
            or type(pose[2]) not in (float, int)
            or not math.isfinite(pose[2])
            or pose[3] not in ("top", "bottom")
        ):
            raise ValueError(f"Invalid placement for {ref}")
    radii = facts.get("adjustableMm", {})
    if (
        not isinstance(radii, dict)
        or radii.keys() - parts.keys()
        or not all(map(_positive, radii.values()))
    ):
        raise ValueError("Expected positive adjustableMm radii for placed references")


def validate_review(review):
    if not isinstance(review, dict) or set(review) - {"fixedRefs", "decision"}:
        raise ValueError("Invalid placementReview")
    fixed = review.get("fixedRefs", [])
    if (
        not isinstance(fixed, list)
        or not all(map(_label, fixed))
        or len(set(fixed)) != len(fixed)
    ):
        raise ValueError("Invalid placementReview.fixedRefs")
    if "decision" in review:
        d = review["decision"]
        if (
            not isinstance(d, dict)
            or set(d) != {"kind", "reviewId", "baseline"}
            or d["kind"] not in ("confirmed", "delegated")
            or not isinstance(d["reviewId"], str)
            or not re.fullmatch("[a-f0-9]{64}", d["reviewId"])
        ):
            raise ValueError("Invalid placement decision")
        _candidate(d["baseline"])


def _differences(before, after):
    if before["outlineMm"] != after["outlineMm"]:
        yield "Board outline changed"
    radii = before.get("adjustableMm", {})
    if radii != after.get("adjustableMm", {}):
        yield "Adjustment limits changed"
    old, new = before["parts"], after["parts"]
    for ref in sorted(old.keys() | new.keys()):
        if ref not in old or ref not in new:
            yield f"{ref} added or removed"
        elif old[ref][2:] != new[ref][2:]:
            yield f"{ref} orientation or side changed"
        else:
            distance = math.dist(old[ref][:2], new[ref][:2])
            limit = radii.get(ref, 0)
            if distance > limit and not math.isclose(distance, limit, rel_tol=1e-12):
                yield f"{ref} moved beyond the reviewed position"


def review_placement(
    manifest, facts, *, profile=None, approved=None, delegated=None, destination=None
):
    """Check a placement, optionally recording a scoped decision in a new profile."""
    project = Project.read(manifest)
    board = project.board()
    selected = _select(project.manifest, profile)
    files = selected.data["files"] if selected else {}
    pcb = files.get("pcb", {})
    if pcb.get("format") != "easyeda.pcb-intent.v1":
        raise ValueError("Select a DESIGN.md with editable PCB targets")
    review = pcb.setdefault("placementReview", {"fixedRefs": []})
    decision = review.pop("decision", None)
    source = None
    if not isinstance(facts, dict):
        path = Path(facts)
        source = Inputs(path.parent)
        facts = source.json(path.name)
    else:
        facts = deepcopy(facts)
    _candidate(facts)
    if facts["target"] != {
        "digest": project.digest,
        "board": board.uuid,
        "pcb": board.pcb.uuid,
    }:
        raise ValueError("Stale placement target")
    radii = facts.get("adjustableMm", {})
    fixed = set(review.get("fixedRefs", []))
    if fixed - facts["parts"].keys() or fixed.intersection(radii):
        raise ValueError("Every fixedRef must be placed and non-adjustable")

    # Bind the complete submitted candidate. Later moves are always measured
    # from the reviewed baseline, never from the previous small adjustment.
    targets = {k: files[k] for k in ROLES if k in files}
    policy = fingerprint(decision_targets(targets))
    key = fingerprint([policy, facts])
    issues = []
    status = "pending"
    if decision:
        before = decision["baseline"]
        if before["target"] != facts["target"] or decision["reviewId"] not in {
            fingerprint([policy, before]),
            # Older receipts also bound the rule decision and review reminders.
            fingerprint([fingerprint(targets), before]),
        }:
            issues.append("Board, PCB targets or recorded baseline changed")
        else:
            issues.extend(_differences(before, facts))
        if not issues:
            status = decision["kind"]

    def verify():
        selected.verify()
        if source:
            source.finish()
        if digest(inventory(project.manifest.parent)) != project.digest:
            raise ValueError("Stale placement target")

    report = {
        "operation": "placement",
        "target": facts["target"],
        "review_id": key,
        "fixedRefs": sorted(facts["parts"].keys() - radii.keys()),
        "adjustableMm": radii,
        "warnings": selected.data["warnings"],
    }
    if approved is not None or delegated is not None or destination is not None:
        if destination is None or (approved is None) == (delegated is None):
            raise ValueError(
                "Recording placement requires one decision and a new output"
            )
        if (approved if approved is not None else delegated) != key:
            raise ValueError("Stale placement review ID")
        status = "confirmed" if approved is not None else "delegated"
        decision = {"kind": status, "reviewId": key, "baseline": facts}
        review["decision"] = decision
        report["output"] = _publish(selected, {"pcb": pcb}, destination, verify)
        issues = []
    else:
        verify()
    report.update(
        status=status,
        decision_id=decision["reviewId"] if decision else None,
        requiresPlacementReview=status == "pending",
        issues=issues,
    )
    return report
