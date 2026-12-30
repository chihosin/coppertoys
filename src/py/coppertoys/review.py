"""Read-only, scoped PCB reviews. A measured screen is never fabrication approval."""

from __future__ import annotations

from pathlib import Path

from . import quality
from ._review_checks import _pad_bodies
from ._review_summary import summarize_review
from .copper import CopperBoard, _matches_source, copper_issues
from .design import Design, records
from .eprj3 import Project, digest, inventory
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


def _review(design, geometry, *, checks, profile, labels, rules):
    requested = (
        tuple(checks) if checks is not None else ("routing", "copper", "power", "silk")
    )
    if not requested or set(requested) - {"routing", "copper", "power", "silk"}:
        raise ValueError("Select routing, copper, power or silk")
    if labels is not None and "silk" not in requested:
        raise ValueError("Expected labels require a silk review")
    policy = _policy(profile)
    sections, failures, advisory, missing = {}, [], [], []

    def add(name, result, preference=None):
        sections[name] = result
        if result["unresolved"]:
            missing.append(name)
        if result["findings"] and (
            not preference or policy["routingPreferences"][preference]
        ):
            advisory.append(name)

    if "routing" in requested:
        sections["routing"] = quality.routing_profile(geometry.traces, shorter_than=0)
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
        add("jogs", quality.routing_jogs(geometry), "avoidUnnecessaryBends")
        add("pad_entries", quality.pad_entries(geometry), "preferCenteredPadEntry")
        add(
            "pad_side_contacts",
            quality.pad_side_contacts(geometry),
            "preferCenteredPadEntry",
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
        "evidence": geometry.evidence if set(requested) != {"silk"} else "records",
        "profile": profile.digest if profile else None,
        "policy": policy,
        "requested": list(requested),
        "failures": failures,
        "advisory": advisory,
        "missing": missing,
        "checks": sections,
    }


def review_plan(design: Design, *, checks=None, profile=None, labels=None) -> dict:
    """Inspect an in-memory candidate. No fills, editor actions or inferred approval."""
    from .profiles import load_profile

    return _draft(design, checks, load_profile(profile) if profile else None, labels)


def _draft(design, checks, profile, labels):
    checks = tuple(checks) if checks is not None else None
    geometry = (
        CopperBoard.plan_geometry(design)
        if checks is None or set(checks) != {"silk"}
        else None
    )
    return _review(
        design,
        geometry,
        checks=checks,
        profile=profile,
        labels=labels,
        rules=None,
    )


def _pending(design, project, checks, profile, labels):
    result = _draft(design, checks, _select(project.manifest, profile), labels)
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
) -> dict:
    """Review a saved revision or its verified native-check/2 or examine evidence.

    Select any of routing, copper, power and silk. Use plan=True for a draft
    without saved fills. Optional labels are a list of {layer, text} records.
    The power screen compares nearby plated lands with native pour settings.
    Review policy comes from the selected DESIGN.md or linked project defaults.
    """
    if type(plan) is not bool:
        raise ValueError("Use a boolean plan flag")
    if not isinstance(project, Project):
        project = Project.read(project)
    if project.duplicates:
        raise ValueError("Duplicate project records")
    selected = project.board(board)
    if len(selected.pcbs) != 1:
        raise ValueError("Select a board with one PCB")
    pcb = selected.pcb
    design = Design._from_stream(project.streams[pcb.atoms[0].path])
    if design.doc[0][1]["uuid"] != pcb.uuid:
        raise ValueError("Wrong PCB document")
    if evidence is not None and (plan or not isinstance(evidence, dict)):
        raise ValueError("Expected native evidence for a physical board")
    policy = _select(project.manifest, profile)
    if checks is not None:
        checks = tuple(checks)
    rules = None
    if plan:
        result = _draft(design, checks, policy, labels)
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
            design, geometry, checks=checks, profile=policy, labels=labels, rules=rules
        )
    _verify(project)
    return dict(digest=project.digest, board=selected.uuid, pcb=pcb.uuid, **result)
