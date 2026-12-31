"""Editable PCB design targets. Native exports retain their own read-only formats."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from ..stackup import MIL

TARGETS = {"rules": "easyeda.layout-rules.v1", "stackup": "easyeda.stackup-target.v1"}
ROLES = ("pcb", "rules", "stackup")
DEFAULT = Path(__file__).with_name("default") / "pcb"
SOURCES = {
    "process": "https://www.jlc.com/portal/vtechnology.html",
    "coupon": "https://www.jlc.com/portal/server_guide_65083.html",
}


def preset(layers=2, priority="compact"):
    if (
        type(layers) is not int
        or layers not in (2, 4)
        or priority not in ("compact", "debug")
    ):
        raise ValueError("Choose a 2- or 4-layer starter and compact or debug priority")
    docs = {role: json.loads((DEFAULT / f"{role}.json").read_bytes()) for role in ROLES}
    pcb = docs["pcb"]
    if layers == 4:
        docs["stackup"]["copperOz"] = [1, 0.5, 0.5, 1]
        pcb["layerRolesTopToBottom"] = [
            "components-and-signals",
            "ground-reference",
            "power",
            "signals-and-ground",
        ]
    pcb["layoutPreferences"]["priority"] = priority
    return docs


def links(roles):
    return (
        "\n\n## PCB design targets\n\n"
        + "".join(f"- `@easyeda/{role}.json`\n" for role in roles)
        + "\nThese are design targets. Verify the effective project rules, physical stack and order options separately.\n"
        + "\nFor new or materially changed placements, reuse any applicable acceptance or delegation. Otherwise show the unrouted placement to the user before routing. Rule confirmation alone does not decide placement.\n"
    )


def _positive(v):
    return type(v) in (int, float) and math.isfinite(v) and v > 0


def _label(v):
    return isinstance(v, str) and v.strip() and v.isprintable()


def validate_target(role, data):
    if data.get("format") != TARGETS[role]:
        raise ValueError(f"Expected {TARGETS[role]}")
    if role == "rules":
        from ..layout_rules import LayoutRules

        if set(data) != {"format", "defaults", "minimumAnnularRingMil"}:
            raise ValueError("Expected layout defaults and minimumAnnularRingMil")
        try:
            rules = LayoutRules(**data["defaults"])
        except TypeError as exc:
            raise ValueError("Expected all fourteen layout defaults") from exc
        ring = data["minimumAnnularRingMil"]
        if (
            not _positive(ring)
            or rules.via_ring_mil < ring
            or (rules.via_min_outer_mil - rules.via_min_drill_mil) / 2 < ring
        ):
            raise ValueError("Via dimensions violate minimumAnnularRingMil")
        return
    names = {"manufacturer", "service", "material", "solderMask", "finish"}
    if (
        set(data)
        - names
        - {
            "format",
            "thicknessMm",
            "copperOz",
            "controlledImpedance",
            "stackId",
            "dielectrics",
        }
        or not all(_label(data.get(k)) for k in names)
        or not _positive(data.get("thicknessMm"))
        or type(data.get("controlledImpedance")) is not bool
        or (data.get("stackId") is not None and not _label(data["stackId"]))
    ):
        raise ValueError("Invalid manufacturing or stack target")
    copper = data.get("copperOz")
    if (
        not isinstance(copper, list)
        or len(copper) < 2
        or not all(map(_positive, copper))
    ):
        raise ValueError("Expected a copper weight for each layer in copperOz")
    if "dielectrics" in data:
        gaps = data["dielectrics"]
        if (
            not isinstance(gaps, list)
            or len(gaps) != len(copper) - 1
            or any(
                not isinstance(gap, dict)
                or set(gap) != {"thicknessMm", "er"}
                or not _positive(gap["thicknessMm"])
                or not _positive(gap["er"])
                or gap["er"] < 1
                for gap in gaps
            )
        ):
            raise ValueError(
                "Expected thicknessMm and er between each pair of copper layers"
            )
        if sum(gap["thicknessMm"] for gap in gaps) >= data["thicknessMm"]:
            raise ValueError("Dielectrics leave no thickness for copper")


ORDINARY = "orthogonal-45"
ROUNDED = "rounded-45-90"
STYLE_FIELDS = {"style", "netStyles", "minimumRadiusMm"}


def validate_style(options, *, runtime=False):
    modes = (ORDINARY, ROUNDED)
    allowed = STYLE_FIELDS | ({"paths", "inputGridMm", "detours"} if runtime else set())
    if "detours" in options:
        detours = options["detours"]
        if (
            not isinstance(detours, dict)
            or detours.keys() != {"minimumMm", "parallelRangeMm"}
            or not all(map(_positive, detours.values()))
        ):
            raise ValueError(
                "Expected positive minimumMm and parallelRangeMm for detours"
            )
    overrides = options.get("netStyles", {})
    if (
        options.keys() - allowed
        or options.get("style") not in modes
        or not isinstance(overrides, dict)
        or any(not _label(n) or v not in modes for n, v in overrides.items())
        or any(
            k in options and not _positive(options[k])
            for k in ("minimumRadiusMm", "inputGridMm")
        )
        or not isinstance(options.get("paths", []), list)
    ):
        raise ValueError("Invalid routingPreferences style")


def validate_preferences(pcb):
    if "routingPreferences" in pcb:
        prefs = pcb["routingPreferences"]
        if (
            not isinstance(prefs, dict)
            or set(prefs)
            - STYLE_FIELDS
            - {
                "preferCenteredPadEntry",
                "avoidUnnecessaryBends",
                "avoidAcuteCopperCorners",
                "reviewCoveredTracks",
            }
            or any(
                type(v) is not bool for k, v in prefs.items() if k not in STYLE_FIELDS
            )
        ):
            raise ValueError("Invalid routingPreferences")
        if prefs.keys() & STYLE_FIELDS:
            validate_style({k: prefs[k] for k in prefs.keys() & STYLE_FIELDS})
    silk = pcb.get("silkscreen", {})
    if not isinstance(silk, dict) or type(silk.get("editableText", True)) is not bool:
        raise ValueError("Invalid silkscreen policy")
    if "placementReview" in pcb:
        from .placement import validate_review

        validate_review(pcb["placementReview"])
    if "decision" in pcb:
        record = pcb["decision"]
        if (
            not isinstance(record, dict)
            or set(record) != {"reviewId", "board", "pcb", "digest"}
            or not all(_label(v) for v in record.values())
            or any(
                not re.fullmatch("[0-9a-f]{64}", record[k])
                for k in ("reviewId", "digest")
            )
        ):
            raise ValueError("Invalid PCB decision identity")
    if "layoutPreferences" in pcb:
        prefs = pcb["layoutPreferences"]
        if (
            not isinstance(prefs, dict)
            or set(prefs)
            - {"priority", "powerDistribution", "assemblySides", "passivePackages"}
            or prefs.get("priority", "compact") not in ("compact", "debug")
            or prefs.get("powerDistribution", "copper") not in ("copper", "traces")
            or type(prefs.get("assemblySides", 1)) is not int
            or prefs.get("assemblySides", 1) not in (1, 2)
            or not isinstance(prefs.get("passivePackages", []), list)
            or not all(_label(v) for v in prefs.get("passivePackages", []))
        ):
            raise ValueError("Invalid layoutPreferences")
    nets = pcb.get("specialNets", {})
    if not isinstance(nets, dict):
        raise TypeError("Expected specialNets by net name")
    for net, spec in nets.items():
        if (
            not _label(net)
            or not isinstance(spec, dict)
            or set(spec) - {"kind", "impedanceOhm", "minimumWidthMil"}
            or spec.get("kind")
            not in ("power", "switch", "rf", "differential", "crystal", "signal")
            or any(not _positive(v) for k, v in spec.items() if k != "kind")
        ):
            raise ValueError(f"Invalid special net {net}")


def resolve_targets(files):
    """Derive ordinary widths once from layout defaults for linked target files."""
    pcb = files.get("pcb", {})
    priority = pcb.get("layoutPreferences", {}).get("priority")
    if priority:
        pcb.setdefault(
            "rankFeasibleLayoutsBy",
            [
                "more-accessible-test-points"
                if priority == "debug"
                else "smaller-area-if-outline-is-variable",
                "fewer-signal-layer-changes",
            ],
        )
    rules, stack = files.get("rules", {}), files.get("stackup", {})
    if rules.get("format") == TARGETS["rules"] and pcb:
        defaults = rules["defaults"]
        pcb.setdefault(
            "ordinarySignal",
            {
                "preferredWidthMil": defaults["track_mil"],
                "escapeWidthMil": defaults["track_min_mil"],
                "restorePreferredWidthAfterEscape": True,
            },
        )
        if any(
            spec.get("minimumWidthMil", defaults["track_min_mil"])
            < defaults["track_min_mil"]
            for spec in pcb.get("specialNets", {}).values()
        ):
            raise ValueError("Special net width below the project minimum")
        if pcb["ordinarySignal"]["escapeWidthMil"] < defaults["track_min_mil"]:
            raise ValueError("Signal escape width below the project minimum")
    if pcb and "ordinarySignal" not in pcb:
        # Placement and diagnostic reviews need no invented width policy.
        review_fields = {"routingPreferences", "silkscreen", "placementReview"}
        if not review_fields.intersection(pcb) or pcb.keys() - review_fields - {
            "format"
        }:
            raise ValueError("Expected ordinarySignal or linked layout rules")
    if (
        stack.get("format") == TARGETS["stackup"]
        and "layerRolesTopToBottom" in pcb
        and len(stack["copperOz"]) != len(pcb["layerRolesTopToBottom"])
    ):
        raise ValueError("Layer role count disagrees with copperOz")


def decision_targets(docs):
    """Bind design targets, independent of reminder settings and rule receipts."""
    return {
        **docs,
        "pcb": {
            k: v
            for k, v in docs["pcb"].items()
            if k not in ("routingPreferences", "decision")
        },
    }


def process_review(docs):
    """Screen a limited JLC FR-4 envelope. Never certify a coupon or a stack."""
    from ..layout_rules import LayoutRules

    s = docs["stackup"]
    r = LayoutRules(**docs["rules"]["defaults"])
    conflicts, pending = [], []
    if not s.get("stackId") or not s.get("dielectrics"):
        pending.append(
            "Verify the actual manufacturer stack, dielectrics and impedance geometry"
        )
    if (
        s["manufacturer"] != "JLC"
        or s["material"] != "FR-4"
        or s["service"] != "coupon-preferred"
        or len(s["copperOz"]) not in (2, 4)
    ):
        pending.append("Verify the selected fabrication process with the manufacturer")
        return conflicts, pending
    n = len(s["copperOz"])
    if max(s["copperOz"]) <= 1:
        limit = 0.10 if n == 2 else 0.09
        if (
            min(r.track_min_mil, r.track_clearance_mil, r.pour_clearance_mil) * MIL
            < limit
        ):
            conflicts.append("Width or clearance below the JLC 1 oz process limit")
    else:
        pending.append("Recheck trace width and spacing for heavier copper")
    if (
        r.via_min_drill_mil * MIL < 0.15
        or docs["rules"]["minimumAnnularRingMil"] * 2 * MIL < 0.1
    ):
        conflicts.append("Via drill or annular ring below the JLC process limit")
    if (
        not 0.8 <= s["thicknessMm"] <= 1.6
        or (n == 4 and (s["thicknessMm"] != 1.6 or s["solderMask"] != "green"))
        or s["controlledImpedance"]
        or s["finish"] not in ("OSP", "ENIG")
    ):
        pending.append(
            "These order options may need a paid service. Check pricing before ordering."
        )
    pending.append(
        "Check current coupon eligibility at order time, including 5 single boards, 10–100 mm per side, finish and paid options"
    )
    return conflicts, pending
