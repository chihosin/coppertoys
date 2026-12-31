"""Rank measured layouts only after checking project constraints."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from ..eprj3 import Project, compact, digest, inventory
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


@dataclass
class _Comparison:
    candidate: str
    rows: dict | None
    route: int | None = None
    context: int | None = None
    scope: dict | None = None

    def add(
        self,
        field,
        observed,
        relation,
        *,
        kind="limit",
        rule_source="profile",
        unit="mil",
        **details,
    ):
        if self.rows is None:
            return
        row = {
            "context": self.context,
            "field": field,
            "observed": observed,
            "unit": unit,
            "source": "submitted_assertion"
            if kind == "assertion"
            else "submitted_facts",
            "rule_source": rule_source,
            "kind": kind,
            "relation": relation,
            **details,
        }
        if self.scope is not None:
            row["scope"] = self.scope
        key = compact(row)
        if key in self.rows:
            self.rows[key]["count"] += 1
        else:
            self.rows[key] = dict(
                row, candidate=self.candidate, route=self.route, count=1
            )

    def below(self, field, value, rule, minimum, *, preference=False):
        below = value < minimum
        if self.rows is None:
            return below
        self.add(
            field,
            value,
            "below_minimum" if below else "within_limits",
            rule=rule,
            minimum=minimum,
            kind="preference" if preference else "limit",
        )
        return below

    def assertion(
        self, field, observed, *, target=True, unit=None, rule_source="profile"
    ):
        if self.rows is None:
            return
        if observed is target or (target is not True and observed == target):
            relation = "equal"
        elif observed is None:
            relation = "unknown"
        else:
            relation = "different"
        self.add(
            field,
            observed,
            relation,
            kind="assertion",
            unit=unit,
            rule_source=rule_source,
            target=target,
            **({"missing": "assertion"} if relation == "unknown" else {}),
        )


def _unresolved_size(issue, kind, pair):
    if "type" in issue:
        return pair is None and issue["type"] == kind
    if "pair" in issue:
        return issue["pair"] == pair
    return issue.get("source", {}).get("type") == "RULE_SELECTOR"


def _route(route, report, layers, signal, failures, missing, preferences, comparison):
    effective = report["effective"]
    layer = route.get("layer")
    disabled = type(layer) is not int or layer not in layers
    if disabled:
        failures.append("disabled layer")
        comparison.add(
            "layer",
            layer,
            "different",
            unit=None,
            rule_source="saved",
            target=list(layers),
        )
    if report["unresolved"]:
        missing.append("unresolved rule selectors")
        comparison.add(
            "selectors",
            None,
            "unknown",
            unit=None,
            rule_source="saved",
            missing="unresolved rule selectors",
        )

    def saved_size(kind, bounds, field, value, name, pair=None):
        if not bounds or not _number(value):
            missing.append("effective " + name if kind == "RADIUS" else name)
            relation = "unknown"
        elif value * MIL < bounds["min"] - 1e-10:
            failures.append(name)
            relation = "below_minimum"
        elif value * MIL > bounds["max"] + 1e-10:
            failures.append(name)
            relation = "above_maximum"
        else:
            relation = "within_limits"
        if comparison.rows is None:
            return
        details = {"pair": pair} if pair is not None else {}
        if disabled and field == "widthMil":
            relation = "unknown"
            details["missing"] = "disabled layer"
        elif any(_unresolved_size(issue, kind, pair) for issue in report["unresolved"]):
            relation = "unknown"
            details["missing"] = "unresolved rule selectors"
        elif not bounds:
            details["missing"] = name
        else:
            details.update(
                minimum=round(bounds["min"] / MIL, 9),
                maximum=round(bounds["max"] / MIL, 9),
            )
            if relation == "unknown":
                details["missing"] = "measurement"
        comparison.add(
            field, value, relation, rule_source="saved", rule=kind, **details
        )

    width = route.get("widthMil")
    widths = [("TRACK", effective.get("TRACK", {}), "effective trace width", None)]
    widths.extend(
        ("DIFFER_ENTAIL", pair["rule"], "differential pair width", group)
        for group, pair in report["pairs"].items()
    )
    for kind, rule, name, group in widths:
        limits = rule.get("limits_mm", {}).get("width", [])
        candidates = [v for v in limits if v["layer"] == layer]
        if not candidates and len(limits) == 1 and limits[0]["layer"] == 1:
            candidates = limits
        bounds = candidates[0] if len(candidates) == 1 else None
        saved_size(kind, bounds, "widthMil", width, name, group)
    if signal and _number(width):
        escape = route.get("escape") is True
        rule = "escapeWidthMil" if escape else "preferredWidthMil"
        if comparison.below(
            "widthMil", width, rule, signal[rule], preference=not escape
        ):
            if escape:
                failures.append("escape width")
            else:
                preferences.append("below preferred width")
        if escape and signal.get("restorePreferredWidthAfterEscape", True):
            comparison.assertion("restored", route.get("restored"))
            if route.get("restored") is not True:
                failures.append("restore preferred width after escape")
    via = route.get("via")
    if via is not None:
        span = [layers[0], layers[-1]]
        for key, target in (("span", span), ("type", "through")):
            if via.get(key) != target:
                failures.append("unsupported via span")
                comparison.add(
                    "via." + key,
                    via.get(key),
                    "different",
                    unit=None,
                    rule_source="saved",
                    target=target,
                )
        limits = effective.get("RADIUS", {}).get("limits_mm", {})
        for key, kind in (("outerMil", "diameter"), ("drillMil", "drill")):
            saved_size("RADIUS", limits.get(kind), key, via.get(key), "via " + kind)
        if (
            all(_number(via.get(k)) for k in ("outerMil", "drillMil"))
            and via["outerMil"] <= via["drillMil"]
        ):
            failures.append("via ring")
    for key in ("pairs", "equal_length"):
        if report[key]:
            proof = route.get("verified", {}).get(key)
            comparison.assertion("verified." + key, proof, rule_source="saved")
            if proof is not True:
                missing.append(key)


def _route_targets(route, spec, rules, failures, missing, preferences, comparison):
    name = route["net"]
    proof = route.get("verified", {})
    if "impedanceOhm" in spec:
        comparison.assertion(
            "verified.impedanceOhm",
            proof.get("impedanceOhm"),
            unit="ohm",
            target=spec["impedanceOhm"],
        )
        if proof.get("impedanceOhm") != spec["impedanceOhm"]:
            (failures if "impedanceOhm" in proof else missing).append(
                f"{name} impedance target"
            )
    width = route.get("widthMil")
    if (
        "minimumWidthMil" in spec
        and _number(width)
        and comparison.below(
            "widthMil", width, "minimumWidthMil", spec["minimumWidthMil"]
        )
    ):
        failures.append(f"{name} minimum width")
    if not rules:
        return
    defaults = rules["defaults"]
    for field, key in (
        ("widthMil", "track_min_mil"),
        ("trackClearanceMil", "track_clearance_mil"),
        ("pourClearanceMil", "pour_clearance_mil"),
    ):
        value = route.get(field)
        if not _number(value):
            missing.append(field)
            comparison.add(
                field,
                value,
                "unknown",
                rule=key,
                minimum=defaults[key],
                missing="measurement",
            )
        elif comparison.below(field, value, key, defaults[key]):
            failures.append(f"project {field}")
    via = route.get("via")
    if via and all(_number(via.get(k)) for k in ("outerMil", "drillMil")):
        outer, drill = via["outerMil"], via["drillMil"]
        for field, key in (
            ("outerMil", "via_min_outer_mil"),
            ("drillMil", "via_min_drill_mil"),
        ):
            if comparison.below(field, via[field], key, defaults[key]):
                failures.append("project via minimum")
        ring = (outer - drill) / 2
        key = "minimumAnnularRingMil"
        if comparison.below("annularRingMil", ring, key, rules[key]):
            failures.append("project annular ring")
        target = [defaults["via_outer_mil"], defaults["via_drill_mil"]]
        if [outer, drill] != target:
            preferences.append("preferred via size")
            comparison.add(
                "via", [outer, drill], "different", kind="preference", target=target
            )


def _rule_context(report, layer, explain):
    context = {
        "scope": report["scope"],
        "layer": layer,
        "effective": report["effective"],
        "unresolved": report["unresolved"],
    }
    if explain and report["pairs"]:
        context["pairs"] = {
            name: {"nets": pair["length"]["nets"], "rule": pair["rule"]}
            for name, pair in report["pairs"].items()
        }
    return context


def check_intent(path, manifest, facts, *, explain=False):
    """Rank submitted facts. With explain=True, group comparisons by rule and context.

    Route and context indices refer to the submitted candidate and the returned rules.
    Pair widths refer to the named declared pair in that context, independent of the submitted peer.
    Verification flags and silkscreen.bottomMirrored are caller assertions.
    Use inspect_legend for physical evidence before claiming mounted-side reading.
    """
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
        groups = {} if explain else None
        comparison = _Comparison(name, groups)
        stack = targets.get("stackup")
        if stack and len(layers) != len(stack["copperOz"]):
            failures.append("stack layer count")
        prefs = policy.get("layoutPreferences", {})
        actual = item.get("measurements", {})
        for field in ("powerDistribution", "assemblySides"):
            if field in prefs and field in actual and prefs[field] != actual[field]:
                preferences.append(field)
        if "passivePackages" in prefs and set(actual.get("passivePackages", [])) - set(
            prefs["passivePackages"]
        ):
            preferences.append("passivePackages")
        if "layerRolesTopToBottom" in policy and len(
            policy["layerRolesTopToBottom"]
        ) != len(layers):
            failures.append("incompatible layer roles")
        proofs = item.get("verified", {})
        for field in (
            *targets,
            *_PROOFS,
            *policy.get("requiresProjectRules", []),
            *(("outline",) if fixed else ()),
        ):
            comparison.assertion("verified." + field, proofs.get(field))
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
            if silk.get("readingSide") == "mounted-side":
                assertion = actual.get("bottomMirrored")
                comparison.assertion("silkscreen.bottomMirrored", assertion)
                if assertion is not True:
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
        special = policy.get("specialNets", {})
        seen = set()
        for index, route in enumerate(item.get("routes", [])):
            net = route.get("net")
            comparison = _Comparison(name, groups, index)
            reason = None
            if not isinstance(net, str) or not net or "regions" not in route:
                reason = "net and region coverage"
            elif not isinstance(route["regions"], list) or not all(
                isinstance(x, str) for x in route["regions"]
            ):
                raise ValueError("Expected explicit region identities")
            elif (regions := _region_ids(region_index, route["regions"])) is None:
                reason = "ambiguous region"
            else:
                key = (net, route.get("peer"), regions, route.get("layer"))
                if key not in cache:
                    context_ids[key] = len(cache)
                    cache[key] = inspect_rules(
                        pcb, net, key[1], regions, region_index=region_index
                    )
                comparison.context = context_ids[key]
                contexts.append(comparison.context)
            if reason and explain:
                comparison.scope = {
                    key: route.get(key) for key in ("net", "peer", "regions", "layer")
                }
            if isinstance(net, str):
                seen.add(net)
                _route_targets(
                    route,
                    special.get(net, {}),
                    targets.get("rules"),
                    failures,
                    missing,
                    preferences,
                    comparison,
                )
            if reason:
                missing.append(reason)
                if explain:
                    sizes = [("TRACK", "widthMil", route.get("widthMil"))]
                    if isinstance(via := route.get("via"), dict):
                        sizes.extend(
                            ("RADIUS", field, via.get(field))
                            for field in ("outerMil", "drillMil")
                        )
                    for kind, field, value in sizes:
                        comparison.add(
                            field,
                            value,
                            "unknown",
                            rule_source="saved",
                            missing=reason,
                            rule=kind,
                        )
                continue
            _route(
                route,
                cache[key],
                layers,
                None if net in special else policy["ordinarySignal"],
                failures,
                missing,
                preferences,
                comparison,
            )
        missing.extend(f"special net {net}" for net in special.keys() - seen)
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
        if groups is not None:
            results[name]["comparison"] = list(groups.values())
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
        "rules": [_rule_context(r, key[-1], explain) for key, r in cache.items()],
    }
