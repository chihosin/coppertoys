"""Project existing review measurements without reading a board or running checks."""

from collections import Counter, defaultdict
from itertools import islice
from math import isfinite

from ._assessment import digest

_STYLE_SITES = {
    "routing_style": ("findings", "style_deviation", "inspect_source_and_intent"),
    "route_lines": ("lines", "line_direction", "compare_heading_and_offset"),
    "route_arcs": ("arcs", "arc_geometry", "check_radius_and_sweep"),
    "route_bends": ("bends", "direction_change", "check_tangents"),
    "route_exits": ("exits", "pad_exit", "inspect_escape_and_anchor"),
    "route_steps": ("steps", "step_geometry", "compare_constraints"),
}
_SCREENS = {
    "jogs": ("centerline_step", "check_clearance_and_tuning"),
    "pad_entries": ("offset_or_oblique_entry", "inspect_land_crossing"),
    "pad_side_contacts": ("stroke_overlap", "inspect_contact"),
    "copper_notches": ("acute_copper_join", "inspect_post_drill_contour"),
    "track_coverage": (
        "covered_by_frozen_copper",
        "refill_and_check_continuity_if_changed",
    ),
    "pour_connections": (
        "local_attachment_mismatch",
        "check_settings_and_separate_feeds",
    ),
}
_CONNECTIVITY = {
    "shorts": "inspect_contact",
    "disconnected": "trace_separate_components",
    "isolated_fills": "inspect_fill_connection",
    "open_ends": "trace_endpoint",
    "point_contacts": "inspect_contact_area",
    "inside_drill": "compare_track_and_drill",
}
_IDENTITY = (
    "primitive_ids",
    "primitive_id",
    "pad",
    "objects",
    "id",
    "text",
    "kind",
    "xy",
)
_REQUIREMENTS = {
    "power": "physical_fills_and_native_ruleSet",
    "copper": "physical_copper",
    "expectedLabels": "expected_board_strings",
    "pour_connections": "resolve_attachment_or_rule_selection",
    "copper_notches": "resolve_copper_attribution",
    "track_coverage": "resolve_net_or_layer",
}
_SHAPE_ERRORS = (
    AttributeError,
    KeyError,
    TypeError,
    ValueError,
    IndexError,
    OverflowError,
)


def _escape(key):
    return key.replace("~", "~0").replace("/", "~1")


def _audit_rows(name, rows):
    if name == "disconnected":
        for net, components in rows.items():
            if (
                not isinstance(components, list)
                or len(components) < 2
                or not all(isinstance(ids, list) and ids for ids in components)
            ):
                raise ValueError("Expected disconnected components")
            yield (
                _escape(net),
                {
                    "net": net,
                    "components": len(components),
                    "primitive_ids": [ids[0] for ids in components[:2]],
                },
            )
        return
    for i, row in enumerate(rows):
        if name != "inside_drill" and not isinstance(row, (list, tuple)):
            raise TypeError("Expected an audit row")
        if name == "shorts":
            a, b = row
            hit = {"primitive_ids": [a, b]}
        elif name == "open_ends":
            net, track, xy = row
            hit = {"net": net, "track_index": track, "xy": xy}
        elif name == "isolated_fills":
            net, ids = row
            hit = {"net": net, "primitive_ids": ids}
        elif name == "point_contacts":
            a, b, layer, xy = row
            hit = {"primitive_ids": [a, b], "layer": layer, "xy": xy}
        else:
            if not isinstance(row, str):
                raise ValueError("Expected a trace ID")
            hit = {"primitive_ids": [row]}
        yield i, hit


def _example(hit, pointer, size):
    example = {"pointer": pointer, "group_count": size}
    for key, value in hit.items():
        if key in ("svg", "pointer", "group_count", "omitted"):
            continue
        if isinstance(value, (list, tuple)) and len(value) > 4:
            example[key] = value[:4]
            example.setdefault("omitted", {})[key] = len(value) - 4
        else:
            example[key] = value
    if hit.get("xy") is None or hit.get("layer") is None:
        example["location_unavailable"] = "source_lacks_layer_or_xy"
    return example


def _identified(hit, extra):
    for key in ("primitive_id", "id", "pad", *extra):
        value = hit.get(key)
        if isinstance(value, str) and value.strip():
            return True
    return any(
        isinstance(ids, (list, tuple))
        and any(isinstance(v, str) and v.strip() for v in ids)
        for ids in (hit.get("primitive_ids"), hit.get("objects"))
    )


def _sample(rows, pointer, limit, *, weighted=False, extra=()):
    by_scope = defaultdict(list)
    counts = Counter()
    for index, hit in rows:
        xy = hit.get("xy")
        if xy is None and not _identified(hit, extra):
            raise ValueError("Expected an object identity or location")
        if xy is not None and (
            not isinstance(xy, (list, tuple))
            or len(xy) != 2
            or not all(not isinstance(v, bool) and isfinite(v) for v in xy)
        ):
            raise ValueError("Invalid coordinates")
        if hit.get("layer") is not None and type(hit["layer"]) is not int:
            raise TypeError("Expected a physical layer")
        key = (hit.get("layer") or 0, hit.get("net") or "", hit.get("region") or "")
        count = hit["count"] if weighted else 1
        if type(count) is not int or count < 1:
            raise ValueError("Invalid count")
        counts[key] += count
        by_scope[key].append((index, hit))

    def identity(pair):
        return tuple(str(pair[1].get(k, "")) for k in _IDENTITY)

    for items in by_scope.values():
        items.sort(key=identity)
    scopes = sorted(
        by_scope,
        key=lambda key: (-counts[key], *key[:2], identity(by_scope[key][0]), key[2]),
    )

    def representatives():
        active = scopes
        depth = 0
        while active:
            for key in active:
                index, hit = by_scope[key][depth]
                yield _example(hit, f"{pointer}/{index}", counts[key])
            depth += 1
            active = [key for key in active if len(by_scope[key]) > depth]

    total = counts.total()
    examples = list(islice(representatives(), min(total, limit)))
    shown = sum(hit["count"] for hit in examples) if weighted else len(examples)
    return {
        "pointer": pointer,
        "count": total,
        "groups": len(scopes),
        "group_count": counts[scopes[0]] if scopes else 0,
        "omitted": total - shown,
        "examples": examples,
    }


def _section(name, data, limit, unmapped):
    path = "/checks/" + _escape(name)
    groups = {}

    def add(family, field, reason, follow_up, *, weighted=False, unknown=()):
        rows = data[field]
        if not isinstance(rows, list) or not isinstance(unknown, (list, tuple)):
            raise TypeError("Expected measurement rows")
        if not rows and not unknown:
            return
        group = _sample(
            enumerate(rows),
            f"{path}/{field}",
            limit,
            weighted=weighted,
            extra=("text", "kind") if name == "silk" else (),
        )
        group.update(unresolved=len(unknown), reason=reason, follow_up=follow_up)
        if unknown:
            if not rows:
                group["reason"] = "unresolved"
            group["unresolved_reasons"] = dict(
                Counter(
                    r.get("reason") or r.get("attachment") or "unspecified"
                    for r in unknown
                )
            )
            group["unresolved_detail"] = _sample(
                enumerate(unknown),
                f"{path}/unresolved",
                limit - len(group["examples"]),
                extra=("reason", "attachment"),
            )
        groups[family] = group

    if name == "routing_style":
        coverage = dict(
            data["coverage"],
            style=data["options"]["style"],
            revision=data["revision"],
            options_sha256=data["options_sha256"],
            by_kind=dict(Counter(r["kind"] for r in data["findings"])),
        )
        for family, (field, reason, follow_up) in _STYLE_SITES.items():
            add(
                family,
                field,
                reason,
                follow_up,
                unknown=data["unresolved"] if field == "findings" else (),
            )
    elif name in _SCREENS:
        coverage = dict(data["coverage"])
        add(name, "findings", *_SCREENS[name], unknown=data["unresolved"])
        if name == "track_coverage":
            counts = coverage.pop("by_layer_net")
            coverage["partial"] = sum(r["partial"] for r in counts)
            coverage["by_layer_net"] = path + "/coverage/by_layer_net"
            denominators = {(r["layer"], r["net"]): r for r in counts}
            for hit in groups.get(name, {}).get("examples", []):
                hit["coverage"] = denominators[hit["layer"], hit["net"]]
        if name == "copper_notches":
            coverage["probe_mm"] = data["probe_mm"]
            add(
                "intrinsic",
                "intrinsic",
                "single_object_corner",
                "inspect_contour",
                weighted=True,
            )
    elif name == "routing":
        coverage = {k: data[k] for k in ("segments", "length_mm", "shorter_than_mm")}
        coverage["acute"] = len(data["acute"])
        add(
            "acute_junctions",
            "acute_junctions",
            "acute_centerline_angle",
            "inspect_actual_copper",
            unknown=data.get("unresolved", ()),
        )
        add("collinear", "collinear", "straight_centerline", "check_segment_boundaries")
        add("short", "short", "short_segment", "check_clearance_and_tuning")
    elif name == "pad_notches":
        preview = data["exposed"] is None
        field = "preview" if preview else "exposed"
        coverage = {"source": field, "preview": len(data["preview"])}
        add(name, field, "acute_land_gap", "compare_preview_and_fill")
        if not preview and data["preview"] != data["exposed"]:
            add(
                "pad_notches_preview",
                "preview",
                "preview_land_gap",
                "compare_preview_and_fill",
            )
    elif name == "silk":
        coverage = {k: len(data[k]) for k in ("strings", "attributes", "missing")}
        coverage["expected"] = data["expected"]
        coverage["graphics"] = sum(row["count"] for row in data["graphics"])
        add("strings", "strings", "board_string", "compare_expected_strings")
        add("attributes", "attributes", "visible_attribute", "inspect_legend")
        add(
            "editableText",
            "missing",
            "missing_expected_string",
            "check_layer_text_and_multiplicity",
        )
        add(
            "graphics",
            "graphics",
            "graphics_do_not_identify_letters",
            "compare_expected_strings",
            weighted=True,
        )
    elif name == "connectivity":
        coverage = {k: data[k] for k in ("minimum", "via_to_mask") if k in data}
        for family, follow_up in _CONNECTIVITY.items():
            rows = data.get(family)
            if not isinstance(rows, dict if family == "disconnected" else list):
                unmapped.append(f"{path}/{family}" if family in data else path)
                continue
            if rows:
                try:
                    group = _sample(
                        _audit_rows(family, rows), f"{path}/{family}", limit
                    )
                except _SHAPE_ERRORS:
                    unmapped.append(f"{path}/{family}")
                    continue
                groups[family] = dict(
                    group, unresolved=0, reason=family, follow_up=follow_up
                )
            coverage[family] = len(rows)
    else:
        raise ValueError("Unknown check")
    return coverage, groups


_SITE_SOURCES = {
    **dict.fromkeys(_STYLE_SITES, "authored"),
    "acute_junctions": "centerline",
    "jogs": "centerline",
    "pad_entries": "centerline",
    "pad_side_contacts": "stroke",
    "pad_notches": "exposed",
    "pad_notches_preview": "preview",
    "copper_notches": "post_drill",
    "track_coverage": "frozen_copper",
}
_CONTOURS = {"pad_notches", "pad_notches_preview", "copper_notches"}
_ANGLES = _CONTOURS | {"acute_junctions"}
_PAD_KEYS = ("pad", "ref", "pin", "local_id")


def _named(value):
    return isinstance(value, str) and bool(value.strip())


def _site_key(family, row):
    ids = row.get("primitive_ids")
    if (
        not _named(row.get("net"))
        or (row.get("layer") or 0) <= 0
        or row.get("xy") is None
        or (row.get("region") is not None and not _named(row["region"]))
        or not isinstance(ids, (tuple, list))
        or not ids
        or not all(map(_named, ids))
        or len(set(ids)) != len(ids)
    ):
        return None
    if family in _ANGLES:
        angle = row.get("angle")
        if type(angle) not in (int, float) or not 0 <= angle < 90:
            return None
    xy = tuple(row["xy"])
    scope = (row["layer"], row["net"], row.get("region"), xy)
    if family in _STYLE_SITES:
        return (*scope, tuple(ids), row.get("pad"), row.get("local_id"))
    if family == "acute_junctions":
        return scope if len(ids) == 2 else None
    if family == "copper_notches":
        return scope if len(ids) >= 2 else None
    if family == "track_coverage":
        return (*scope, ids[0]) if len(ids) == 1 else None
    if family == "jogs":
        points = row.get("points")
        if (
            not isinstance(points, (tuple, list))
            or len(points) < 4
            or not all(
                isinstance(p, (tuple, list))
                and len(p) == 2
                and all(type(x) in (int, float) for x in p)
                for p in points
            )
        ):
            return None
        path = tuple(map(tuple, points))
        return (*scope, tuple(ids), path) if path[1] == xy else None
    pad = tuple(row.get(k) for k in _PAD_KEYS)
    if any(v is not None and not isinstance(v, str) for v in pad):
        return None
    if not (
        _named(row.get("pad"))
        or (_named(row.get("ref")) and _named(row.get("pin")))
        or (row.get("ref") == "" and _named(row.get("local_id")))
    ):
        return None
    return (*scope, pad)


def _site_index(report, family, group):
    pointer = group["pointer"]
    _, _, check, field = pointer.split("/")
    section = report["checks"][check]
    source = _SITE_SOURCES[family]
    if check == "pad_notches":
        source = field
    elif check == "copper_notches":
        source = section.get("source")
        if source not in ("post_drill", "image"):
            raise ValueError("Unknown copper contour source")
    evidence = report["evidence"]
    if section.get("evidence", evidence) != evidence or (
        evidence == "plan"
        and source in ("post_drill", "image", "frozen_copper", "exposed")
    ):
        raise ValueError("Conflicting review evidence")
    by_site = defaultdict(list)
    unresolved = []
    for i, row in enumerate(section[field]):
        if (
            row.get("source", source) != source
            or row.get("evidence", evidence) != evidence
        ):
            raise ValueError("Conflicting review row source")
        key = _site_key(family, row)
        if key is None:
            unresolved.append(f"{pointer}/{i}")
        else:
            by_site[key].append((f"{pointer}/{i}", row))
    if family in _ANGLES:
        for rows in by_site.values():
            rows.sort(key=lambda pair: pair[1]["angle"])
    unresolved.extend(
        f"/checks/{check}/unresolved/{i}" for i in range(group["unresolved"])
    )
    return source, by_site, unresolved


def _site_example(family, source, rows, sha):
    first = rows[0][1]
    ids = list(dict.fromkeys(uid for _, row in rows for uid in row["primitive_ids"]))
    result = {
        "family": family,
        "report_sha256": sha,
        "source": source,
        "layer": first["layer"],
        "net": first["net"],
        "xy": list(first["xy"]),
        "rows": len(rows),
        "primitive_ids": ids[:8],
        "pointers": [ptr for ptr, _ in rows[:4]],
        "omitted_pointers": max(0, len(rows) - 4),
    }
    if family in _STYLE_SITES:
        for key in (
            "kind",
            "style",
            "transverse_mm",
            "deviation_deg",
            "change_deg",
            "radius_mm",
            "advice",
            "normal_deviation_deg",
        ):
            if key in first:
                result[key] = first[key]
    for key in ("region", *_PAD_KEYS):
        if key in first:
            result[key] = first[key]
    if len(ids) > 8:
        result["omitted_primitive_ids"] = len(ids) - 8
    if family in _ANGLES:
        angle = first["angle"]
        result.update(min_angle_deg=angle, distance_to_right_angle_deg=90 - angle)
        if len(rows) > 1:
            result["angles_deg"] = [row["angle"] for _, row in rows[:4]]
    return result


def _sites(report, family, group, limit, sha):
    source, by_site, unresolved = _site_index(report, family, group)
    if family == "routing_style":
        ordered = sorted(
            by_site.values(),
            key=lambda rows: -max(r.get("transverse_mm", 0) for _, r in rows),
        )
    elif family in _CONTOURS:
        ordered = sorted(by_site.values(), key=lambda rows: rows[0][1]["angle"])
    else:
        ordered = sorted(by_site.values(), key=len, reverse=True)
    examples = [_site_example(family, source, rows, sha) for rows in ordered[:limit]]
    result = {
        "family": family,
        "source": source,
        "reason": group["reason"],
        "row_count": group["count"],
        "site_count": len(ordered),
        "unresolved": len(unresolved),
        "omitted": len(ordered) - len(examples),
        "examples": examples,
    }
    if unresolved:
        shown = unresolved[: min(4, limit)]
        result.update(
            unresolved_pointers=shown, omitted_unresolved=len(unresolved) - len(shown)
        )
    return result


def resolve_site(report: dict, site: dict) -> list[dict]:
    """Verify a selected example and recover every source row, including omitted ones."""
    try:
        sha = digest(report)
        if site["report_sha256"] != sha:
            raise ValueError("Mismatched review digest")
        family = site["family"]
        group = summarize_review(report, examples_per_check=0)["groups"][family]
        source, by_site, _ = _site_index(report, family, group)
        for rows in by_site.values():
            if rows[0][0] == site["pointers"][0]:
                if digest(site) == digest(_site_example(family, source, rows, sha)):
                    return [row for _, row in rows]
                break
    except _SHAPE_ERRORS as exc:
        raise ValueError("Invalid or mismatched review site") from exc
    raise ValueError("Mismatched review site")


def summarize_review(
    report: dict, *, examples_per_check: int = 1, sites: bool = False
) -> dict:
    """Summarize a full PCB review, keeping JSON pointers into that exact report.

    Examples represent frequent layer, net and region groups. Counts do not
    rank risk. The source report owns the status and all policy decisions.
    With sites=True, also group routing and copper findings by exact location,
    path or covered trace. Each example belongs to this full report only.
    """
    if type(examples_per_check) is not int or examples_per_check < 0:
        raise ValueError("Expected a nonnegative integer example limit")
    if type(sites) is not bool:
        raise ValueError("Expected a boolean sites flag")
    if (
        not isinstance(report, dict)
        or not isinstance(report.get("checks"), dict)
        or (not report["checks"] and not report.get("missing"))
        or not all(isinstance(k, str) for k in report["checks"])
        or not isinstance(report.get("policy"), dict)
        or report.get("status") not in ("measured", "review", "incomplete", "failed")
        or not isinstance(report.get("evidence"), str)
        or not report.get("requested")
        or any(
            not isinstance(report.get(k), list)
            or not all(isinstance(v, str) for v in report[k])
            for k in ("requested", "failures", "advisory", "missing")
        )
    ):
        raise ValueError("Expected a full PCB review")
    result = {
        key: value for key, value in report.items() if key not in ("checks", "svg")
    }
    coverage, groups, unmapped = {}, {}, []
    for name, data in report["checks"].items():
        try:
            scope, findings = _section(name, data, examples_per_check, unmapped)
        except _SHAPE_ERRORS:
            unmapped.append("/checks/" + _escape(name))
            continue
        coverage[name] = scope
        groups.update(findings)
    result.update(
        coverage=coverage,
        groups=groups,
        unmapped=list(dict.fromkeys(unmapped)),
        requirements={
            k: _REQUIREMENTS.get(
                k, "resolve_measurement" if k in groups else "supply_missing_evidence"
            )
            for k in report["missing"]
        },
        sampling="representative_by_frequency",
        units={"xy": "mm", "angle": "degrees"},
    )
    if sites:
        sha = result["report_sha256"] = digest(report)
        result["sites"] = {
            family: _sites(report, family, group, examples_per_check, sha)
            for family, group in groups.items()
            if family in _SITE_SOURCES
        }
    return result
