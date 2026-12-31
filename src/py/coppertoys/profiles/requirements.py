"""Resolve explicit circuit requests against saved schematic and PCB identities."""

from collections import defaultdict
from copy import deepcopy
from math import isfinite

from .._assessment import digest, dimension
from ..assembly import apply_variant, read_assembly
from ..easyeda_design import EasyEDADesign
from ..eprj3 import inventory
from ..pcb_rules import _region_ids, _region_index, inspect_rules
from .document import load_profile
from .intent import _rule_context

_ROLES = {
    "path": ("start", "end"),
    "bypass": ("load", "supply", "return"),
    "differential": (
        "positive_start",
        "positive_end",
        "negative_start",
        "negative_end",
    ),
}
_COVERAGE = {"unreferenced_mm", "unreferenced_mm2"}
_METRICS = {
    "path": {"length_mm", "min_width_mm", *_COVERAGE},
    "bypass": {"supply_length_mm", "return_length_mm"},
    "differential": {"skew_mm", "parallel_fraction", *_COVERAGE},
}


def _verify_binding(bound):
    data = {k: v for k, v in bound.items() if k != "binding_sha256"}
    if digest(data) != bound.get("binding_sha256"):
        raise ValueError("Changed circuit requirement binding")


def _terminals(design, fitted):
    index = defaultdict(list)
    links = defaultdict(dict)
    for link in design.connections():
        if link.footprint is None:
            continue
        terminal = link.terminal
        ref = terminal.designator
        omitted = link.component.dnp or link.footprint.get_property_value(
            "DNP"
        ).lower() in ("true", "yes", "1")
        fit = fitted.get(ref, "dnp" if omitted else "saved")
        links[ref][terminal.component_id] = fit
        for pad in link.pads:
            endpoint = {
                "ref": ref,
                "pin": terminal.pin,
                "instance": link.occurrence.sheet_instance_path,
                "component": terminal.component_id,
                "footprint": link.footprint.uuid,
                "pad": pad.local_id,
                "net": link.pcb_net_name,
                "aliases": sorted(
                    {link.net.name, *link.net.aliases} - {link.pcb_net_name}
                ),
                "nc": terminal.nc,
                "fit": fit,
            }
            for key in ("ref", "component"):
                index[key, endpoint[key], terminal.pin].append(endpoint)
    return index, links


def _select(index, selector):
    if isinstance(selector, str):
        ref, _, pin = selector.rpartition(".")
        selector = {"ref": ref, "pin": pin}
    if (
        not isinstance(selector, dict)
        or selector.keys() - {"ref", "component", "instance", "pin", "footprint", "pad"}
        or not all(isinstance(v, str) and v for v in selector.values())
    ):
        raise ValueError("invalid endpoint selector")
    by = "component" if "component" in selector else "ref"
    candidates = index.get((by, selector.get(by), selector.get("pin")), ())
    matches = [p for p in candidates if all(p[k] == v for k, v in selector.items())]
    if len(matches) != 1:
        raise ValueError("ambiguous endpoint" if matches else "missing endpoint")
    return matches[0]


def _topology(kind, ends):
    keys = [(p["footprint"], p["pad"]) for p in ends]
    nets = [p["net"] for p in ends]
    if len(set(keys)) != len(keys) or nets[0] != nets[1]:
        return "expected distinct endpoints on one net"
    if kind == "bypass" and (
        keys[0][0] == keys[1][0] or keys[1][0] != keys[2][0] or nets[2] == nets[0]
    ):
        return "expected a separate load and two capacitor terminals on distinct nets"
    if kind == "differential" and (nets[0] == nets[2] or nets[2] != nets[3]):
        return "expected two distinct differential nets"


def _validate(request):
    if not isinstance(request, dict) or request.keys() - {
        "id",
        "kind",
        "source",
        "strength",
        "limit",
        "roles",
        "links",
        "scope",
        "settings",
        "conditions",
        "verified",
    }:
        raise ValueError("Invalid circuit requirement fields")
    for key in ("id", "source", "kind"):
        if not isinstance(request.get(key), str) or not request[key].strip():
            raise ValueError(f"Expected a circuit requirement {key}")
    if request.get("strength") not in ("required", "preferred"):
        raise ValueError("Expected required or preferred strength")
    limit = request.get("limit")
    if (
        not isinstance(limit, dict)
        or not isinstance(limit.get("metric"), str)
        or not limit.keys() & {"minimum", "maximum"}
        or limit.keys() - {"metric", "minimum", "maximum"}
    ):
        raise ValueError("Expected a metric and minimum or maximum")
    for key in ("minimum", "maximum"):
        if key in limit:
            dimension(limit[key])
    if not isinstance(request.get("roles"), dict) or not isinstance(
        request.get("settings", {}), dict
    ):
        raise TypeError("Expected endpoint roles and measurement settings")
    settings = request.get("settings", {})
    if settings.keys() - {
        "via_length_mm",
        "reference",
        "reference_layers",
        "return_layer",
        "start_layer",
        "anchor",
        "plane",
        "width_mm",
        "gap_mm",
        "band_mm",
    }:
        raise ValueError("Unknown circuit measurement setting")
    for key in ("via_length_mm", "width_mm", "gap_mm", "band_mm"):
        if key in settings:
            dimension(settings[key], positive=key != "band_mm")
    for key in ("start_layer", "return_layer"):
        if key in settings and type(settings[key]) is not int:
            raise TypeError("Expected a copper layer ID")
    for key in ("plane", "reference"):
        if key in settings and (
            not isinstance(settings[key], str) or not settings[key]
        ):
            raise ValueError("Expected a named reference or plane")
    layers = settings.get("reference_layers", {})
    if not isinstance(layers, dict) or not all(
        str(k).isdecimal() and type(v) is int for k, v in layers.items()
    ):
        raise ValueError("Expected signal to reference layer mapping")
    if "anchor" in settings:
        xy = settings["anchor"]
        if (
            not isinstance(xy, (list, tuple))
            or len(xy) != 2
            or not all(type(v) in (int, float) and isfinite(v) for v in xy)
        ):
            raise ValueError("Expected a return anchor point in mm")
    scope = request.get("scope", {})
    if (
        not isinstance(scope, dict)
        or scope.keys() - {"regions", "layer"}
        or not isinstance(scope.get("regions", []), list)
        or not all(isinstance(v, str) for v in scope.get("regions", []))
        or ("layer" in scope and type(scope["layer"]) is not int)
    ):
        raise ValueError("Expected a rule layer and region list")
    if not isinstance(request.get("conditions", {}), dict):
        raise TypeError("Expected named operating conditions")
    if not isinstance(request.get("links", []), list) or not all(
        isinstance(x, str) and x for x in request.get("links", [])
    ):
        raise ValueError("Expected fitted link references")


def resolve_requirements(manifest, requests, *, profile=None, variant=None, board=None):
    """Bind a batch of sourced path, bypass or differential limits without scoring.

    Select a unique REF.PIN or supply pin and ref/component with optional
    instance, footprint and local pad. Links require fitted references, never
    establish conduction. Rule scopes are explicit and independent of limits.
    """
    rows = deepcopy(list(requests))
    requests_sha256 = digest(rows)
    variant = deepcopy(variant)
    ids = set()
    for row in rows:
        _validate(row)
        if row["id"] in ids:
            raise ValueError("Duplicate circuit requirement id")
        ids.add(row["id"])
    design = EasyEDADesign.from_file(manifest, board=board)
    project = design.project.source
    pcb = project.board(design.board_uuid).pcb
    selected = load_profile(profile) if profile is not None else None
    targets = selected.data["files"].get("pcb", {}) if selected else {}
    fitted = {}
    if variant is not None:
        parts = apply_variant(read_assembly(project, board), variant)
        fitted = {p.ref: p.fit for p in parts}
    index, links = _terminals(design, fitted)
    contexts = []
    regions = _region_index(pcb)
    rules = {}
    declared = set()
    conflicts = defaultdict(list)
    problems = defaultdict(list)
    for row in rows:
        uid, kind, limit = row["id"], row["kind"], row["limit"]
        metric = limit["metric"]
        errors = problems[uid]
        roles = _ROLES.get(kind, ())
        row["endpoints"] = ends = {}
        for name, value in row.get("conditions", {}).items():
            if value is None or value == "":
                errors.append(f"missing operating condition {name}")
        if not roles:
            errors.append("unsupported circuit kind")
        if metric not in _METRICS.get(kind, ()):
            errors.append(f"unsupported metric {metric}")
        else:
            row["units"] = metric.rsplit("_", 1)[1]
        if set(roles) != row["roles"].keys():
            errors.append(f"expected roles {roles}")
        for role, selector in row["roles"].items():
            try:
                pad = ends[role] = _select(index, selector)
            except ValueError as exc:
                errors.append(f"{role}: {exc}")
                continue
            if pad["nc"]:
                errors.append(f"{role}: explicit NC")
            if pad["fit"] == "dnp":
                errors.append(f"{role}: DNP")
        for ref in row.get("links", ()):
            if len(links[ref]) != 1 or "dnp" in links[ref].values():
                errors.append(f"missing, ambiguous or DNP link {ref}")
        if errors:
            continue
        ordered = [ends[k] for k in roles]
        if reason := _topology(kind, ordered):
            errors.append(reason)
            continue
        net = ordered[0]["net"]
        peer = ordered[2]["net"] if kind == "differential" else None
        scope = row.get("scope", {})
        try:
            region_ids = _region_ids(regions, scope.get("regions", []))
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if region_ids is None:
            errors.append("ambiguous rule region")
            continue
        key = (net, peer, region_ids, scope.get("layer"))
        if key not in rules:
            report = inspect_rules(pcb, net, peer, region_ids, region_index=regions)
            declared.update(
                entry["name"]
                for entry in report["net_settings"]
                if entry["body"].get("differentialName")
            )
            rules[key] = len(contexts)
            contexts.append(_rule_context(report, key[3], True))
        row["context"] = rules[key]
        context = contexts[row["context"]]
        row["specialNets"] = {
            n: spec
            for n, spec in targets.get("specialNets", {}).items()
            if any(n == p["net"] or n in p["aliases"] for p in ordered)
        }
        if peer:
            if any(
                pair["nets"] == [net, peer]
                for pair in context.get("pairs", {}).values()
            ):
                row["pair_source"] = "PCB"
            elif declared.isdisjoint((net, peer)) and all(
                row["specialNets"].get(n, {}).get("kind") == "differential"
                for n in (net, peer)
            ):
                row["pair_source"] = "profile and request"
            else:
                errors.append("missing or contradictory declared differential pair")
        if row["strength"] == "required":
            conflicts[
                kind,
                metric,
                tuple((p["footprint"], p["pad"]) for p in ordered),
                digest(
                    [row.get(k) or None for k in ("settings", "conditions", "links")]
                ),
            ].append(row)
    for group in conflicts.values():
        if max(r["limit"].get("minimum", 0) for r in group) > min(
            r["limit"].get("maximum", float("inf")) for r in group
        ):
            for row in group:
                problems[row["id"]].append("conflicting required limits")
    if selected:
        selected.verify()
    if inventory(project.manifest.parent) != project.files:
        raise ValueError("Changed circuit project")
    data = {
        "evidence": {
            "project_sha256": project.digest,
            "board": design.board_uuid,
            "pcb": pcb.uuid,
            "variant_sha256": digest(variant) if variant is not None else None,
            "profile_sha256": selected.digest if selected else None,
            "requests_sha256": requests_sha256,
        },
        "profile": str(selected.path) if selected else None,
        "variant": variant,
        "rules": contexts,
        "requiresProjectRules": targets.get("requiresProjectRules", []),
        "requirements": rows,
        "unresolved": [
            {"id": uid, "reason": ", ".join(errors)}
            for uid, errors in problems.items()
            if errors
        ],
    }
    return {**data, "binding_sha256": digest(data)}
