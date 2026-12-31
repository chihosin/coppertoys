"""Read-only, scoped PCB reviews. A measured screen is never fabrication approval."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from . import quality
from ._review_checks import _pad_bodies
from ._review_summary import summarize_review
from .copper import CopperBoard, UnsupportedCopper, _matches_source, copper_issues
from .design import Design, records
from .eprj3 import Project, _same_value, digest, inventory
from .profiles.pcb import preset
from .profiles.planning import _select

__all__ = ["review_plan", "review_project", "summarize_review"]


def _policy(profile):
    defaults = preset()["pcb"]
    pcb = profile.data["files"].get("pcb", {}) if profile else {}
    return {
        "routingPreferences": defaults["routingPreferences"]
        | pcb.get("routingPreferences", {}),
        "editableText": pcb.get("silkscreen", {}).get(
            "editableText", defaults["silkscreen"]["editableText"]
        ),
    }


def _review(
    design,
    geometry,
    *,
    checks,
    profile,
    labels,
    rules,
    routing_style=None,
    target=None,
    gaps=(),
):
    requested = (
        tuple(checks) if checks is not None else ("routing", "copper", "power", "silk")
    )
    if not requested or set(requested) - {"routing", "copper", "power", "silk"}:
        raise ValueError("Select routing, copper, power or silk")
    if labels is not None and "silk" not in requested:
        raise ValueError("Expected labels require a silk review")
    policy = _policy(profile)
    if routing_style is not None and "routing" not in requested:
        raise ValueError("Routing style requires a routing review")
    sections, failures, advisory, missing = {}, [], [], []

    def add(name, result, preference=None):
        sections[name] = result
        if result["unresolved"]:
            missing.append(name)
        if result["findings"] and (
            not preference or policy["routingPreferences"][preference]
        ):
            advisory.append(name)

    prefs = policy["routingPreferences"]
    if gaps:
        from ._route_style import assess

        add("routing_style", assess(design, prefs, routing_style, gaps=gaps))
    elif "routing" in requested:
        from ._routing_review import _indices, _jogs, _pad_entries
        from .geometry import track_details

        details = track_details(geometry.traces, shorter_than=0)
        contacts = _indices(geometry, include_vias=True)
        sections["routing"] = quality._routing_profile(details, 0)
        if details.get("unresolved"):
            missing.append("routing")
        corners = policy["routingPreferences"]["avoidAcuteCopperCorners"]
        if corners and sections["routing"]["acute_junctions"]:
            advisory.append("acute_junctions")
        sections["pad_notches"] = quality.pad_notches(geometry)
        if (
            corners
            and sections["pad_notches"][
                "preview" if geometry.evidence == "plan" else "exposed"
            ]
        ):
            advisory.append("pad_notches")
        add("jogs", _jogs(geometry, details, contacts), "avoidUnnecessaryBends")
        crossings = [] if routing_style is not None or "style" in prefs else None
        add(
            "pad_entries",
            _pad_entries(geometry, crossings=crossings),
            "preferCenteredPadEntry",
        )
        add(
            "pad_side_contacts",
            quality.pad_side_contacts(geometry),
            "preferCenteredPadEntry",
        )
        if crossings is not None:
            from ._route_style import RouteContext, assess

            context = RouteContext(
                geometry,
                details,
                contacts[0],
                crossings,
                sections["jogs"]["findings"],
            )
            add(
                "routing_style",
                assess(design, prefs, routing_style, target=target, context=context),
            )
    if "copper" in requested:
        if geometry.evidence == "plan":
            missing.append("copper")
        else:
            audit = sections["connectivity"] = geometry.audit()
            failed, unknown = copper_issues(audit)
            failures.extend(failed)
            missing.extend(unknown)
            add(
                "copper_notches",
                quality.copper_notches(geometry),
                "avoidAcuteCopperCorners",
            )
            add(
                "track_coverage",
                quality.track_coverage(geometry),
                "reviewCoveredTracks",
            )
    if "power" in requested:
        if geometry.evidence == "plan" or not rules:
            missing.append("power")
        else:
            add(
                "pour_connections",
                quality.pour_connections(
                    geometry, rules, pad_bodies=dict(_pad_bodies(design))
                ),
            )
    if "silk" in requested:
        silk = sections["silk"] = quality.silk_inventory(design, expected=labels)
        if policy["editableText"]:
            if silk["missing"]:
                failures.append("editableText")
            if labels is None:
                missing.append("expectedLabels")
                if silk["graphics"] and not silk["strings"]:
                    advisory.append("graphicsWithoutBoardText")
    if profile:
        profile.verify()
    return {
        "status": "failed"
        if failures
        else "incomplete"
        if missing
        else "review"
        if advisory
        else "measured",
        "evidence": "plan"
        if gaps
        else geometry.evidence
        if set(requested) != {"silk"}
        else "records",
        "profile": profile.digest if profile else None,
        "policy": policy,
        "requested": list(requested),
        "failures": failures,
        "advisory": advisory,
        "missing": missing,
        "checks": sections,
    }


def review_plan(
    design: Design, *, checks=None, profile=None, labels=None, routing_style=None
) -> dict:
    """Inspect a draft without fills or edits. Use routing_style="default" for
    authored directions, joins and pad exits with profile preferences.
    """
    from .profiles import load_profile

    return _draft(
        design,
        checks,
        load_profile(profile) if profile else None,
        labels,
        routing_style,
    )


def _draft(design, checks, profile, labels, routing_style):
    checks = tuple(checks) if checks is not None else None
    geometry = None
    gaps = ()
    try:
        if checks is None or set(checks) != {"silk"}:
            geometry = CopperBoard.plan_geometry(design)
    except UnsupportedCopper as exc:
        prefs = _policy(profile)["routingPreferences"]
        if (
            not checks
            or set(checks) != {"routing"}
            or (routing_style is None and "style" not in prefs)
        ):
            raise
        gaps = exc.gaps
    return _review(
        design,
        geometry,
        checks=checks,
        profile=profile,
        labels=labels,
        rules=None,
        routing_style=routing_style,
        gaps=gaps,
    )


def _pending(design, project, checks, profile, labels, routing_style=None):
    result = _draft(
        design, checks, _select(project.manifest, profile), labels, routing_style
    )
    _verify(project)
    return result


def _verify(project):
    if digest(inventory(project.manifest.parent)) != project.digest:
        raise ValueError("Stale project")


def _rule_records(doc, kind):
    result = {}
    for head, row in records(doc, kind):
        # Pro materializes empty per-net selectors and length defaults on open.
        # Neither can assign a copper rule. Preserve all other selectors.
        if (
            kind == "RULE_SELECTOR"
            and row.keys()
            <= {"ruleOrder", "parent", "ruleKeyValue", "copperValue", "innerPlaneValue"}
            and not row.get("parent")
            and not row.get("copperValue")
            and not row.get("innerPlaneValue")
            and row.get("ruleKeyValue")
            in (None, {}, {"NET_LENGTH_TOLERANCE": ["default", None]})
        ):
            continue
        result[head["id"]] = row
    return result


def _verify_inputs(design, report, checks):
    """Copper verification alone does not bind board text or native rule records."""
    from .native import parse_documents

    if checks is not None and not {"silk", "power"}.intersection(checks):
        return
    live = parse_documents(report["source"])[report["pcb"]]
    if checks is None or "silk" in checks:

        def strings(doc):
            return {
                h["id"]: {k: r.get(k) for k in ("layerId", "text", "x", "y")}
                for h, r in records(doc, "STRING")
                if r.get("layerId") in (3, 4)
            }

        if not _matches_source(strings(design.doc), strings(live)):
            raise ValueError("Stale board text in native evidence")
    if checks is None or "power" in checks:
        for kind in (
            "RULE",
            "RULE_TEMPLATE",
            "NET_CLASS",
            "RULE_REGION",
            "RULE_SELECTOR",
            "REGION",
        ):
            saved, current = [_rule_records(doc, kind) for doc in (design.doc, live)]
            if not _matches_source(saved, current):
                raise ValueError(f"Stale {kind} in native evidence")


def review_project(
    project: Project | Path | str,
    board: str | None = None,
    *,
    evidence: dict | None = None,
    checks=None,
    profile=None,
    labels=None,
    plan=False,
    routing_style=None,
) -> dict:
    """Review a saved revision or its verified native-check/2 or examine evidence.

    Select any of routing, copper, power and silk. Use plan=True for a draft
    without saved fills. Optional labels are a list of {layer, text} records.
    The power screen compares nearby plated lands with native pour settings.
    Review policy comes from the selected DESIGN.md or linked project defaults.
    routing_style accepts a style name or a mapping with style, netStyles,
    minimumRadiusMm, inputGridMm, revision-bound paths and optional detours. Use "default" to
    activate the profile style or orthogonal-45. Omit for legacy profiles.
    """
    if type(plan) is not bool:
        raise ValueError("Use a boolean plan flag")
    supplied = isinstance(project, Project)
    if not supplied:
        project = Project.read(project)
    if project.duplicates:
        raise ValueError("Duplicate project records")
    selected = project.board(board)
    if len(selected.pcbs) != 1:
        raise ValueError("Select a board with one PCB")
    pcb = selected.pcb
    name = pcb.atoms[0].path
    stream = project.streams[name]
    design = Design._from_stream(stream)
    if supplied and isinstance(routing_style, dict) and routing_style.get("paths"):
        active = {
            uid: [(a.header, a.body) for a in atoms]
            for uid, atoms in stream.active.items()
        }
        if (
            digest(project.files) != project.digest
            or sha256(stream.encode()).hexdigest() != project.files.get(name)
            or not _same_value(design.docs, active)
        ):
            raise ValueError("Stale route exception source")
    if design.doc[0][1]["uuid"] != pcb.uuid:
        raise ValueError("Wrong PCB document")
    if evidence is not None and (plan or not isinstance(evidence, dict)):
        raise ValueError("Expected native evidence for a physical board")
    policy = _select(project.manifest, profile)
    if checks is not None:
        checks = tuple(checks)
    rules = None
    if plan:
        result = _draft(design, checks, policy, labels, routing_style)
    else:
        geometry = None
        if evidence is not None or not checks or set(checks) != {"silk"}:
            geometry = CopperBoard.from_project(
                project, selected.uuid, evidence=evidence
            )
        if evidence is not None:
            report = evidence.get("report", evidence)
            _verify_inputs(design, report, checks)
            rules = report.get("ruleSet")
        result = _review(
            design,
            geometry,
            checks=checks,
            profile=policy,
            labels=labels,
            rules=rules,
            routing_style=routing_style,
            target=(project.digest, selected.uuid, pcb.uuid),
        )
    _verify(project)
    if (
        "routing_style" in result["checks"]
        and evidence is not None
        and "report" in evidence
    ):
        result["checks"]["routing_style"]["check_sha256"] = evidence.get("sha256")
    return dict(digest=project.digest, board=selected.uuid, pcb=pcb.uuid, **result)
