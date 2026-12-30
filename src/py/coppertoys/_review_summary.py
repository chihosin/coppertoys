"""Project existing review measurements without reading a board or running checks."""

from collections import Counter, defaultdict
from itertools import islice
from math import isfinite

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

    if name in _SCREENS:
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


def summarize_review(report: dict, *, examples_per_check: int = 1) -> dict:
    """Summarize a full PCB review, keeping JSON pointers into that exact report.

    Examples represent frequent layer, net and region groups. Counts do not
    rank risk. The source report owns the status and all policy decisions.
    """
    if type(examples_per_check) is not int or examples_per_check < 0:
        raise ValueError("Expected a nonnegative integer example limit")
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
    return result
