"""Validated schematic layout declarations shared by lint, creation and review."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

LAYOUT = "easyeda/schematic-layout.json"
DEFAULT = Path(__file__).with_name("default")
HEADER = {
    "product": "Product",
    "title": "Title",
    "topic": "Topic",
    "revision": "Rev",
    "size": "Size",
    "page": "Sheet",
}
FIELDS = {
    **HEADER,
    "sheetPath": "SheetPath",
    "file": "File",
    "software": "Software",
    "documentNumber": "DocumentNumber",
    "date": "Date",
    "company": "Comp",
    "drawnBy": "DrawnBy",
    "checkedBy": "CheckedBy",
    "approvedBy": "ApprovedBy",
    "logo": "logo",
}
ALIGN = ("left", "center", "right")
NATIVE_ALIGN = {
    f"{x}_{y}" for x in ("LEFT", "CENTER", "RIGHT") for y in ("TOP", "MIDDLE", "BOTTOM")
}


def _number(value, low, high):
    return type(value) in (int, float) and low <= value <= high and math.isfinite(value)


def _merge(base, patch, path):
    if not isinstance(patch, dict):
        raise TypeError(f"Expected an object at {path}")
    for key, value in patch.items():
        where = f"{path}.{key}"
        if key not in base:
            raise ValueError(f"Unknown layout property {where}")
        default = base[key]
        if isinstance(default, dict) and key != "fieldAlign":
            _merge(default, value, where)
        else:
            if type(default) in (int, float):
                if not _number(value, -10000, 10000):
                    raise ValueError(f"Expected a finite number at {where}")
            elif not isinstance(value, type(default)):
                raise ValueError(f"Invalid type at {where}")
            base[key] = value


def validate_labels(labels):
    """Also validate settings restored from an untrusted project manifest."""
    if not isinstance(labels, dict) or set(labels) != {"reference", "value", "net"}:
        raise ValueError("Expected reference, value and net label settings")
    for name, policy in labels.items():
        keys = {"align", "dxMm", "dyMm"}
        if name == "net":
            keys.add("enabled")
        if (
            not isinstance(policy, dict)
            or set(policy) != keys
            or not isinstance(policy["align"], str)
            or policy["align"] not in NATIVE_ALIGN | {"native"}
            or not all(_number(policy[k], -100, 100) for k in ("dxMm", "dyMm"))
            or (name == "net" and type(policy["enabled"]) is not bool)
        ):
            raise ValueError(f"Invalid labels.{name}")


def _table(footer):
    rows, columns = footer["rows"], footer["columns"]
    if not (
        1 <= len(rows) <= 12
        and 1 <= len(columns) <= 12
        and all(_number(v, 0, 1000) for v in columns)
        and sum(columns) > 0
    ):
        raise ValueError(
            "Expected 1–12 footer rows and columns with positive total weight"
        )
    cells = {}
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(columns):
            raise ValueError("Every footer row must match the column count")
        for j, key in enumerate(row):
            if key is None:
                continue
            if not isinstance(key, str) or key not in FIELDS:
                raise ValueError(f"Unknown footer field {key}")
            cells.setdefault(key, []).append((i, j))
    if not cells:
        raise ValueError("Empty footer table")
    for key, points in cells.items():
        ys, xs = zip(*points, strict=True)
        if (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1) != len(points):
            raise ValueError(f"Non-rectangular merge for {key}")
    if any(k not in cells or v not in ALIGN for k, v in footer["fieldAlign"].items()):
        raise ValueError("Invalid footer.fieldAlign")


def resolve_layout(override=None):
    """Use a fresh template per draft. Lists replace complete arrays."""
    from .document import ROLES

    layout = json.loads((DEFAULT / LAYOUT).read_bytes())
    if override is not None:
        if not isinstance(override, dict) or override.get("format") != layout["format"]:
            raise ValueError(f"Expected {layout['format']}")
        _merge(layout, override, "layout")
    header, footer, sections, comments = (
        layout[k] for k in ("header", "footer", "sections", "comments")
    )
    for name, band in (("header", header), ("footer", footer)):
        if (
            band["edge"] not in ("top", "bottom")
            or band["align"] not in ALIGN
            or not 0 < band["widthPercent"] <= 100
        ):
            raise ValueError(f"Invalid {name} position or width")
    if header["edge"] == footer["edge"]:
        raise ValueError("Place header and footer on opposite edges")
    for name, rule in (
        ("border", layout["border"]),
        ("header", header["rule"]),
        ("footer", footer["rule"]),
        ("sections", sections["rule"]),
    ):
        if not 0 <= rule["width"] <= 20 or (
            rule["color"] not in ROLES
            and not re.fullmatch("#[0-9A-Fa-f]{6}", rule["color"])
        ):
            raise ValueError(f"Invalid {name} rule")
    if any(
        not isinstance(k, str) or k not in header["fields"] for k in header["hidden"]
    ):
        raise ValueError("Invalid hidden header field")
    if any(v["align"] not in ALIGN for v in header["fields"].values()):
        raise ValueError("Invalid header alignment")
    if any(header[k] < 0 for k in ("insetEm", "ruleGapEm", "productGapEm")):
        raise ValueError("Invalid header spacing")
    if not (
        footer["paddingEm"] >= 0
        and footer["rowHeightEm"] >= 1.2
        and 0 < footer["logo"]["maxWidthPercent"] <= 100
        and footer["logo"]["maxWidthMm"] > 0
        and footer["logo"]["maxHeightMm"] > 0
        and footer["logo"]["paddingEm"] >= 0
    ):
        raise ValueError("Invalid footer dimensions")
    if layout["border"]["width"] == 0:
        raise ValueError("The page border needs a positive width")
    _table(footer)
    if not all(
        type(sections[k]) is int and 1 <= sections[k] <= 4
        for k in ("columns", "maxRows")
    ):
        raise ValueError("Expected 1–4 section columns and rows")
    if (
        any(
            sections[k] not in ALIGN
            for k in ("headingAlign", "detailAlign", "noteAlign")
        )
        or sections["headingAlign"] == sections["detailAlign"]
        or min(sections["topGapEm"], sections["ruleGapEm"], sections["noteLines"]) < 0
    ):
        raise ValueError("Invalid section alignment or spacing")
    if comments["align"] not in ALIGN or comments["lineHeightEm"] < 1.2:
        raise ValueError("Invalid comments alignment or spacing")
    validate_labels(layout["labels"])
    return layout
