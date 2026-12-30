"""Read-only engineering consequences of saved and external input changes."""

from collections import defaultdict
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path

from ._assessment import bind_identity, digest

_ROUTE = {
    "nets",
    "rule_selection",
    "path",
    "reference_coverage",
    "nearby_copper",
    "refill",
    "artwork",
    "process",
}
_FIT = {
    "assembly",
    "bom",
    "cpl",
    "placement",
    "paste",
    "fit",
    "access",
    "path",
    "package",
}
_LEGEND = {"legend", "labels", "openings", "artwork", "package"}
_PART = _ROUTE | _FIT | _LEGEND | {"mating", "mounting", "escape"}
_RULE = _ROUTE | {
    "rules",
    "placement",
    "clearance",
    "stack",
    "inner_artwork",
    "agreement",
}
_UNKNOWN = _PART | _RULE | {"manual_comparison", "drawing"}
_SCOPES = {
    "annotation": ("drawing", "Drawing content changed", {"drawing"}),
    "legend": (
        "printed text",
        "Printed marks depend on the exported films and openings",
        _LEGEND,
    ),
    "copper": (
        "return and adjacent conductors",
        "A conductor can change the return path of another net",
        _ROUTE | {"inner_artwork", "clearance"},
    ),
    "outline": (
        "board envelope",
        "The board edge constrains mounting and copper",
        _PART | {"outline", "clearance"},
    ),
    "stack": (
        "physical layers",
        "Layer positions and reference surfaces determine routing and fabrication",
        _RULE,
    ),
    "rule": (
        "rule applicability",
        "Changed limits or selectors can affect neighboring nets",
        _RULE,
    ),
    "variant": (
        "population",
        "Fitted parts and supplier choices affect assembly and switched paths",
        _FIT,
    ),
    "process": (
        "supplier limits",
        "Process evidence depends on the selected service and revision",
        {"process", "dfm", "agreement", "package"},
    ),
    "unknown": (
        "unclassified dependency",
        "Cannot isolate this change to a known scope",
        _UNKNOWN,
    ),
}
for _kind in ("component", "property", "pad", "pad_net"):
    _SCOPES[_kind] = (
        "part and footprint",
        "Part geometry or mapping can affect mechanical interfaces, escapes and assembly",
        _PART,
    )
for _kind in ("endpoint", "net"):
    _SCOPES[_kind] = (
        "electrical identity",
        "Endpoint and net identities select paths and rules",
        _ROUTE,
    )


def _pair(value, name, gaps):
    if value is None:
        return None, None
    if isinstance(value, dict) and name in ("requirements", "placement", "delivery"):
        return value, None
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"Expected a before and after pair for {name}")
    for side, item in zip(("before", "after"), value):
        if item is None:
            gaps.append({"side": side, "reason": f"missing {name} input"})
    return value


def _external(value, name, identity, files):
    if value is None:
        return
    if name == "profiles":
        from .profiles.document import Profile, load_profile

        profile = value if isinstance(value, Profile) else load_profile(value)
        files.callback(profile.verify)
        bind_identity(identity, "design_profile_sha256", profile.digest)
        return profile.data["files"]
    if not isinstance(value, dict):
        from .profiles.references import Inputs

        path = Path(value)
        inputs = Inputs(path.parent)
        files.callback(inputs.finish)
        value = inputs.json(path.name)
        if name == "variants":
            bind_identity(identity, "variant_file_sha256", inputs.hashes[path.name])
    if name == "variants" and not (
        value.get("name") and isinstance(value.get("parts"), dict) and value["parts"]
    ):
        raise ValueError("Expected an assembly variant with parts")
    bind_identity(
        identity,
        "variant_sha256" if name == "variants" else "profile_sha256",
        digest(value),
    )
    return value


class _Consumers:
    """Index bound terminals by their physical footprint on each revision."""

    def __init__(self):
        self.by_net = defaultdict(set)
        self.by_footprint = defaultdict(set)

    def index(self, side, pcb, row):
        for pad in row["endpoints"].values():
            if pad["net"]:
                self.by_footprint[side, pcb, pad["footprint"]].add(pad["net"])
            for net in (pad["net"], *pad["aliases"]):
                if net:
                    self.by_net[net].add(row["id"])


def _inventory(side, identity, requirements, placement, delivery, consumers, gaps):
    scope = {}
    if "native_check_sha256" in identity:
        bind_identity(identity, "check_sha256", identity["native_check_sha256"])
    if requirements is not None:
        from .profiles.requirements import _verify_binding

        _verify_binding(requirements)
        gaps.extend(dict(item, side=side) for item in requirements["unresolved"])
        bind_identity(identity, "binding_sha256", requirements["binding_sha256"])
        evidence = requirements["evidence"]
        for key in ("project_sha256", "board", "pcb", "requests_sha256"):
            bind_identity(identity, key, evidence.get(key))
        for key in ("variant_sha256", "profile_sha256"):
            if evidence.get(key) is not None:
                bind_identity(
                    identity,
                    "design_profile_sha256" if key == "profile_sha256" else key,
                    evidence[key],
                )
        scope["requirements"] = {}
        for row in requirements["requirements"]:
            uid = row["id"]
            scope["requirements"][uid] = row
            consumers.index(side, identity["pcb"], row)
    if placement is not None:
        target = placement["target"]
        for key in ("board", "pcb", "digest"):
            bind_identity(
                identity, "project_sha256" if key == "digest" else key, target.get(key)
            )
        scope["placement"] = {
            k: placement[k]
            for k in (
                "status",
                "review_id",
                "decision_id",
                "fixedRefs",
                "adjustableMm",
                "requiresPlacementReview",
                "issues",
            )
            if k in placement
        }
    if delivery is not None:
        evidence = delivery["evidence"]
        if (
            "variant_file_sha256" in evidence
            and "variant_sha256" not in evidence
            and "variant_sha256" in identity
            and "variant_file_sha256" not in identity
        ):
            gaps.append(
                {
                    "side": side,
                    "reason": "Original variant file needed to match file and mapping digests",
                }
            )
        keys = {"project_sha256", "pcb", "check_sha256"} | {
            key
            for key in evidence
            if key in ("board", "minimum_silk_iou") or key.endswith("_sha256")
        }
        for key in sorted(keys):
            bind_identity(identity, key, evidence.get(key))
        scope["delivery"] = {
            k: delivery[k]
            for k in (
                "requested",
                "status",
                "source_status",
                "failed",
                "unresolved",
                "advisory",
                "excluded",
            )
            if k in delivery
        }
    return scope


def _targets(files):
    from .profiles.pcb import ROLES, decision_targets

    docs = {k: files[k] for k in ROLES if k in files}
    pcb = docs.setdefault("pcb", {})
    placement = pcb.pop("placementReview", {})
    decisions = {
        "placement": placement.pop("decision", None),
        "rules": pcb.get("decision"),
    }
    return decision_targets(docs), placement, pcb.get("routingPreferences"), decisions


def _saved_changes(delta, fixed, consumers, add, gaps):
    rules = delta["rules"]
    unclassified = set()
    for entry in delta["changes"]:
        kind, subject = entry["kind"], entry["subject"]
        dependency, reason, checks = _SCOPES.get(kind, _SCOPES["unknown"])
        bodies = [entry[k] or {} for k in ("before", "after")]
        for body in bodies:
            if "placement" in checks and body.get("ref") in fixed:
                reason += f". Revisit the fixed placement of {body['ref']}"
                break
        if kind == "unknown" or kind not in _SCOPES:
            unclassified.add(digest(subject))
            if kind != "unknown":
                gaps.append({"subject": subject, "reason": reason})
        elif "nearby_copper" in checks:
            gaps.append(
                {
                    "subject": subject,
                    "reason": "No spatial proof excludes neighboring nets or shared references",
                }
            )
        layers = sorted(
            {body["layerId"] for body in bodies if body.get("layerId") is not None},
            key=str,
        )
        nets = set()
        for side, body in zip(("before", "after"), bodies):
            if kind == "component" and body:
                nets.update(
                    consumers.by_footprint.get(
                        (side, subject["document"], subject["id"]), ()
                    )
                )
            nets.update(
                body[k]
                for k in ("netName", "padNet", "net")
                if isinstance(body.get(k), str)
            )
            if subject["type"] == "TERMINAL":
                nets.update(pad["net"] for pad in body.get("pads", []) if pad["net"])
        direct = sorted({uid for net in nets for uid in consumers.by_net.get(net, ())})
        add(
            kind,
            subject,
            dependency,
            reason,
            checks,
            layers=layers,
            nets=sorted(nets),
            direct=direct,
        )
    for item in delta["unresolved"]:
        if digest(item.get("subject")) in unclassified:
            continue
        add(
            "unknown",
            item.get("subject", {}),
            "correspondence",
            item["reason"],
            _UNKNOWN,
        )
    for item in rules["failed"] + rules["excluded"]:
        scope = {k: item[k] for k in ("net", "peer", "regions", "check") if k in item}
        add("rule", scope, *_SCOPES["rule"])
    gaps.extend(rules["unresolved"])


def _external_changes(external, changed, add, gaps):
    a, b = external["variants"]
    if a is not None and b is not None and a != b:
        left, right = a["parts"], b["parts"]
        refs = sorted(
            ref for ref in left.keys() | right.keys() if left.get(ref) != right.get(ref)
        )
        for ref in refs:
            add("variant", {"ref": ref}, *_SCOPES["variant"])
        if not refs:
            add(
                "variant",
                {},
                "variant identity",
                "Assembly plan identity changed",
                {"assembly", "package"},
            )
    elif changed("variant_sha256"):
        add("variant", {}, *_SCOPES["variant"])
    elif changed("variant_file_sha256"):
        add(
            "variant",
            {},
            "variant file",
            "The original assembly plan bytes changed",
            {"assembly", "package"},
        )
    a, b = external["profiles"]
    if (
        a is not None
        and b is not None
        and (changed("design_profile_sha256") or changed("project_sha256"))
    ):
        previous, current = _targets(a), _targets(b)
        targets, limits, preferences, decisions = previous
        next_targets, next_limits, next_preferences, next_decisions = current
        for scope, decision in decisions.items():
            if decision != next_decisions[scope] or (
                decision and changed("project_sha256")
            ):
                add(
                    "profile",
                    {"decision": scope},
                    "recorded decision",
                    f"The {scope} decision or its bound revision changed",
                    {scope},
                )
        if targets != next_targets:
            add("profile", {}, "design targets", "Layout targets changed", _RULE)
        if limits != next_limits:
            add(
                "placement",
                {},
                "placement policy",
                "Placement constraints changed",
                {"placement", "access", "escape"},
            )
        if preferences != next_preferences:
            add(
                "profile",
                {},
                "routing preferences",
                "Routing reminders changed",
                {"routing_preferences"},
            )
        if changed("design_profile_sha256") and previous == current:
            add(
                "profile",
                {},
                "profile evidence",
                "Profile changed outside the placement and rule targets",
                {"profile"},
            )
    elif changed("design_profile_sha256"):
        add(
            "profile",
            {},
            "design targets",
            "Profile changed but its targets cannot be compared",
            _RULE,
        )
        gaps.append({"reason": "missing profile targets"})
    if changed("profile_sha256"):
        add("process", {}, *_SCOPES["process"])


def _delivery_changes(previous, current, before, after, add):
    requested = set(previous["requested"])
    checks = requested ^ set(current["requested"])
    if checks:
        add("delivery", {}, "requested checks", "Delivery scope changed", checks)
    for field, reason, checks in (
        ("labels_sha256", "Expected label inventory changed", _LEGEND),
        ("silk_font_sha256", "Silkscreen font changed", _LEGEND),
        ("minimum_silk_iou", "Glyph overlap threshold changed", _LEGEND),
        (
            "sections_sha256",
            "Selected process sections changed",
            {"process", "dfm", "package"},
        ),
        (
            "gerber_sha256",
            "Gerber archive changed",
            _LEGEND | {"process", "assembly"},
        ),
    ):
        if before.get(field) != after.get(field):
            add("delivery", {"field": field}, "delivery evidence", reason, checks)

    left, right = previous.get("source_status", {}), current.get("source_status", {})
    outcomes = {
        name for name in left.keys() | right.keys() if left.get(name) != right.get(name)
    }
    if outcomes or previous["status"] != current["status"]:
        if "application" in outcomes or not outcomes:
            outcomes = requested | set(current["requested"])
        add("delivery", {}, "delivery outcome", "Inspection results changed", outcomes)


def change_impact(
    delta,
    *,
    requirements=None,
    placement=None,
    delivery=None,
    variants=None,
    profiles=None,
    processes=None,
):
    """Suggest fresh checks without transferring prior receipts or approvals.

    Pass compare_revision output and optional historical resolve_requirements,
    review_placement and summarize_delivery results. Supply (before, after)
    pairs for two-sided comparisons. Profiles select DESIGN.md files. Processes
    and variants accept mappings or JSON paths. A missing side stays unresolved.
    """
    delta, requirements, placement, delivery, variants, profiles, processes = deepcopy(
        (delta, requirements, placement, delivery, variants, profiles, processes)
    )
    before, after = dict(delta["before"]), dict(delta["after"])
    rules = delta["rules"]
    evidence = rules["evidence"]
    for identity, pin in ((before, "baseline"), (after, "final")):
        for key in ("project_sha256", "board", "pcb"):
            bind_identity(identity, key, identity.get(key))
        bind_identity(identity, "project_sha256", evidence.get(pin))
        for key in ("board", "pcb"):
            bind_identity(identity, key, evidence.get(key))
    gaps = list(delta["unresolved"])
    with ExitStack() as files:
        external = {}
        for name, value in (
            ("variants", variants),
            ("profiles", profiles),
            ("processes", processes),
        ):
            external[name] = tuple(
                _external(item, name, identity, files)
                for item, identity in zip(_pair(value, name, gaps), (before, after))
            )
        reqs = _pair(requirements, "requirements", gaps)
        places = _pair(placement, "placement", gaps)
        reports = _pair(delivery, "delivery", gaps)
        consumers = _Consumers()
        old, new = [
            _inventory(*args, consumers, gaps)
            for args in zip(("before", "after"), (before, after), reqs, places, reports)
        ]
    impacts = []
    ids = sorted(set(old.get("requirements", {})) | set(new.get("requirements", {})))
    fixed = set(old.get("placement", {}).get("fixedRefs", ()))
    requested = set(old.get("delivery", {}).get("requested", ()))

    def changed(key):
        return key in before and key in after and before[key] != after[key]

    def add(change, subject, dependency, reason, checks, *, affected=None, **details):
        if affected is None:
            affected = ids if "path" in checks else []
        impacts.append(
            dict(
                change=change,
                subject=subject,
                dependency=dependency,
                reason=reason,
                affected=affected,
                recheck=sorted(checks),
                **details,
            )
        )

    if changed("project_sha256") or changed("check_sha256"):
        add(
            "revision",
            {"pcb": before["pcb"]},
            "bound evidence",
            "Receipt identities apply only to the original revision and native check",
            requested | {"native", "reopen", "package"},
        )
    elif changed("films_sha256"):
        add(
            "films",
            {"pcb": before["pcb"]},
            "film evidence",
            "Production films changed",
            requested | {"artwork", "legend", "process", "package"},
        )
    if "delivery" in old and "delivery" in new:
        _delivery_changes(old["delivery"], new["delivery"], before, after, add)
    _saved_changes(delta, fixed, consumers, add, gaps)
    _external_changes(external, changed, add, gaps)
    if "requirements" in old and "requirements" in new:
        for uid in ids:
            if old["requirements"].get(uid) != new["requirements"].get(uid):
                add(
                    "requirement",
                    {"id": uid},
                    "circuit request",
                    "Requirement or resolved endpoint changed",
                    {"path", "reference_coverage"},
                    affected=[uid],
                )
    if (
        "placement" in old
        and "placement" in new
        and old["placement"] != new["placement"]
    ):
        previous, current = old["placement"], new["placement"]
        checks = {"access", "escape"}
        if current.get("requiresPlacementReview", True) or current.get(
            "decision_id"
        ) != previous.get("decision_id"):
            checks.add("placement")
        add(
            "placement",
            {},
            "placement review",
            "Candidate or placement decision changed",
            checks,
        )
    for scope in (old, new):
        if "requirements" in scope:
            scope["requirements"] = sorted(scope["requirements"])
    return {
        "before": before,
        "after": after,
        "historical": old,
        "current": new,
        "impacts": impacts,
        "recheck": sorted({check for row in impacts for check in row["recheck"]}),
        "unresolved": gaps,
        "approval": None,
    }
