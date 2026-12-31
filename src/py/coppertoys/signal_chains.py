"""Check ordered, independently specified signal paths on saved copper."""

from collections import defaultdict
from copy import deepcopy
from itertools import pairwise
from math import dist

from . import profiles, quality
from ._assessment import assessment, digest, dimension
from .easyeda_design import EasyEDADesign
from .profiles.requirements import _ROLES, _select, _terminals

_LANES = {
    "path": {"path": ("start", "end")},
    "differential": {
        "positive": ("positive_start", "positive_end"),
        "negative": ("negative_start", "negative_end"),
    },
}
_COMMON = {"id", "source", "strength"}


def _named(value):
    return isinstance(value, str) and value.strip()


def _validate(item, fields):
    if (
        not isinstance(item, dict)
        or item.keys() - fields - _COMMON
        or not all(_named(item.get(k)) for k in ("id", "source"))
        or item.get("strength") not in ("required", "preferred")
    ):
        raise ValueError("Expected a sourced, required or preferred signal check")


def _requests(chain):
    _validate(chain, {"kind", "sections", "limits", "delay"})
    kind = chain.get("kind")
    if (
        not isinstance(kind, str)
        or kind not in _LANES
        or not isinstance(chain.get("sections"), list)
    ):
        raise ValueError("Expected ordered path or differential sections")
    lanes = _LANES[kind]
    limits = chain.get("limits", {})
    allowed = {"length_mm", "delay_ps"}
    if kind == "differential":
        allowed.update(
            {
                "section_skew_mm",
                "running_skew_mm",
                "total_skew_mm",
                "same_sequence",
                "stagger_mm",
                "skew_ps",
            }
        )
    if not isinstance(limits, dict) or limits.keys() - allowed:
        raise ValueError("Unknown signal limit")
    for key, value in limits.items():
        if key == "same_sequence":
            if value is not True:
                raise ValueError("Set same_sequence to true or omit it")
        else:
            dimension(value)
    if "delay" in chain:
        model = chain["delay"]
        if not isinstance(model, dict) or model.keys() - {
            "source",
            "layer_ps_per_mm",
            "via_ps_per_mm",
            "package_ps",
        }:
            raise ValueError("Invalid delay model")
        for key in ("layer_ps_per_mm", "package_ps"):
            rates = model.get(key, {})
            if not isinstance(rates, dict) or not all(_named(k) for k in rates):
                raise ValueError(f"Expected named {key}")
            for rate in rates.values():
                dimension(rate, positive=key != "package_ps")
        if "via_ps_per_mm" in model:
            dimension(model["via_ps_per_mm"], positive=True)
    for i, section in enumerate(chain["sections"]):
        if (
            not isinstance(section, dict)
            or section.keys() - {"roles", "nets", "through", "branches"}
            or not isinstance(section.get("roles"), dict)
        ):
            raise ValueError("Expected a section with endpoint roles")
        for field in ("nets", "through", "branches"):
            values = section.get(field, {})
            if (
                not isinstance(values, dict)
                or values.keys() - lanes.keys()
                or (field == "through" and not i and values)
                or not all(
                    isinstance(v, list) if field == "branches" else _named(v)
                    for v in values.values()
                )
            ):
                raise ValueError(f"Invalid section {field}")
        yield {
            "id": f"{chain['id']}/{i + 1}",
            "source": chain["source"],
            "strength": chain["strength"],
            "kind": kind,
            "roles": section["roles"],
            "links": list(section.get("through", {}).values()),
            # Ask for geometry only. The chain owns all engineering limits.
            "limit": {
                "metric": "length_mm" if kind == "path" else "skew_mm",
                "minimum": 0,
            },
        }


def _topology(chain, sections, index, by_net):
    seen = set()
    for i, (spec, section) in enumerate(zip(chain["sections"], sections, strict=True)):
        section.pop("limit")
        errors = []
        if "reason" in section:
            errors.append(section["reason"])
        for lane, (start, end) in _LANES[chain["kind"]].items():
            ends = section["endpoints"]
            if not {start, end} <= ends.keys():
                errors.append(f"{lane} missing endpoints")
                continue
            first, last = ends[start], ends[end]
            net = first["net"]
            expected = spec.get("nets", {}).get(lane)
            if not expected or any(
                expected not in [p["net"], *p["aliases"]] for p in (first, last)
            ):
                errors.append(
                    f"{lane} expected net {expected!r}, found {net!r} and {last['net']!r}"
                )
            if net in seen:
                errors.append(f"{lane} repeated net {net}")
            seen.add(net)
            if i:
                prior = sections[i - 1]["endpoints"].get(end)
                ref = spec.get("through", {}).get(lane)
                if (
                    not prior
                    or ref != first["ref"]
                    or any(
                        prior[k] != first[k]
                        for k in ("component", "instance", "footprint", "ref")
                    )
                    or prior["pad"] == first["pad"]
                    or prior["pin"] == first["pin"]
                ):
                    errors.append(f"{lane} missing or mismatched series link {ref!r}")
            selected = [first, last]
            for selector in spec.get("branches", {}).get(lane, []):
                try:
                    branch = _select(index, selector)
                except ValueError as exc:
                    errors.append(f"{lane} branch {selector!r} {exc}")
                    continue
                if (
                    branch["net"] != net
                    or branch in selected
                    or branch["fit"] == "dnp"
                    or branch["nc"]
                ):
                    errors.append(f"{lane} invalid branch {selector!r}")
                selected.append(branch)
            other = [p for p in by_net[net] if p not in selected]
            if other or len(selected) > 2:
                section.setdefault("branches", {})[lane] = {
                    "declared": selected[2:],
                    "unexpected": other,
                }
                errors.append(f"{lane} branch requires independent copper review")
        ends = section["endpoints"]
        if chain["kind"] == "differential" and set(ends) == set(_ROLES["differential"]):
            p0, p1, n0, n1 = (ends[k]["footprint"] for k in _ROLES["differential"])
            if p0 != p1 and n0 != n1 and (p0 == n1 or p1 == n0):
                errors.append("opposite endpoint directions")
        if errors:
            section["value"] = None
            section["reason"] = ", ".join(errors)
            section["status"] = "unresolved"


def _geometry(path):
    """Follow the oriented walk, including both pad-center links."""
    nodes = path["nodes"]
    sequence = [nodes[1][2]]
    lengths = defaultdict(float)
    planar = 0.0
    transitions = []
    heading = None
    for i, (a, b) in enumerate(pairwise(nodes)):
        if 0 < i < len(nodes) - 2 and a[2] != b[2]:
            via = path["via_steps"][len(transitions)]
            transitions.append({**via, "station_mm": planar, "incoming": heading})
            heading = None
            sequence.append(b[2])
        else:
            length = dist(a[:2], b[:2])
            if i and length:
                heading = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
            lengths[sequence[-1]] += length
            planar += length
    depth = sum(t["physical"] for t in transitions)
    return {
        "sequence": sequence,
        "transitions": transitions,
        "planar_by_layer_mm": dict(lengths),
        "via_depth_mm": depth,
        "length_mm": planar + depth,
    }


def _stagger(a, b):
    """Project the via offset onto the common incoming trace direction."""
    u, v = a["incoming"], b["incoming"]
    if not u or not v or dist(u, v) > 1e-6:
        return None
    return sum((x - y) * along for x, y, along in zip(a["xy"], b["xy"], u, strict=True))


def _delay(chain, sections):
    model = chain.get("delay", {})
    if not _named(model.get("source")):
        raise KeyError("source")
    delay = {}
    for lane, roles in _LANES[chain["kind"]].items():
        total = 0.0
        for section in sections:
            route = section["geometry"][lane]
            for layer, length in route["planar_by_layer_mm"].items():
                total += length * model["layer_ps_per_mm"][str(layer)]
            if route["transitions"]:
                total += route["via_depth_mm"] * model["via_ps_per_mm"]
            for role in roles:
                pin = section["endpoints"][role]
                total += model["package_ps"][f"{pin['ref']}.{pin['pin']}"]
        delay[lane] = total
    return delay


def _status(spec, errors, violations):
    if violations:
        return "failed" if spec["strength"] == "required" else "review"
    return "unresolved" if errors else "measured"


def _measure(chain, sections):
    limits = chain.get("limits", {})
    errors, violations = [], []
    totals = defaultdict(float)
    row = {
        "id": chain["id"],
        "check": chain["kind"],
        "strength": chain["strength"],
        "sections": sections,
        "violations": violations,
    }

    def check(metric, value, section=None):
        if metric in limits and abs(value) > limits[metric] + 1e-9:
            violations.append(
                {
                    "section": section,
                    "metric": metric,
                    "value": value,
                    "maximum": limits[metric],
                }
            )

    continuous = bool(sections)
    if not sections:
        errors.append("missing sections")
    for section in sections:
        uid = section["id"]
        if section["status"] == "unresolved":
            continuous = False
            errors.append(f"{uid} {section['reason']}")
            continue
        geometry = section["geometry"] = {
            lane: _geometry(p) for lane, p in section["paths"].items()
        }
        for lane, g in geometry.items():
            totals[lane] += g["length_mm"]
        if chain["kind"] == "path":
            continue
        p, n = geometry["positive"], geometry["negative"]
        skew = section["signed_skew_mm"] = p["length_mm"] - n["length_mm"]
        check("section_skew_mm", skew, uid)
        if continuous:
            running = section["running_skew_mm"] = (
                totals["positive"] - totals["negative"]
            )
            check("running_skew_mm", running, uid)
        section["same_sequence"] = p["sequence"] == n["sequence"]
        if not section["same_sequence"]:
            if "same_sequence" in limits or "stagger_mm" in limits:
                violations.append(
                    {"section": uid, "metric": "same_sequence", "value": False}
                )
            continue
        section["station_skew_mm"] = []
        section["stagger_mm"] = []
        for i, (a, b) in enumerate(
            zip(p["transitions"], n["transitions"], strict=True)
        ):
            section["station_skew_mm"].append(a["station_mm"] - b["station_mm"])
            stagger = _stagger(a, b)
            section["stagger_mm"].append(stagger)
            if stagger is not None:
                check("stagger_mm", stagger, uid)
            elif "stagger_mm" in limits:
                errors.append(
                    f"{uid} transition {i + 1} lacks a common incoming direction"
                )
                section["status"] = "unresolved"
    if continuous:
        row["length_mm"] = dict(totals)
        check("length_mm", max(totals.values()))
        if chain["kind"] == "differential":
            skew = row["total_skew_mm"] = totals["positive"] - totals["negative"]
            check("total_skew_mm", skew)
        if "delay" in chain or limits.keys() & {"delay_ps", "skew_ps"}:
            try:
                delay = row["modeled_delay_ps"] = _delay(chain, sections)
            except KeyError as exc:
                errors.append(f"missing delay assumption {exc}")
            else:
                check("delay_ps", max(delay.values()))
                if chain["kind"] == "differential":
                    skew = row["modeled_skew_ps"] = (
                        delay["positive"] - delay["negative"]
                    )
                    check("skew_ps", skew)
    for section in sections:
        if any(v["section"] == section["id"] for v in violations):
            section["status"] = _status(chain, [], violations)
    if errors:
        row["reason"] = ", ".join(errors)
    row["status"] = _status(chain, errors, violations)
    return row


def _group(group, rows):
    ids = group.get("members")
    if (
        not isinstance(ids, list)
        or not all(_named(k) for k in ids)
        or len(ids) < 2
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("Expected at least two distinct chain IDs")
    layers = {}
    missing = []
    for uid in ids:
        if uid not in rows or "length_mm" not in rows[uid]:
            missing.append(uid)
        else:
            layers[uid] = sorted(
                {
                    layer
                    for s in rows[uid]["sections"]
                    for g in s["geometry"].values()
                    for layer in g["sequence"]
                }
            )
    mismatch = len({layer for seq in layers.values() for layer in seq}) > 1
    row = {
        **group,
        "check": "same_layer",
        "layers": layers,
        "status": _status(group, missing, mismatch),
    }
    if missing:
        row["reason"] = f"missing path geometry {missing}"
    return row


def measure_signal_chains(
    project, chains, *, groups=(), profile=None, variant=None, board=None, evidence=None
):
    """Check sourced chains and optional single-layer groups on one saved revision.

    Each section names independent nets and path or differential endpoint roles.
    Each later section names a fitted series reference per lane in through.
    Lengths include pad links and physical barrel travel. Delay requires a model.
    See the bundled signal-chains.md reference for the request fields.
    """
    chains, groups = deepcopy((list(chains), list(groups)))
    requests = [request for chain in chains for request in _requests(chain)]
    for group in groups:
        _validate(group, {"members"})
    items = chains + groups
    if len({item["id"] for item in items}) != len(items):
        raise ValueError("Duplicate signal check ID")
    bound = profiles.resolve_requirements(
        project.manifest, requests, profile=profile, variant=variant, board=board
    )
    design = EasyEDADesign.from_file(project.manifest, board=bound["evidence"]["board"])
    if design.project.source.digest != project.digest:
        raise ValueError("Changed signal project")
    fitted = (
        {ref: part["fit"] for ref, part in bound["variant"]["parts"].items()}
        if bound["variant"]
        else {}
    )
    index, _ = _terminals(design, fitted)
    by_net = defaultdict(list)
    for (key, _, _), pads in index.items():
        if key == "component":
            for pad in pads:
                by_net[pad["net"]].append(pad)
    pcb = design.project.source.board(design.board_uuid).pcb
    for pad in pcb.of("PAD"):
        if net := pad.body.get("netName"):
            by_net[net].append(
                {"ref": None, "pin": pad.body.get("num"), "pad": pad.key[2], "net": net}
            )
    report = quality.measure_requirements(project, bound, evidence=evidence)
    measured = {s["id"]: s for s in report["evaluated"]}
    rows = {}
    for chain in chains:
        uid = chain["id"]
        sections = [measured[f"{uid}/{i + 1}"] for i in range(len(chain["sections"]))]
        _topology(chain, sections, index, by_net)
        rows[uid] = _measure(chain, sections)
    results = [*rows.values(), *(_group(g, rows) for g in groups)]
    gaps = [
        {"id": r["id"], "reason": r["reason"]}
        for r in results
        if "reason" in r and r["status"] != "unresolved"
    ]
    facts = {
        **report["evidence"],
        "signal_requests_sha256": digest({"chains": chains, "groups": groups}),
    }
    return {
        **assessment(facts, items, results, unresolved=gaps),
        "rules": bound["rules"],
    }
