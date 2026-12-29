"""Source-addressed, detached schematic style checks."""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter
from html import escape
from pathlib import Path

from ..drawing import (
    _component_pose,
    _generated_labels,
    _Pose,
    _profile_frame,
    draw_page,
)
from ..drawing_assets import embedded_content
from ..eprj3 import SDK_METADATA_KEY, Project, digest, inventory
from ..schematic import Schematic, SymbolKind, attributes
from ..schematic_graph import _xy
from ..schematic_language import captions, is_caution, page_number
from .board import publish_files
from .creation import _resolve_style, native_style
from .document import ROLES, load_profile
from .references import Inputs, fingerprint


def _styles(profile, policy):
    data = profile.data
    schema = data["files"].get("schematic", {})
    if not schema and policy is None:
        raise ValueError("Select a profile with schematic.json")
    styles = {}
    if policy:
        # Use the same inherited roles as creation, including token-only profiles.
        schema = schema | {"newSheet": policy.new_sheet, "sections": policy.sections}
        styles.update(
            {
                role: {"expected": value, "inherited": True}
                for role, value in policy.roles.items()
            }
        )
    for role, entry in schema.get("roles", {}).items():
        name = entry["component"]
        component = data["tokens"]["components"][name]
        expected = (
            policy.roles[role]
            if policy
            else native_style(component, entry["nativeFontSize"])
        )
        if expected is None:
            continue
        token = f"components.{name}"
        raw = data["raw"]["components"][name]
        styles[role] = {
            "expected": expected,
            "token": token,
            "line": data["locations"][token],
            "colorToken": raw.get("textColor"),
            "typographyToken": raw.get("typography"),
            "file": data["sources"]["schematic"]["file"],
        }
    return schema, styles


def _overlaps(a, b):
    x, y, w, h = a
    X, Y, W, H = b
    return x < X + W and X < x + w and y < Y + H and Y < y + h


def _page_point(body):
    return _Pose().point(*_xy(body))


def _marks(page, pins):
    """Count only saved wire endpoints and pin anchors, never geometric crossings."""
    explicit = {
        _page_point(r.body)
        for r in page.document.of("JUNCTION")
        if "x" in r.body and "y" in r.body
    }
    wires = {row.key[2] for row in page.document.of("WIRE")}
    ends = Counter()
    for line in page.document.of("LINE"):
        if line.body.get("lineGroup") not in wires:
            continue
        a, b = (_Pose().point(*_xy(line.body, k)) for k in ("start", "end"))
        if a != b:
            ends.update((a, b))
    symbols = {}
    nc = set()
    for pin in pins:
        point = tuple(round(v, 8) for v in pin["point"])
        if point in ends:
            ends[point] += 1
        owner, key = pin["owner"], pin["source"]["id"]
        if owner is None:
            continue
        symbol = page.components[owner].symbol
        if symbol.uuid not in symbols:
            symbols[symbol.uuid] = attributes(symbol)
        marker = page.attrs.get(f"{owner}-{key}", {}).get(
            "NO_CONNECT", symbols[symbol.uuid].get(key, {}).get("NO_CONNECT")
        )
        if marker and marker.body.get("value") == "yes":
            nc.add(point)
    return sorted(explicit | {p for p, n in ends.items() if n >= 3}), sorted(nc)


def _sheet_segments(document, pose):
    for row in document.of("POLY"):
        body = row.body
        sign = 1 if body.get("yAxisDirection") == "up" else -1
        points = [pose.point(p["x"], sign * p["y"]) for p in body.get("points", [])]
        if body.get("closed") and points:
            points.append(points[0])
        for a, b in itertools.pairwise(points):
            yield a, b, (body.get("strokeWidth") or 0) / 2


def _crosses(box, a, b, radius):
    start, end = 0, 1
    for axis in (0, 1):
        low = box[axis] - radius
        high = box[axis] + box[axis + 2] + radius
        delta = b[axis] - a[axis]
        if not delta:
            if not low <= a[axis] <= high:
                return False
            continue
        t1, t2 = (low - a[axis]) / delta, (high - a[axis]) / delta
        start = max(start, min(t1, t2))
        end = min(end, max(t1, t2))
        if start > end:
            return False
    return True


def _geometry(page, layout, items, schema, junctions):
    frames = [
        r["bbox"]
        for r in layout["components"]
        if page.components[r["source"]["id"]].kind == SymbolKind.FRAME
    ]
    findings = []
    if len(frames) != 1:
        findings.append({"issue": "unverified page boundary"})
    dividers = list(_sheet_segments(page.document, _Pose()))
    frame = _profile_frame(page)
    if frame:
        dividers.extend(_sheet_segments(frame.symbol, _component_pose(frame)))
    labels = layout["texts"]
    by_line = {(item["source"]["path"], item["source"]["line"]): item for item in items}
    boxes = {}
    for row in labels:
        key = row["source"]["path"], row["source"]["line"]
        if key in by_line:
            boxes.setdefault(key, []).append(row["bbox"])
    margin = schema.get("newSheet", {}).get("contentMarginMm", 0) / 0.254
    grid = schema.get("newSheet", {}).get("preferredGridMm")
    for key, item in by_line.items():
        risks = item["risks"]
        if key not in boxes:
            risks.append("missing preview geometry")
        if (
            grid
            and all(type(x) in (float, int) for x in item["position"])
            and any(
                abs(v * 0.254 / grid - round(v * 0.254 / grid)) > 1e-6
                for v in item["position"]
            )
        ):
            risks.append("off preferred grid")
        for box in boxes.get(key, []):
            x, y, w, h = box
            if any(_crosses(box, *segment) for segment in dividers):
                risks.append("possible graphic overlap")
            if len(frames) == 1:
                X, Y, W, H = frames[0]
                clearance = min(x - X, y - Y, X + W - x - w, Y + H - y - h)
                if clearance < 0:
                    risks.append("clipped text")
                elif clearance < margin:
                    risks.append("margin")
            if any(
                r["source"] != item["source"] and _overlaps(box, r["bbox"])
                for r in labels
            ):
                risks.append("possible text collision")
            if any(
                x <= px <= x + w and y <= py <= y + h
                for px, py in (p["point"] for p in layout["pins"])
            ):
                risks.append("possible pin overlap")
            if any(x <= px <= x + w and y <= py <= y + h for px, py in junctions):
                risks.append("junction visibility")
        item["risks"] = sorted(set(risks))
        if risks:
            item["action"] = "review"
    return findings


def _gray(match):
    color = match[2][1:]
    value = round(
        sum(
            int(color[i : i + 2], 16) * w
            for i, w in ((0, 0.2126), (2, 0.7152), (4, 0.0722))
        )
    )
    return match[1] + "#" + f"{value:02x}" * 3


def _annotated(plot, junctions, nc, items=()):
    """Link proposed text boxes to review items without covering the drawing."""
    by_line = {(item["source"]["path"], item["source"]["line"]): item for item in items}
    markers = [
        f'<circle class="junction" cx="{x}" cy="{y}" r="2.5" fill="#171b20" stroke="none"/>'
        for x, y in junctions
    ]
    markers.extend(
        f'<path class="no-connect" d="M {x - 4} {y - 4} l 8 8 M {x - 4} {y + 4} l 8 -8"/>'
        for x, y in nc
    )
    for label in plot.layout["texts"]:
        source = label["source"]
        item = by_line.get((source["path"], source["line"]))
        if not item or item["action"] == "match":
            continue
        identifier = escape(str(source["id"]))
        details = [item["role"] or "unassigned", item["action"], *item["risks"]]
        title = escape(" · ".join(details))
        x, y, width, height = label["bbox"]
        stroke = (
            'stroke="#933e2b" stroke-dasharray="4 3"'
            if "clipped text" in item["risks"]
            else 'stroke="none"'
        )
        markers.append(
            f'<rect data-item="{identifier}" x="{x:g}" y="{y:g}" '
            f'width="{width:g}" height="{height:g}" pointer-events="all" '
            f'fill="none" {stroke}><title>{identifier} · {title}</title></rect>'
        )
    body, end, tail = plot.svg.rpartition("</svg>")
    return body + "\n".join(markers) + end + tail


def _frame_findings(project, page, style, index, count):
    """Compare generated frame geometry with the selected layout, without editing it."""
    from ..project_builder import _SIZES
    from ..schematic_layout import frame_layout

    frame = _profile_frame(page)
    if not frame:
        return [{"issue": "unverified generated frame"}]
    attrs = {k: item.body for k, item in frame.attrs.items()}

    def text(key):
        return attrs.get(key, {}).get("value") or ""

    if text("Size") not in _SIZES:
        return [{"issue": "unverified generated paper"}]
    width, height = (mm / 0.254 for mm in _SIZES[text("Size")])
    block = {
        k: text(key)
        for k, key in (
            ("company", "Comp"),
            ("revision", "Rev"),
            ("date", "Date"),
            ("documentNumber", "DocumentNumber"),
            ("drawnBy", "DrawnBy"),
            ("checkedBy", "CheckedBy"),
            ("approvedBy", "ApprovedBy"),
        )
    }
    sections = []
    for i in range(1, 17):
        if not text(f"Section{i}"):
            break
        fields = [text(f"Section{i}").partition("   ")[2], text(f"Detail{i}")]
        if f"Caption{i}" in attrs:
            fields.append(text(f"Caption{i}"))
        sections.append(fields)
    comments = {i: text(f"Comment{i}") for i in range(1, 10) if f"Comment{i}" in attrs}
    try:
        fields, rules, mark, border = frame_layout(
            style,
            width,
            height,
            text("Product"),
            text("Title"),
            text("SheetPath"),
            block,
            text("Software"),
            text("Topic"),
            text("Size"),
            comments,
            sections,
        )
    except ValueError as exc:
        return [{"issue": "frame does not fit", "detail": str(exc)}]

    def close(a, b):
        return type(a) in (int, float) and abs(a - b) < 1e-5

    findings = []
    sheet = project.profile["sheets"][page.document.uuid]
    name = sheet["title"]
    parent = project.profile["schematics"][sheet["schematic_uuid"]]["name"]
    identity = {
        "Sheet": page_number(style.language, index, count),
        "SheetPath": f"/{parent}/{name}",
        "File": Path(page.document.atoms[0].path).name,
    }
    for key, value in identity.items():
        if text(key) != value:
            findings.append(
                {"issue": "sheet identity", "field": key, "expected": value}
            )
    expected_visible = set()
    for key, value, _, x, y, align, visible in fields:
        if not visible:
            continue
        expected_visible.add(key)
        attr = attrs.get(key, {})
        if key.endswith(("Label", "Empty", "Separator")) and text(key) != value:
            findings.append({"issue": "frame caption", "field": key, "expected": value})
        if not (
            attr.get("valueVisible")
            and close(attr.get("x"), x)
            and close(attr.get("y"), y)
            and attr.get("align") == align
        ):
            findings.append({"issue": "frame field placement", "field": key})
    for key, attr in attrs.items():
        if attr.get("valueVisible") and key not in expected_visible:
            findings.append({"issue": "unexpected frame field", "field": key})
    top = frame.record.body["y"]

    def stroke(body, color, weight):
        return (
            close(body.get("strokeWidth"), weight)
            and str(body.get("strokeColor")).lower() == color.lower()
        )

    # Native IDs and segment direction can change during a round trip.
    def segment(a, b, color, weight):
        return (
            tuple(
                sorted((tuple(round(v, 5) for v in a), tuple(round(v, 5) for v in b)))
            ),
            str(color).lower(),
            round(weight, 5),
        )

    lines = Counter()
    for row in frame.symbol.of("POLY"):
        body = row.body
        for a, b in itertools.pairwise(body.get("points", [])):
            lines[
                segment(
                    (a["x"], a["y"]),
                    (b["x"], b["y"]),
                    body.get("strokeColor"),
                    body.get("strokeWidth") or 0,
                )
            ] += 1
    for key, x1, y1, x2, y2, color, weight in rules:
        line = segment((x1, y1 - top), (x2, y2 - top), color, weight)
        if lines[line]:
            lines[line] -= 1
        else:
            findings.append({"issue": "frame rule", "rule": key})
    if lines.total():
        findings.append({"issue": "unexpected frame rules", "count": lines.total()})
    rects = [r.body for r in frame.symbol.of("RECT")]
    if not any(
        stroke(rect, *border)
        and all(
            close(rect.get(key), v)
            for key, v in (
                ("dotX1", 0),
                ("dotY1", 0),
                ("dotX2", width),
                ("dotY2", -height),
            )
        )
        for rect in rects
    ):
        findings.append({"issue": "frame border"})
    images = [r.body for r in frame.symbol.of("OBJ")]
    logo = next(
        (
            obj
            for obj in images
            if mark
            and embedded_content(project, obj.get("content")) == style.brand.content
        ),
        None,
    )
    if mark and images and not logo:
        findings.append({"issue": "brand artwork"})
    if logo is None:
        logo = next(iter(images), None)
    if bool(mark) != bool(logo) or (
        mark
        and not all(
            close(logo.get(key), v)
            for key, v in zip(
                ("startX", "startY", "width", "height"),
                (mark[0], mark[1] - top, *mark[2:]),
                strict=True,
            )
        )
    ):
        findings.append({"issue": "brand placement"})
    return findings


def check_sheets(path, manifest, *, roles=None, preview=None):
    return _check_sheets(load_profile(path), Project.read(manifest), roles, preview)


def _check_sheets(profile, project, roles, preview, selection=None):
    schematic = Schematic(project)
    metadata = project.manifest_data.get(SDK_METADATA_KEY)
    metadata = metadata if isinstance(metadata, dict) else {}
    policy = None
    layout_error = None
    if any(_profile_frame(page) for page in schematic.pages.values()):
        try:
            policy = _resolve_style(profile, metadata.get("schematicLanguage"))
        except ValueError as exc:
            # Review-only profiles can still describe individual text roles.
            if not profile.data["files"].get("schematic"):
                raise
            layout_error = str(exc)
    schema, styles = _styles(profile, policy)
    prefix = (
        policy.labels["caution"]
        if policy
        else captions(schema.get("language", "en"), schema.get("translations", {}))[
            "caution"
        ]
    )
    mapping = {}
    if roles:
        roles = Path(roles)
        inputs = Inputs(roles.parent)
        mapping = inputs.json(roles.name)
        mapping_digest = inputs.finish()
    if any(not isinstance(r, str) or r not in ROLES for r in mapping.values()):
        raise ValueError("Invalid role assignment")
    unused = set(mapping)
    pages = []
    files = {}
    counter = schema.get("sections", {}).get("start", 1)
    order = {
        uid: info.get("zIndex") or 0 for uid, info in project.profile["sheets"].items()
    }
    for index, page in enumerate(
        sorted(schematic.pages.values(), key=lambda p: order[p.document.uuid]), 1
    ):
        items = []
        titles = []
        changes = {}
        doc = page.document
        rows = [(row, None, row.body.get("value")) for row in doc.of("TEXT")]
        generated = list(
            _generated_labels(
                project,
                page,
                net_labels=policy.layout["labels"]["net"]["enabled"]
                if policy
                else None,
                caution=prefix,
            )
        )
        known = {row.key for row, _, _ in generated}
        rows.extend(
            (row, role, row.body.get("value"))
            for attrs in page.attrs.values()
            for name, role in (("Designator", "reference"), ("Value", "value"))
            if (row := attrs.get(name))
            and row.body.get("valueVisible")
            and row.key not in known
        )
        rows.extend(generated)
        for row, inferred, text in rows:
            body = row.body
            if not text:
                continue
            key = f"{doc.uuid}:{row.key[2]}"
            unused.discard(key)
            role = mapping.get(key, inferred)
            if inferred and inferred != role:
                raise ValueError(f"Cannot relabel {key}")
            source = row.location()
            risks = []
            item = {
                "source": source,
                "role": role,
                "text": text,
                "risks": risks,
                "action": "review",
                "confidence": "explicit"
                if key in mapping
                else "native"
                if inferred
                else "ambiguous",
                "position": [body.get("x"), body.get("y")],
            }
            items.append(item)
            if role == "sectionTitle" and all(
                type(v) in (int, float) for v in item["position"]
            ):
                x, y = _page_point(body)
                titles.append(((y, x), item))
            if not role or role not in styles:
                risks.append("ambiguous text" if not role else "unsupported style")
                continue
            item.update(styles[role])
            expected = item["expected"]
            if policy and role in policy.layout["labels"]:
                align = policy.layout["labels"][role]["align"]
                if align != "native":
                    expected = item["expected"] = expected | {"align": align}
            item["observed"] = {k: body.get(k) for k in expected}
            owner = page.components.get(body.get("parentId"))
            if body.get("locked") or owner and owner.record.body.get("locked"):
                risks.append("locked")
            if body.get("fontFamily") not in (None, "", "default", "sans-serif"):
                risks.append("font substitution")
            if role == "caution" and not is_caution(text, prefix):
                risks.append("grayscale caution needs text")
            if expected["fontSize"] < schema.get("minimumNativeFontSize", 0):
                risks.append("below minimum size")
            if any(type(x) not in (float, int) for x in item["position"]):
                risks.append("missing position")
            if not risks:
                delta = {
                    k: v
                    for k, v in expected.items()
                    if body.get(k) != v or type(body.get(k)) != type(v)
                }
                item["action"] = "preview" if delta else "match"
                if delta and (
                    selection is None or (page.path, row.key[2]) in selection
                ):
                    changes[row.path, row.line] = delta
        after = draw_page(page, project=project, styles=changes)
        junctions, nc = _marks(page, after.layout["pins"])
        findings = _geometry(page, after.layout, items, schema, junctions)
        if policy:
            findings.extend(
                _frame_findings(project, page, policy, index, len(schematic.pages))
            )
        elif layout_error:
            findings.append(
                {"issue": "unverified generated frame", "detail": layout_error}
            )
        elif "schematic-layout" in profile.data["files"]:
            findings.append({"issue": "unverified generated frame"})
        for _, title in sorted(titles, key=lambda row: row[0]):
            number = str(counter).zfill(
                schema.get("sections", {}).get("minimumDigits", 1)
            )
            if not re.match(re.escape(number) + r"(?!\d)", str(title["text"])):
                findings.append(
                    {
                        "issue": "section reading order",
                        "expected": number,
                        "source": title["source"],
                    }
                )
            counter += 1
        hierarchy = [
            styles[k]["expected"]["fontSize"]
            for k in ("product", "sheetTitle", "sectionTitle", "note")
            if k in styles
        ]
        if any(a <= b for a, b in itertools.pairwise(hierarchy)):
            findings.append({"issue": "title hierarchy"})
        result = {
            "instance": page.path,
            "document": doc.uuid,
            "items": items,
            "findings": findings,
            "diagnostics": after.layout["diagnostics"],
        }
        if preview:
            before = draw_page(page, project=project, styles={})
            result["previews"] = []
            for label, content in (
                ("before", _annotated(before, junctions, nc)),
                ("after", _annotated(after, junctions, nc, items)),
            ):
                for suffix, svg in (
                    ("", content),
                    (
                        "-gray",
                        re.sub(
                            r'((?:stroke|fill)=")(#[0-9a-fA-F]{6})(?=")', _gray, content
                        ),
                    ),
                ):
                    name = f"page-{index:03}-{label}{suffix}.svg"
                    result["previews"].append(name)
                    files[name] = svg
        pages.append(result)
    if unused:
        raise ValueError(f"Unknown sheet items {sorted(unused)}")
    report = {
        "status": "incomplete",
        "operation": "sheet-preview",
        "profile": profile.digest,
        "target": str(project.manifest),
        "digest": project.digest,
        "pages": pages,
        "roles": mapping_digest if roles else None,
        "unresolvedRoles": sorted(ROLES - styles.keys()),
        "nativeFidelity": "unverified",
        "warnings": profile.data["warnings"],
    }
    report["review_id"] = fingerprint([report, files])
    if roles:
        inputs.finish()
    if preview:
        files["review.json"] = json.dumps(
            report, ensure_ascii=False, indent=2, allow_nan=False
        )
        publish_files(
            preview, files, project.manifest.parent, project.digest, profile=profile
        )
    else:
        profile.verify()
        if digest(inventory(project.manifest.parent)) != project.digest:
            raise ValueError("Stale project")
    return report
