"""Rank measured layouts only after checking project constraints."""

from __future__ import annotations

import math
from pathlib import Path

from ..eprj3 import Project, digest, inventory
from ..pcb_rules import _region_ids, _region_index, inspect_rules
from ..stackup import MIL, copper_ids
from .document import load_profile
from .pcb import TARGETS, process_review
from .references import Inputs, fingerprint

_METRICS = {
    "shorter-unreferenced-length-on-noncritical-signals": ("unreferencedMm", 1),
    "shorter-length-below-preferred-width": ("narrowMm", 1),
    "fewer-signal-layer-changes": ("layerChanges", 1),
    "smaller-area-if-outline-is-variable": ("areaMm2", 1),
    "more-accessible-test-points": ("accessibleTestPoints", -1),
    "larger-electrical-margin": ("electricalMargin", -1),
}
_PROOFS = (
    "fixedConnectors",
    "mountingHoles",
    "keepouts",
    "fabrication",
    "powerIntegrity",
    "returnPath",
    "componentHoles",
)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _check_width(rule, layer, width, name, failures, missing):
    limits = rule.get("limits_mm", {}).get("width", [])
    candidates = [v for v in limits if v["layer"] == layer]
    if not candidates and len(limits) == 1 and limits[0]["layer"] == 1:
        candidates = limits
    if len(candidates) != 1 or not _number(width):
        missing.append(name)
        return
    bounds = candidates[0]
    if not bounds["min"] - 1e-10 <= width * MIL <= bounds["max"] + 1e-10:
        failures.append(name)


def _route(route, report, layers, signal, failures, missing, preferences):
    effective = report["effective"]
    layer = route.get("layer")
    if type(layer) is not int or layer not in layers:
        failures.append("disabled layer")
    if report["unresolved"]:
        missing.append("unresolved rule selectors")
    track = effective.get("TRACK", {})
    width = route.get("widthMil")
    _check_width(track, layer, width, "effective trace width", failures, missing)
    for pair in report["pairs"].values():
        _check_width(
            pair["rule"], layer, width, "differential pair width", failures, missing
        )
    if signal and _number(width):
        if route.get("escape") is True:
            if width < signal["escapeWidthMil"]:
                failures.append("escape width")
            if (
                signal.get("restorePreferredWidthAfterEscape", True)
                and route.get("restored") is not True
            ):
                failures.append("restore preferred width after escape")
        elif width < signal["preferredWidthMil"]:
            preferences.append("below preferred width")
    via = route.get("via")
    if via is not None:
        if via.get("span") != [layers[0], layers[-1]] or via.get("type") != "through":
            failures.append("unsupported via span")
        limits = effective.get("RADIUS", {}).get("limits_mm", {})
        for key, kind in (("outerMil", "diameter"), ("drillMil", "drill")):
            value = via.get(key)
            if not _number(value) or kind not in limits:
                missing.append("effective via " + kind)
            elif (
                not limits[kind]["min"] - 1e-10
                <= value * MIL
                <= limits[kind]["max"] + 1e-10
            ):
                failures.append("via " + kind)
        if (
            all(_number(via.get(k)) for k in ("outerMil", "drillMil"))
            and via["outerMil"] <= via["drillMil"]
        ):
            failures.append("via ring")
    for key in ("pairs", "equal_length"):
        if report[key] and route.get("verified", {}).get(key) is not True:
            missing.append(key)


def _measured_targets(item, policy, targets, layers, failures, missing, preferences):
    rules = targets.get("rules")
    stack = targets.get("stackup")
    if stack and len(layers) != len(stack["copperOz"]):
        failures.append("stack layer count")
    for role in targets:
        proof = item.get("verified", {}).get(role)
        if proof is not True:
            (failures if proof is False else missing).append(role)
    prefs = policy.get("layoutPreferences", {})
    actual = item.get("measurements", {})
    for name in ("powerDistribution", "assemblySides"):
        if name in prefs and name in actual and prefs[name] != actual[name]:
            preferences.append(name)
    if "passivePackages" in prefs and set(actual.get("passivePackages", [])) - set(
        prefs["passivePackages"]
    ):
        preferences.append("passivePackages")
    special = policy.get("specialNets", {})
    seen = set()
    for route in item.get("routes", []):
        name = route.get("net")
        if not isinstance(name, str):
            continue
        seen.add(name)
        spec = special.get(name, {})
        proof = route.get("verified", {})
        if "impedanceOhm" in spec and proof.get("impedanceOhm") != spec["impedanceOhm"]:
            (failures if "impedanceOhm" in proof else missing).append(
                f"{name} impedance target"
            )
        if (
            "minimumWidthMil" in spec
            and _number(route.get("widthMil"))
            and route["widthMil"] < spec["minimumWidthMil"]
        ):
            failures.append(f"{name} minimum width")
        if not rules:
            continue
        defaults = rules["defaults"]
        for field, key in (
            ("widthMil", "track_min_mil"),
            ("trackClearanceMil", "track_clearance_mil"),
            ("pourClearanceMil", "pour_clearance_mil"),
        ):
            if not _number(route.get(field)):
                missing.append(field)
            elif route[field] < defaults[key]:
                failures.append(f"project {field}")
        via = route.get("via")
        if via and all(_number(via.get(k)) for k in ("outerMil", "drillMil")):
            outer, drill = via["outerMil"], via["drillMil"]
            if (
                outer < defaults["via_min_outer_mil"]
                or drill < defaults["via_min_drill_mil"]
            ):
                failures.append("project via minimum")
            if (outer - drill) / 2 < rules["minimumAnnularRingMil"]:
                failures.append("project annular ring")
            if (outer, drill) != (defaults["via_outer_mil"], defaults["via_drill_mil"]):
                preferences.append("preferred via size")
    missing.extend(f"special net {name}" for name in special.keys() - seen)


def check_intent(path, manifest, facts):
    """Read project-script measurements. Never infer integrity from layer names."""
    profile = load_profile(path)
    project = Project.read(manifest)
    data = profile.data
    policy = data["files"].get("pcb")
    if not policy:
        raise ValueError("Select a profile with pcb.json")
    if "ordinarySignal" not in policy:
        raise ValueError(
            "Supply ordinarySignal or linked layout rules to compare layouts"
        )
    targets = {
        k: data["files"][k]
        for k, v in TARGETS.items()
        if data["files"].get(k, {}).get("format") == v
    }
    conflicts = process_review(targets)[0] if len(targets) == len(TARGETS) else []
    inputs = None
    if not isinstance(facts, dict):
        source = Path(facts)
        inputs = Inputs(source.parent)
        facts = inputs.json(source.name)
        inputs.finish()
    if facts.get("digest") != project.digest:
        raise ValueError("Stale candidate measurements")
    pcb = project.board().pcb
    layers = copper_ids([(a.header, a.body) for a in pcb.atoms])
    fixed = (
        policy.get("outline") != "variable"
        or facts.get("adjustableOutline") is not True
    )
    metrics = []
    for key in policy.get("rankFeasibleLayoutsBy", []):
        if key not in _METRICS:
            raise ValueError(f"Unknown ranking preference {key}")
        field, sign = _METRICS[key]
        if field != "areaMm2" or not fixed:
            metrics.append((field, sign))
    region_index = _region_index(pcb)
    cache = {}
    context_ids = {}
    results = {}
    candidates = facts.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("Expected measured candidates")
    for item in candidates:
        name = item.get("name")
        if not isinstance(name, str) or not name or name in results:
            raise ValueError("Expected unique candidate names")
        failures, missing, preferences = list(conflicts), [], []
        _measured_targets(item, policy, targets, layers, failures, missing, preferences)
        if "layerRolesTopToBottom" in policy and len(
            policy["layerRolesTopToBottom"]
        ) != len(layers):
            failures.append("incompatible layer roles")
        proofs = item.get("verified", {})
        for field in (
            *_PROOFS,
            *policy.get("requiresProjectRules", []),
            *(("outline",) if fixed else ()),
        ):
            if proofs.get(field) is False:
                failures.append(field)
            elif proofs.get(field) is not True:
                missing.append(field)
        silk = policy.get("silkscreen", {})
        if silk:
            actual = item.get("silkscreen", {})
            if silk.get("editableText") and actual.get("editableText") is not True:
                (failures if actual.get("editableText") is False else missing).append(
                    "editable board text"
                )
            for key in ("fontFamily", "fontWeight"):
                if key in silk and actual.get(key) != silk[key]:
                    (missing if key not in actual else preferences).append(
                        "silkscreen " + key
                    )
            if (
                silk.get("readingSide") == "mounted-side"
                and actual.get("bottomMirrored") is not True
            ):
                (missing if "bottomMirrored" not in actual else failures).append(
                    "bottom mirroring"
                )
        contexts = []
        if "layerRolesTopToBottom" in policy:
            if "layerRolesTopToBottom" not in item:
                missing.append("measured layer roles")
            elif item["layerRolesTopToBottom"] != policy["layerRolesTopToBottom"]:
                failures.append("layer role mismatch")
        if not item.get("routes"):
            missing.append("route measurements")
        for route in item.get("routes", []):
            net = route.get("net")
            if not isinstance(net, str) or not net or "regions" not in route:
                missing.append("net and region coverage")
                continue
            if not isinstance(route["regions"], list) or not all(
                isinstance(x, str) for x in route["regions"]
            ):
                raise ValueError("Expected explicit region identities")
            regions = _region_ids(region_index, route["regions"])
            if regions is None:
                missing.append("ambiguous region")
                continue
            key = (net, route.get("peer"), regions, route.get("layer"))
            if key not in cache:
                context_ids[key] = len(cache)
                cache[key] = inspect_rules(
                    pcb, net, key[1], regions, region_index=region_index
                )
            report = cache[key]
            contexts.append(context_ids[key])
            _route(
                route,
                report,
                layers,
                None
                if net in policy.get("specialNets", {})
                else policy["ordinarySignal"],
                failures,
                missing,
                preferences,
            )
        score = []
        for field, sign in metrics:
            v = item.get("measurements", {}).get(field)
            if not _number(v):
                missing.append(field)
            else:
                score.append(v * sign)
        results[name] = {
            "failures": sorted(set(failures)),
            "missing": sorted(set(missing)),
            "preferences": sorted(set(preferences)),
            "contexts": contexts,
            "measurements": item.get("measurements", {}),
            "score": None if failures or missing else score,
        }
    eligible = [k for k, r in results.items() if r["score"] is not None]
    if digest(inventory(project.manifest.parent)) != project.digest:
        raise ValueError("Stale target")
    profile.verify()
    if inputs:
        inputs.finish()
    return {
        "status": "incomplete"
        if any(r["missing"] for r in results.values())
        else "different"
        if any(r["failures"] or r["preferences"] for r in results.values())
        else "compliant",
        "profile": profile.digest,
        "digest": project.digest,
        "facts": fingerprint(facts),
        "outlineFixed": fixed,
        "warnings": data["warnings"],
        "brief": {
            "constraints": policy.get("requiresProjectRules", []),
            "preferences": policy["ordinarySignal"],
            "source": data["sources"]["pcb"],
            "editable": False,
        },
        "metrics": metrics,
        "candidates": results,
        "ranking": sorted(eligible, key=lambda name: results[name]["score"]),
        "rules": [
            {
                "scope": r["scope"],
                "layer": key[-1],
                "effective": r["effective"],
                "unresolved": r["unresolved"],
            }
            for key, r in cache.items()
        ],
    }
