"""Plan default dimensions and verify private Pro qualification copies."""

from __future__ import annotations

from copy import deepcopy
from math import isclose, isfinite
from pathlib import Path

from ..electrical import resolve_rule, route_sizes, rule_unit_mm
from ..native import project_digest
from ..pcb_rules import _limits, _rules
from ..stackup import MIL
from .capture import RULES


def reconcile_sizes(pcb, configuration):
    """Compare the saved mil radii and widths with the native diameter readings."""
    rules = _rules(pcb)
    native = route_sizes(
        {
            "configuration": configuration,
            "net": [{"type": "net", "name": "default"}],
            "net_by_net": {},
            "region": [],
        },
        "default",
    )
    for kind in ("TRACK", "RADIUS"):
        if not rules[kind]:
            continue
        ((name, body),) = [
            (name, a.body)
            for name, a in rules[kind].items()
            if a.body.get("ruleState") == "DEFAULT"
        ]
        saved = _limits(kind, body["ruleContext"])
        for key, limits in saved.items():
            if key == "width":
                (limits,) = limits
                if limits["layer"] != 1:
                    raise ValueError("Layer-specific saved default")
            readback = native[key + "_mm"]
            if readback["rule"] != name or any(
                not isclose(limits[k], readback[k], rel_tol=0, abs_tol=1e-8)
                for k in ("min", "default", "max")
            ):
                raise ValueError(f"Conflicting saved and native {kind} limits")


def default_configuration(target, changes):
    """Compute a review-only target configuration with selected default dimensions."""
    from ..layout_rules import _defaults

    if not changes:
        return None
    if (
        target.target.get("routed") is not False
        or target.target.get("assignments") is not False
    ):
        raise ValueError("Target is routed or has unverified selector dependencies")
    if (
        target.issues
        or target.unmatched_nets
        or target.scopes.get("configuration", {}).get("setterAvailable") is not True
        or any(
            target.scopes.get(k, {}).get("status") != "ok" or target.value(k) is None
            for k in (*RULES, "stackup")
        )
    ):
        raise ValueError("Missing verified default capability")
    rules = {k: target.value(k) for k in RULES}
    if project_digest(Path(target.target["path"])) != target.target["digest"]:
        raise ValueError("Rule target changed since capture")
    fields = {"track_mil", "via_outer_mil", "via_drill_mil"}
    if (
        not changes.keys() <= fields
        or len(changes.keys() & (fields - {"track_mil"})) == 1
    ):
        raise ValueError("Select a track width or both via diameters")
    profile, context = _defaults(rules)
    categories = {
        "Track": "Physics",
        "Via Size": "Physics",
        "Safe Spacing": "Spacing",
        "Copper Zone": "Plane",
    }
    for net, overrides in context["net_overrides"].items():
        for kind, name in overrides.items():
            group = categories.get(kind)
            if not group or name not in rules["configuration"]["config"][group][kind]:
                raise ValueError(f"Unresolved {kind} assignment {name!r} on {net}")
    result = deepcopy(rules["configuration"])
    lookup = {"configuration": result, "net": []}
    for key, value in changes.items():
        if (
            type(value) not in (int, float)
            or not isfinite(value)
            or value <= 0
            or round(value, 6) != value
        ):
            raise ValueError(f"Unsupported precision for {key}")
        via = key != "track_mil"
        rule = resolve_rule(
            lookup, "Physics", "Via Size" if via else "Track", "default"
        )
        form = rule["definition"]["form"]
        size = value * MIL / rule_unit_mm(rule)
        if via:
            field = (
                "viaOuterdiameterDefault"
                if key == "via_outer_mil"
                else "viaInnerdiameterDefault"
            )
            form[field] = size
        else:
            if set(form["data"]) != {"1"}:
                raise ValueError("Layer-specific default width")
            form["data"]["1"]["defaultValue"] = size
    projected, remaining = _defaults(dict(rules, configuration=result))
    if remaining != context or any(
        getattr(projected, k) != v for k, v in changes.items()
    ):
        raise ValueError("Unverified target dependencies")
    return None if projected == profile else result


def rule_blockers(target):
    reasons = ["No qualified default overwrite on this client build"]
    if not target.scopes["configuration"].get("setterAvailable"):
        reasons.append("Missing overwriteCurrentRuleConfiguration")
    if target.target.get("routed", True):
        reasons.append("Requires an unrouted board")
    if target.target.get("assignments"):
        reasons.append("Target has scoped assignments to protect")
    return reasons


def _proposal(profile, target, fields):
    from .references import fingerprint
    from .review import read_defaults

    if not fields or len(fields) != len(set(fields)):
        raise ValueError("Select distinct default fields")
    source = profile.data["files"].get("rules")
    if not source:
        raise ValueError("Missing rule profile")
    proposed = read_defaults(source)
    if not set(fields) <= proposed.keys():
        raise ValueError("Unknown default field")
    desired = {k: proposed[k] for k in fields}
    configuration = default_configuration(target, desired)
    current = read_defaults({"configuration": target.value("configuration")})
    changes = [
        {"field": k, "before": current[k], "after": v, "unit": "mil"}
        for k, v in desired.items()
        if current[k] != v
    ]
    result = {
        "schema": 1,
        "operation": "defaults",
        "profile": profile.digest,
        "source": str(profile.path),
        "target": target.target,
        "fields": sorted(fields),
        "scopes": fingerprint(target.scopes),
        "changes": changes,
        "payload": fingerprint(configuration),
    }
    return dict(result, review_id=fingerprint(result)), desired, configuration


def _check_saved(before, after, values):
    from ..eprj3 import _same_value, decode
    from ..layout_rules import _single

    pcb = before.board().pcb
    saved = after.board().pcb
    name = pcb.atoms[0].path
    exceptions = {before.manifest.name, name}
    if (
        before.files.keys() != after.files.keys()
        or any(
            before.files[k] != after.files[k] for k in before.files.keys() - exceptions
        )
        or len(before.streams[name].active) != 1
        or len(after.streams[name].active) != 1
    ):
        raise ValueError("Unexpected project files or PCB documents")
    expected = deepcopy(before.manifest_data)
    for key in ("version", "updateTime"):
        expected["profile"]["pcbs"][pcb.uuid][key] = after.profile["pcbs"][pcb.uuid][
            key
        ]
    if not _same_value(expected, after.manifest_data):
        raise ValueError("Unexpected manifest change")
    seen = set()
    for old, new in zip(pcb.atoms, saved.atoms, strict=True):
        record = deepcopy(old.body)
        if old.key[1] == "DOCHEAD":
            for k in ("client", "version", "updateTime"):
                record[k] = new.body[k]
        elif old.key[1] == "RULE" and record["ruleState"] == "DEFAULT":
            _, kind, _ = decode(old.key[2])
            ctx = record["ruleContext"]
            if kind == "TRACK" and "track_mil" in values:
                _single(ctx["track"])["stroDef"] = values["track_mil"]
                seen.add("track_mil")
            elif kind == "RADIUS" and "via_outer_mil" in values:
                ctx.update(
                    defRadius=values["via_outer_mil"] / 2,
                    defInner=values["via_drill_mil"] / 2,
                )
                seen.update(("via_outer_mil", "via_drill_mil"))
        if (
            old.key != new.key
            or not _same_value(old.header, new.header)
            or not _equal_numbers(record, new.body)
        ):
            raise ValueError(f"Unexpected saved change at {old.location()}")
    if seen != values.keys():
        raise ValueError("Missing saved defaults")


def _equal_numbers(a, b):
    if type(a) in (float, int):
        return type(b) in (float, int) and a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_equal_numbers(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_equal_numbers(x, y) for x, y in zip(a, b))
    return a == b


def _default_trial(
    client,
    profile,
    manifest,
    *,
    fields,
    destination=None,
    approved=None,
    workspace=None,
):
    """Exercise the native writer on a private copy. Require an independent closed readback."""
    import json
    from tempfile import TemporaryDirectory

    from ..circuit import _closed_project
    from ..eprj3 import Project, tree_inventory
    from ..native import drc_passed, examine, validate_sources
    from ..transaction import publish_copy, publish_directory
    from .capture import capture_board
    from .document import load_profile
    from .transfer import check_inputs, destination_for

    if (destination is None) != (approved is None):
        raise ValueError("Supply both a review ID and a destination")
    profile = load_profile(profile)
    project = Project.read(manifest)
    board = project.board()
    with client.task() as owned:
        target = capture_board(project.manifest, client=owned, workspace=workspace)
        plan, values, replacement = _proposal(profile, target, fields)
        build = target.target["build"]
        check_inputs(project, profile, build, owned)
        if destination is None:
            return plan
        dest = destination_for(destination, project, profile)
        if plan["review_id"] != approved:
            raise ValueError("Stale rule approval")
        if replacement is None:
            return dict(plan, status="unchanged")
        expected = {k: target.value(k) for k in (*RULES, "stackup")}
        with TemporaryDirectory(dir=dest.parent) as tmp:
            path = publish_copy(
                project.manifest, Path(tmp) / "trial", project.digest, {}, Project.read
            )
            staged = Project.read(path)
            validate_sources(owned, staged)
            _check_saved(project, staged, {})
            with _closed_project(owned, path, require_half_offline=True) as session:
                owned._require_local_project(session, path)
                info = owned.inspect_project(session)
                (live,) = info["boards"]
                args = {
                    "project": info["project"]["uuid"],
                    "board": board.title,
                    "boardId": board.uuid,
                    "pcb": board.pcb.uuid,
                }
                if (
                    live["uuid"],
                    live["name"],
                    [p["uuid"] for p in live["pcbs"]],
                    info["client_version"],
                ) != (
                    board.uuid,
                    board.title,
                    [board.pcb.uuid],
                    target.target["version"],
                ):
                    raise ValueError("Rule target changed")
                check_inputs(project, profile, build, owned)
                owned._require_local_project(session, path)
                if tree_inventory(path.parent) != tree_inventory(
                    project.manifest.parent
                ):
                    raise ValueError("Stale staged project")
                result = json.loads(
                    owned._invoke(
                        session,
                        "profile.js",
                        dict(
                            args,
                            write={"expected": expected, "configuration": replacement},
                        ),
                        timeout=120,
                    )["json"]
                )
                owned._require_local_project(session, path)
                if (
                    result.get("saved") is not True
                    or not drc_passed(result["drc"])
                    or any(result.get(k) != v for k, v in args.items())
                    or result["version"] != target.target["version"]
                ):
                    raise ValueError("Unconfirmed native save")
                closed = tree_inventory(path.parent)
            if tree_inventory(path.parent) != closed:
                raise ValueError("Project changed on close")
            saved = Project.read(path)
            _check_saved(project, saved, values)
            validate_sources(owned, saved)
            reopened = examine(
                owned, path, schematic=False, expected_digest=saved.digest
            )
            rules = {k: expected[k] for k in RULES}
            rules["configuration"] = replacement
            if (
                reopened["session"] == session
                or reopened["version"] != target.target["version"]
                or not drc_passed(reopened["drc"])
                or not _equal_numbers(reopened["ruleSet"], rules)
                or not _equal_numbers(reopened["stackup"], expected["stackup"])
            ):
                raise ValueError("Native rule verification failed")
            reconcile_sizes(saved.board().pcb, reopened["ruleSet"]["configuration"])
            check_inputs(project, profile, build, owned)
            if (
                tree_inventory(path.parent) != closed
                or destination_for(destination, project, profile) != dest
            ):
                raise ValueError("Rule candidate changed")
            publish_directory(path.parent, dest)
    return dict(
        plan,
        status="verified",
        manifest=str(dest / path.name),
        receipt={"digest": saved.digest, "save": result, "reopen": reopened},
    )
