"""Bound comparisons. Preserve unsupported coverage even on a zero delta."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from math import isclose
from pathlib import Path

from ..electrical import route_sizes, rule_unit_mm
from ..eprj3 import digest, inventory
from ..stackup import MIL, Stackup
from .apply import rule_blockers
from .board import _observed
from .capture import capture_board
from .document import load_profile
from .pcb import TARGETS, validate_target
from .physical import physical_blockers
from .references import fingerprint


def _dimensions(configuration):
    result = route_sizes(
        {
            "configuration": configuration,
            "net": [{"type": "net", "name": "default"}],
            "net_by_net": {},
            "region": [],
        },
        "default",
    )
    return {
        key.replace("_mm", "_mil"): {
            k: round(v / MIL, 9) for k, v in bounds.items() if k != "rule"
        }
        for key, bounds in result.items()
    }


def _default_rules(configuration):
    from ..layout_rules import _defaults

    return _defaults(
        {"configuration": configuration, "net": [], "net_by_net": {}, "region": []}
    )


def read_defaults(value):
    """Distinguish a legacy LayoutRules projection from a native configuration."""
    from ..layout_rules import LayoutRules

    if value.get("format") == TARGETS["rules"]:
        validate_target("rules", value)
        return asdict(LayoutRules(**value["defaults"]))
    if "configuration" in value:
        return asdict(_default_rules(value["configuration"])[0])
    if value.get("format") == "easyeda.rules.v1":
        return asdict(_default_rules(value["payload"]["configuration"])[0])
    try:
        return asdict(LayoutRules(**value))
    except TypeError as error:
        raise ValueError(
            "Expected fourteen layout defaults or a rule capture"
        ) from error


def _compare(before, after, path, changes, unit=None):
    if isinstance(before, dict) and isinstance(after, dict):
        for k in sorted(before.keys() | after.keys()):
            if k not in before or k not in after:
                changes.append(
                    {
                        "field": f"{path}.{k}",
                        "before": before.get(k),
                        "after": after.get(k),
                        "missing": "before" if k not in before else "after",
                        "unit": unit,
                    }
                )
            else:
                _compare(before[k], after[k], f"{path}.{k}", changes, unit)
    elif (
        isinstance(before, list)
        and isinstance(after, list)
        and len(before) == len(after)
    ):
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            _compare(a, b, f"{path}[{i}]", changes, unit)
    elif (
        type(before) in (float, int)
        and type(after) in (float, int)
        and isclose(before, after, rel_tol=0, abs_tol=1e-9)
    ):
        return
    elif type(before) != type(after) or before != after:
        if path.startswith("stackup.") and not path.endswith(".thickness"):
            unit = None
        if path.startswith("defaults.") and type(after) not in (int, float):
            unit = None
        changes.append({"field": path, "before": before, "after": after, "unit": unit})


def _split_defaults(configuration):
    """Separate the fourteen projected values from the remaining native fields."""
    from ..layout_rules import _PEERS, _ZONE

    profile, context = _default_rules(configuration)
    remaining = deepcopy(configuration["config"])
    names = context["rules"]
    maxima = context["limits_mil"]

    def selected(group, kind, slot):
        definition = remaining[group][kind][names[slot]]
        definition.pop("unit")
        return definition

    track = selected("Physics", "Track", "TRACK")["form"]["data"]["1"]
    del track["minValue"], track["defaultValue"]
    track["maxValue"] = maxima["track"]
    via = selected("Physics", "Via Size", "RADIUS")["form"]
    for prefix, limit in (("viaOuterdiameter", "outer"), ("viaInnerdiameter", "drill")):
        del via[prefix + "Min"], via[prefix + "Default"]
        via[prefix + "Max"] = maxima[limit]
    zone = selected("Plane", "Copper Zone", "COPPER")["form"]
    for kind in ("singleLayerPadModel", "multiLayerPadModel"):
        pad = zone[kind]["data"]["1"]
        del pad["connectMode"], pad["lineClearance"], pad["lineWidth"]

    safe = remaining["Spacing"]["Safe Spacing"][names["SAFE"]]
    scale = rule_unit_mm(safe) / MIL
    del safe["unit"]
    matrix = safe["tables"]["1"]["content"]
    for row in matrix:
        for i, value in enumerate(row):
            row[i] = round(value * scale, 9)
    for label, peers in (("Track", _PEERS), (_ZONE, (*_PEERS, _ZONE))):
        for peer in peers:
            col, row = sorted((safe["row"].index(label), safe["row"].index(peer)))
            matrix[row][col] = None
    return asdict(profile), remaining


def _protect_scopes(source, target, unknown, protected):
    if target.unmatched_nets:
        protected["saved_only"] = list(target.unmatched_nets)
    for key in ("net", "net_by_net", "region"):
        selected = source.get(key)
        if any(selected.values()) if isinstance(selected, dict) else bool(selected):
            unknown.append(f"{key}: explicit mapping required")
        rows = target.value(key)
        if rows is None:
            unknown.append(f"{key}: missing target readback")
        else:
            if key == "net":
                names = [(r.get("type"), r.get("name")) for r in rows]
                if len(set(names)) != len(names):
                    unknown.append("net: duplicate target identity")
            protected[key] = rows


def _compare_rules(source, target, changes, unknown, protected):
    _protect_scopes(source, target, unknown, protected)
    current = target.value("configuration")
    proposal = source.get("configuration")
    if (
        not current
        or not proposal
        or any(v.startswith("configuration:") for v in target.issues)
    ):
        unknown.append("Missing comparable configuration")
        return
    try:
        (a, left), (b, right) = map(_split_defaults, (current, proposal))
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        unknown.append(f"Default table: {exc}")
        try:
            a, b = map(_dimensions, (current, proposal))
        except (KeyError, ValueError, TypeError, AttributeError) as error:
            unknown.append(f"Routing defaults: {error}")
            return
    else:
        if left != right:
            unknown.append(
                "Unselected definitions, maxima and layer overrides need separate review"
            )
    _compare(a, b, "defaults", changes, "mil")


def _checked_configuration(target):
    if any(x.startswith("configuration:") for x in target.issues):
        raise ValueError("inconsistent native configuration")
    return target.value("configuration")


def observed_sizes(current, *, fallback=None):
    """Read all-layer sizes even when other native defaults have no single value."""
    defaults = current.get("defaults")
    if defaults is None:
        if fallback is None:
            return
        try:
            sizes = _dimensions(_checked_configuration(fallback))
        except (KeyError, ValueError, TypeError, AttributeError):
            return
    for field, minimum, maximum, dimension in (
        ("track_mil", "track_min_mil", "track", "width_mil"),
        ("via_outer_mil", "via_min_outer_mil", "outer", "diameter_mil"),
        ("via_drill_mil", "via_min_drill_mil", "drill", "drill_mil"),
    ):
        if defaults is None:
            size = sizes[dimension]
            yield field, minimum, size["default"], size["min"], size["max"]
        else:
            yield (
                field,
                minimum,
                defaults[field],
                defaults[minimum],
                current["limits_mil"][maximum],
            )


def observe_targets(target, unknown, protected, roles):
    """Read comparable fields without treating default slots as effective net rules."""
    current = {}
    if "rules" in roles:
        _protect_scopes({}, target, unknown, protected)
        try:
            rules, context = _default_rules(_checked_configuration(target))
            current["defaults"] = asdict(rules)
            current["limits_mil"] = context["limits_mil"]
            current["retained_clearances_mil"] = context["retained_clearances_mil"]
        except (KeyError, ValueError, TypeError, AttributeError) as error:
            unknown.append(f"Default table: {error}")
    if "stackup" in roles:
        try:
            if any(x.startswith("stackup:") for x in target.issues):
                raise ValueError("inconsistent native layers")
            current.update(
                stack_measurements(Stackup.read(None, target.value("stackup")))
            )
        except (KeyError, ValueError, TypeError, AttributeError) as error:
            unknown.append(f"Observed stack: {error}")
    return current


def stack_measurements(stack):
    return {
        "layers": len(stack.layers),
        "copperMm": list(stack.copper_mm),
        "dielectricMm": list(stack.dielectric_mm),
        "stackThicknessMm": round(sum(stack.copper_mm) + sum(stack.dielectric_mm), 6),
    }


def _targets(docs, current):
    if "rules" in docs:
        observed = current.get("defaults", {})
        for key, value in sorted(docs["rules"]["defaults"].items()):
            unit = "mil" if key.endswith("_mil") else None
            yield "board_defaults", key, observed.get(key), value, unit
    if "stackup" in docs:
        s = docs["stackup"]
        yield "stackup", "layers", current.get("layers"), len(s["copperOz"]), None
        yield (
            "stackup",
            "stackThicknessMm",
            current.get("stackThicknessMm"),
            s["thicknessMm"],
            "mm",
        )
        if "dielectrics" in s:
            gaps = [v["thicknessMm"] for v in s["dielectrics"]]
            yield "stackup", "dielectricMm", current.get("dielectricMm"), gaps, "mm"


def target_changes(docs, current, *, comparison=None, partial=None):
    """Collect deltas and optionally describe every target, including unread scopes."""
    changes = []
    for scope, field, before, after, unit in _targets(docs, current):
        extra = partial and field in partial
        if extra:
            before = partial[field]
        delta = []
        if before is not None:
            path = f"defaults.{field}" if scope == "board_defaults" else field
            _compare(before, after, path, delta, unit)
            if not extra:
                changes.extend(delta)
        if comparison is None:
            continue
        row = {
            "field": field,
            "scope": scope,
            "unit": unit,
            "target": after,
            "current": before,
            "relation": "different" if delta else "equal",
        }
        if extra:
            row["partial"] = True
        if before is None:
            row.update(relation="unknown", missing=scope)
        comparison.append(row)
    return changes


def compare_profile(profile, target):
    data = profile.data
    changes, unknown, protected = [], list(target.issues), {}
    blocked = []
    for role in ("rules", "stackup"):
        doc = data["files"].get(role)
        if doc is None:
            continue
        if doc.get("format") == TARGETS[role]:
            current = observe_targets(target, unknown, protected, [role])
            changes.extend(target_changes({role: doc}, current))
            if role == "rules":
                blocked.extend(rule_blockers(target))
                unknown.append(
                    "Verify annular rings and effective net and region rules separately"
                )
            else:
                blocked.append("No qualified physical stack overwrite")
                unknown.append(
                    "Manufacturer options, copper weights and material data require separate verification"
                )
            continue
        if "format" in doc:
            unknown.extend(
                f"{key}: {value}"
                for key, value in doc["coverage"].items()
                if value != "ok"
            )
            unknown.extend(
                f"{role}: {k}"
                for k in sorted(set(doc["omitted"]))
                if k not in ("configuration.name", "layerName")
            )
            payload = doc["payload"]
        else:
            payload = doc if role == "rules" else {"stackup": doc}
        if role == "rules":
            blocked.extend(rule_blockers(target))
            _compare_rules(payload, target, changes, unknown, protected)
        else:
            blocked.extend(physical_blockers(payload, target))
            current = target.value("stackup")
            proposed = payload.get("stackup")
            if (
                not proposed
                or not current
                or any(v.startswith("stackup:") for v in target.issues)
            ):
                unknown.append("Missing reliable observed stack")
            else:
                stacks = [Stackup.read(None, v) for v in (current, proposed)]
                if (
                    stacks[0].layers != stacks[1].layers
                    or stacks[0].types != stacks[1].types
                ):
                    unknown.append("Incompatible layer order or role")

                def layers(value):
                    return [
                        {k: v for k, v in row.items() if k != "layerName"}
                        for row in value["layers"]
                        if row["kind"] in ("copper", "dielectric")
                    ]

                if "format" in doc:
                    excluded = []
                    current = _observed(current, excluded)
                    unknown.extend(
                        f"target stackup: {k}"
                        for k in sorted(set(excluded))
                        if k != "layerName"
                    )
                _compare(
                    layers(current), layers(proposed), "stackup.layers", changes, "mil"
                )
            if "physical" in payload:
                if target.value("physical") is None:
                    unknown.append("Physical configuration readback unavailable")
                else:
                    _compare(
                        target.value("physical"),
                        payload["physical"],
                        "physical",
                        changes,
                    )
    scopes = sorted(data["files"].keys() & {"rules", "stackup"})
    if not scopes:
        unknown.append("No board rules or stack declared")
    capabilities = {
        k: {field: v for field, v in row.items() if field != "value"}
        for k, row in target.scopes.items()
    }
    result = {
        "operation": "compare",
        "schema": 1,
        "scopes": scopes,
        "target": target.target,
        "profile": profile.digest,
        "capabilities": capabilities,
        "sources": data["sources"],
        "warnings": data["warnings"],
        "changes": changes,
        "protected": protected,
        "unsupported": sorted(set(unknown)),
        "eligible": False,
        "blocked": blocked,
        "status": "incomplete" if unknown else "different" if changes else "compliant",
    }
    result["review_id"] = fingerprint([result, target.scopes])
    return result


def review_profile(path, manifest, *, client=None, workspace=None):
    profile = load_profile(path)
    target = capture_board(manifest, client=client, workspace=workspace)
    report = compare_profile(profile, target)
    profile.verify()
    source = Path(manifest).resolve()
    if (
        source != Path(target.target["path"])
        or digest(inventory(source.parent)) != target.target["digest"]
    ):
        raise ValueError("Stale target")
    return report
