"""Source-addressed, detached schematic style checks."""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter
from html import escape
from pathlib import Path

from ..drawing import _Pose, draw_page
from ..eprj3 import Project, digest, inventory
from ..schematic import Schematic, SymbolKind, attributes
from ..schematic_graph import _xy
from .board import publish_files
from .document import ROLES, load_profile
from .references import Inputs, fingerprint


def _styles(profile):
    data = profile.data
    schema = data["files"].get("schematic")
    if not schema:
        raise ValueError("Select a profile with schematic.json")
    styles = {}
    for role, entry in schema["roles"].items():
        name = entry["component"]
        component = data["tokens"]["components"][name]
        weight = component.get("typography", {}).get("fontWeight")
        size = entry["nativeFontSize"]
        color = component.get("textColor")
        token = f"components.{name}"
        raw = data["raw"]["components"][name]
        if (
            weight not in (400, 700)
            or type(size) is not int
            or not 1 <= size <= 255
            or not re.fullmatch("#[0-9A-Fa-f]{6}", str(color))
        ):
            continue
        styles[role] = {
            "expected": {"fontSize": size, "fontWeight": weight == 700, "color": color},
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


def _sheet_segments(document):
    for row in document.of("POLY"):
        body = row.body
        sign = 1 if body.get("yAxisDirection") == "up" else -1
        points = [_Pose().point(p["x"], sign * p["y"]) for p in body.get("points", [])]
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
    dividers = list(_sheet_segments(page.document))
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


def check_sheets(path, manifest, *, roles=None, preview=None):
    return _check_sheets(load_profile(path), Project.read(manifest), roles, preview)


def _check_sheets(profile, project, roles, preview, selection=None):
    schematic = Schematic(project)
    schema, styles = _styles(profile)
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
    order = {uid: i for i, uid in enumerate(project.profile["sheets"])}
    for index, page in enumerate(
        sorted(schematic.pages.values(), key=lambda p: order[p.document.uuid]), 1
    ):
        items = []
        titles = []
        changes = {}
        doc = page.document
        rows = doc.of("TEXT") + [
            a
            for attrs in page.attrs.values()
            for a in attrs.values()
            if a.body.get("key") in ("Designator", "Value")
            and a.body.get("valueVisible")
        ]
        for row in rows:
            body = row.body
            if not body.get("value"):
                continue
            key = f"{doc.uuid}:{row.key[2]}"
            unused.discard(key)
            inferred = {"Designator": "reference", "Value": "value"}.get(
                body.get("key")
            )
            role = mapping.get(key, inferred)
            if inferred and inferred != role:
                raise ValueError(f"Cannot relabel {key}")
            source = row.location()
            risks = []
            item = {
                "source": source,
                "role": role,
                "text": body["value"],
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
            item["observed"] = {k: body.get(k) for k in expected}
            owner = page.components.get(body.get("parentId"))
            if body.get("locked") or owner and owner.record.body.get("locked"):
                risks.append("locked")
            if body.get("fontFamily") not in (None, "", "default", "sans-serif"):
                risks.append("font substitution")
            if role == "caution" and not str(body["value"]).upper().startswith(
                "CAUTION"
            ):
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
        for _, title in sorted(titles, key=lambda row: row[0]):
            prefix = str(counter).zfill(
                schema.get("sections", {}).get("minimumDigits", 1)
            )
            if not re.match(re.escape(prefix) + r"(?!\d)", str(title["text"])):
                findings.append(
                    {
                        "issue": "section reading order",
                        "expected": prefix,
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
