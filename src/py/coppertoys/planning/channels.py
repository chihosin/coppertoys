"""Measure contiguous openings on straight sections of an unrouted placement."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, replace
from itertools import chain, groupby
from math import isfinite

from shapely import LineString, Point

from .._assessment import assessment, digest
from ..design import MIL, Design, records
from ..eprj3 import Atom, decode
from ..geometry import Feature, FeatureIndex, _plan_with_features
from ..layout_rules import LayoutRules
from ..pcb_rules import _matches, _selector
from ._space import check_layer, identified_keepouts, length, region, reservations

_EPS = 1e-9


def _barriers(design, reserved):
    for uid, owner, layer, kinds, area in identified_keepouts(design):
        if kinds & {"TRACK", "COPPER"}:
            name = f"{owner}.{uid}" if owner else uid
            yield Feature("keepout", name, "", (layer,), area)
    for layer, area in reserved:
        yield Feature("reservation", f"reserved:{layer}", "", (layer,), area)


def _spans(cut, contact, name):
    if contact.is_empty:
        return
    if hasattr(contact, "geoms"):
        for part in contact.geoms:
            yield from _spans(cut, part, name)
    else:
        ends = [cut.project(Point(contact.coords[i])) for i in (0, -1)]
        yield min(ends), max(ends), name


def _contact(cut, shape):
    contact = cut.intersection(shape)
    # A mil-to-mm round trip can move a coincident boundary by a few ulps.
    if contact.is_empty and cut.distance(shape) <= _EPS:
        return cut.intersection(shape.buffer(_EPS))
    return contact


def _openings(cut, area, features):
    # A point contact splits the section too. Subtracting a point from a
    # LineString in GEOS would otherwise silently keep the whole line.
    spans = list(_spans(cut, cut.difference(area), "edge"))
    spans.extend(_spans(cut, _contact(cut, area.boundary), "edge"))
    for item in features:
        if item.kind != "opening":
            spans.extend(_spans(cut, _contact(cut, item.geometry), item.name))
    spans.sort()
    intervals = []
    cursor = 0.0
    left = ["cut:start"]
    events = [*spans, (cut.length, cut.length, "cut:end")]
    for start, group in groupby(events, key=lambda span: span[0]):
        touching = list(group)
        if start > cursor + _EPS:
            intervals.append(
                {
                    "width_mm": start - cursor,
                    "points": [cut.interpolate(t).coords[0] for t in (cursor, start)],
                    "limits": [*left, *sorted({s[2] for s in touching})],
                }
            )
        for _, end, name in touching:
            if end > cursor + _EPS or left == ["cut:start"]:
                left = [name]
            elif abs(end - cursor) <= _EPS and name not in left:
                left.append(name)
            cursor = max(cursor, end)
    blockers = sorted({s[2] for s in spans})
    best = max(intervals, key=lambda x: x["width_mm"], default=None)
    return {
        "intervals": intervals,
        "largest_mm": best["width_mm"] if best else 0.0,
        "points": best["points"] if best else [],
        "limits": best["limits"] if best else blockers,
        "blockers": blockers,
    }


def _demand(section, rules):
    nets = section.get("nets")
    if not nets:
        return {"reason": "missing nets"}
    if section["kind"] == "ordinary":
        if any(key in section for key in ("widths_mm", "outer_mm", "gap_mm")):
            raise ValueError("Ordinary sections use LayoutRules")
        minimum = replace(rules, track_mil=rules.track_min_mil)
        return {
            "source": "LayoutRules",
            "widths_mm": [rules.track_mil * MIL] * len(nets),
            "outer_mm": [rules.track_clearance_mil * MIL] * 2,
            "gap_mm": rules.track_clearance_mil * MIL,
            "required_mm": rules.signal_channel_mm(len(nets)),
            "minimum_mm": minimum.signal_channel_mm(len(nets)),
        }
    if section["kind"] != "pair":
        return {"reason": "unsupported demand"}
    if len(nets) != 2 or any(
        section.get(k) is None for k in ("widths_mm", "outer_mm", "gap_mm", "source")
    ):
        return {
            "reason": "pair needs two nets, widths, outer clearances, gap and source"
        }
    widths, outer = section["widths_mm"], section["outer_mm"]
    source = section["source"]
    if (
        len(widths) != 2
        or len(outer) != 2
        or not isinstance(source, str)
        or not source.strip()
    ):
        raise ValueError("Invalid pair dimensions or source")
    gap = length(section["gap_mm"], positive=True)
    required = (
        sum(length(x, positive=True) for x in widths)
        + gap
        + sum(length(x) for x in outer)
    )
    return {
        "source": source,
        "widths_mm": widths,
        "outer_mm": outer,
        "gap_mm": gap,
        "required_mm": required,
        "minimum_mm": required,
    }


def _saved_scopes(design):
    """A portable ordinary rule cannot resolve scoped Pro overrides."""
    classes = {
        decode(h["id"])[1]: r["nets"] for h, r in records(design.doc, "NET_CLASS")
    }
    settings = {decode(h["id"])[1]: r for h, r in records(design.doc, "NET")}
    selectors = []
    for h, body in records(design.doc, "RULE_SELECTOR"):
        assignments = [
            body.get(field) or {}
            for field in ("ruleKeyValue", "copperValue", "innerPlaneValue")
        ]
        if not any(assignments) or any(
            group.get(key) not in ("default", "", None)
            for group in assignments
            for key in ("SAFE", "TRACK", "DIFFER_ENTAIL")
        ):
            selectors.append(_selector(Atom("", "", 0, h, body)))

    def applicable(nets, local, known):
        for scope in selectors:
            if (
                isinstance(scope, list)
                and len(scope) == 2
                and scope[0] == "REGION"
                and scope[1] not in known
            ) or any(
                _matches(scope, net, None, local, classes, settings.get(net, {}))
                is not False
                for net in nets
            ):
                yield scope

    return applicable


def _section(design, section, index, area, rules, regions, scopes):
    layer = check_layer(design, section["layer"])
    points = section["cut_mm"]
    if len(points) != 2 or any(
        len(p) != 2 or any(type(x) not in (int, float) or not isfinite(x) for x in p)
        for p in points
    ):
        raise ValueError("Expected two finite points in mm")
    cut = LineString(points)
    if cut.length <= _EPS:
        raise ValueError("Degenerate cut")
    nets = section.get("nets", [])
    if (
        not isinstance(nets, (list, tuple))
        or not all(isinstance(n, str) and n.strip() for n in nets)
        or len(nets) != len(set(nets))
    ):
        raise ValueError("Expected distinct net names")
    local = [r for r in regions if r["layer"] == layer and r["area"].intersects(cut)]
    row = {
        "check": "channel",
        "section": section["id"],
        "layer": layer,
        "cut_mm": points,
        "nets": nets,
        "kind": section["kind"],
        "regions": [r["id"] for r in local],
        "required_mm": None,
        "margin_mm": None,
        "status": "unresolved",
        **_openings(cut, area, index.query(cut, layer, clearance=_EPS)),
    }
    if set(nets) - design.net_names:
        return dict(row, reason="unknown net")
    overrides = list(scopes(nets, row["regions"], {r["id"] for r in regions}))
    if overrides:
        return dict(
            row,
            reason="saved selectors require separate resolution",
            selectors=overrides,
        )
    if any(not r["area"].covers(cut) for r in local):
        return dict(row, reason="cut crosses a rule boundary")
    if local:
        if len({r["rules"] for r in local}) != 1 or section["kind"] != "ordinary":
            return dict(row, reason="no common regional rule")
        rules = local[0]["rules"]
    row.update(_demand(section, rules))
    if row["required_mm"] is not None:
        row["margin_mm"] = row["largest_mm"] - row["required_mm"]
        if row["largest_mm"] < row["minimum_mm"] - _EPS:
            row["status"] = "failed"
        elif row["margin_mm"] < -_EPS:
            row["status"] = "review"
        else:
            row["status"] = "measured"
    return row


def _unique(items):
    ids = [item.get("id") for item in items]
    if not all(isinstance(i, str) and i.strip() for i in ids) or len(set(ids)) != len(
        ids
    ):
        raise ValueError("Expected distinct section or region IDs")


def measure_channels(
    design: Design,
    *,
    sections,
    rules: LayoutRules,
    reserved=None,
    edge_mm=0,
    regions=(),
) -> dict:
    """Measure straight cuts in board mm under supplied planning rules.

    Each section names an id, layer, two cut_mm points, nets and kind.
    Ordinary nets share one LayoutRules default. A pair needs ordered widths_mm,
    outer_mm, gap_mm and source. Regions supply id, layer, area and ordinary
    rules. A crossing or incompatible overlap leaves the demand unresolved.

    All lands remain obstacles, including same-net and unpopulated pads.
    Exclude reserved polygons and an optional extra board rim before measuring
    openings. Compare the raw spans with the full demand including both guards.
    This one-dimensional estimate cannot establish a clear path.
    """
    sections = deepcopy(list(sections))
    regions = [dict(r) for r in regions]
    _unique(sections)
    _unique(regions)
    if not isinstance(rules, LayoutRules) or any(
        not isinstance(r["rules"], LayoutRules) for r in regions
    ):
        raise ValueError("Expected LayoutRules")
    for r in regions:
        check_layer(design, r["layer"])
        region(r["area"])
    reserved = list(reservations(design, reserved))
    plan, features = _plan_with_features(design)
    area = region(plan.edge)
    if length(edge_mm):
        area = area.buffer(-edge_mm)
    index = FeatureIndex(
        chain(features, _barriers(design, reserved)), design.layers, "plan"
    )
    scopes = _saved_scopes(design)
    rows = [_section(design, s, index, area, rules, regions, scopes) for s in sections]
    result = assessment("plan", sections, rows)
    result.update(
        unit="mm",
        edge_mm=edge_mm,
        candidate_sha256=digest(
            design.docs
            if design.stackup is None
            else {"documents": design.docs, "stackup": asdict(design.stackup)}
        ),
        settings_sha256=digest(
            {
                "rules": asdict(rules),
                "edge_mm": edge_mm,
                "regions": [
                    (r["id"], r["layer"], r["area"].wkb_hex, asdict(r["rules"]))
                    for r in regions
                ],
                "reserved": [(layer, shape.wkb_hex) for layer, shape in reserved],
            }
        ),
        omitted=[
            "dynamic pours",
            "off-section geometry",
            "bends",
            "via access",
            "mechanical fit",
            "simultaneous demands across sections",
        ],
    )
    return result
