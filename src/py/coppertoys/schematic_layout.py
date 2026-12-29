"""Resolve sheet declarations into native frame fields, line segments and artwork."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import accumulate

from .profiles.layout import FIELDS
from .schematic_language import is_caution


def _text_width(text, size):
    return size * sum(1 if ord(c) > 127 else 0.64 for c in text)


def _ink(rule, roles):
    color = rule["color"]
    return color if color.startswith("#") else roles[color]["color"]


def _anchor(left, right, align, snap):
    return {"left": left, "right": right, "center": snap((left + right) / 2)}[align]


def _band(policy, left, right, snap):
    unused = (right - left) * (1 - policy["widthPercent"] / 100)
    start = left + _anchor(0, snap(unused), policy["align"], snap)
    return start, start + right - left - snap(unused)


@dataclass(frozen=True)
class _Cell:
    name: str | None
    col: int
    end: int
    row: float
    stop: float


def _grid(table, visible):
    """Repeated names form rectangular spans, validated by the profile reader."""
    rows = table["rows"]
    points = {}
    for i, row in enumerate(rows):
        for j, name in enumerate(row):
            if name is not None:
                points.setdefault(name, []).append((i, j))
    cells = [
        _Cell(name, at[0][1], at[-1][1] + 1, at[0][0], at[-1][0] + 1)
        for name, at in points.items()
    ]
    blanks = [
        _Cell(None, j, j + 1, i, i + 1)
        for i, row in enumerate(rows)
        for j, name in enumerate(row)
        if name is None
    ]
    if (
        not blanks
        and table["compact"]
        and all(
            len(at) == 1
            or name == "logo"
            and len(at) == len(rows)
            and at[0][1] == at[-1][1]
            for name, at in points.items()
        )
    ):
        columns = []
        for j, weight in enumerate(table["columns"]):
            names = list(dict.fromkeys(row[j] for row in rows if row[j] in visible))
            if names:
                columns.append((weight, names))
        # Merge adjacent short stacks when optional fields are absent.
        for i in range(len(columns) - 1, 0, -1):
            a, b = columns[i - 1], columns[i]
            if len(a[1]) + len(b[1]) <= len(rows) and "logo" not in a[1] + b[1]:
                columns[i - 1 : i + 1] = [(a[0], a[1] + b[1])]
        if columns:
            yield from _stacks(columns, len(rows))
            return
    yield cells + blanks, table["columns"], len(rows)


def _stacks(columns, minimum):
    """Try progressively narrower layouts without splitting a caption from its value."""
    while True:
        height = max(minimum, max(len(names) for _, names in columns))
        cells = [
            _Cell(
                name, j, j + 1, i * height / len(names), (i + 1) * height / len(names)
            )
            for j, (_, names) in enumerate(columns)
            for i, name in enumerate(names)
        ]
        yield cells, [weight for weight, _ in columns], height
        index = next(
            (
                i
                for i in reversed(range(1, len(columns)))
                if "logo" not in columns[i - 1][1] + columns[i][1]
            ),
            None,
        )
        if index is None:
            return
        a, b = columns[index - 1 : index + 1]
        columns[index - 1 : index + 1] = [(a[0], a[1] + b[1])]


def _widths(cells, weights, available, measure, snap):
    widths = [0] * len(weights)
    for cell in sorted(cells, key=lambda c: c.end - c.col):
        deficit = measure(cell) - sum(widths[cell.col : cell.end])
        if deficit > 0:
            widths[cell.end - 1] += deficit
    spare = available - sum(widths)
    if spare < -1e-6:
        return None
    total = sum(weights)
    if total:
        for j, weight in enumerate(weights):
            widths[j] -= snap(-spare * weight / total)
    last = max((j for j, w in enumerate(weights) if w), default=len(widths) - 1)
    widths[last] += available - sum(widths)
    return widths


def _footer_table(style, values, moved, left, right, outer, snap):
    table, roles, brand = style.layout["footer"], style.roles, style.brand
    left, right = _band(table, left, right, snap)
    size = max(
        roles[k]["fontSize"] for k in ("note", "detail", "brand", *moved.values())
    )
    pad = snap(size * table["paddingEm"])
    row_height = 2 * snap(size * table["rowHeightEm"] / 2)
    logo = table["logo"]
    logo_pad = snap(size * logo["paddingEm"])
    visible = {
        name for name, (_, value) in values.items() if value or name == "drawnBy"
    }
    if brand:
        visible.add("logo")

    def extent(text, role):
        return snap(_text_width(text, roles[role]["fontSize"]))

    def role(name):
        return moved.get(name, "brand" if name == "company" else "note")

    for cells, weights, rows in _grid(table, visible):
        captions = [0] * len(weights)
        for cell in cells:
            if cell.name in visible and cell.name != "logo":
                caption = values[cell.name][0]
                if caption:
                    captions[cell.col] = max(
                        captions[cell.col], extent(caption, "detail") + pad
                    )

        position = next((c for c in cells if c.name == "logo"), None)
        mark_width = 0
        if brand and position:
            room = (position.stop - position.row) * row_height - 2 * min(
                logo_pad, row_height / 4
            )
            mark_width = min(
                logo["maxWidthMm"] / 0.254,
                (right - left) * logo["maxWidthPercent"] / 100,
                min(room, logo["maxHeightMm"] / 0.254) * brand.ratio,
            )

        def measure(cell, mark_width=mark_width, captions=captions):
            if cell.name not in visible:
                return 2 * pad
            if cell.name == "logo":
                return snap(mark_width + 2 * logo_pad)
            caption, value = values[cell.name]
            return (
                (captions[cell.col] if caption else 0)
                + extent(value or "—", role(cell.name))
                + 2 * pad
            )

        widths = _widths(cells, weights, right - left, measure, snap)
        if widths is not None:
            break
    else:
        raise ValueError("Title block does not fit the selected paper")
    bottom = outer if table["edge"] == "bottom" else outer - rows * row_height
    top = bottom + rows * row_height
    xs = list(accumulate(widths, initial=left))
    fields, rules = [], []
    mark = None

    def rule(key, x1, y1, x2, y2):
        rules.append((key, x1, y1, x2, y2, table["rule"]))

    rule("footer", left, top, right, top)
    rule("footer-bottom", left, bottom, right, bottom)
    rule("footer-right", right, bottom, right, top)
    # Draw each boundary once, omitting segments crossed by a merged cell.
    for j, x in enumerate(xs[:-1]):
        gaps = sorted((c.row, c.stop) for c in cells if c.col < j < c.end)
        start = 0
        for n, (a, b) in enumerate([*gaps, (rows, rows)]):
            if a > start:
                key = (
                    "footer-brand"
                    if position and position.col == j
                    else f"footer-col-{j}"
                )
                rule(
                    key if n == 0 else f"{key}-{n}",
                    x,
                    top - a * row_height,
                    x,
                    top - start * row_height,
                )
            start = b
        cuts = {c.row for c in cells if c.col <= j < c.end and c.row > 0}
        cuts.update(c.stop for c in cells if c.col <= j < c.end and c.stop < rows)
        for n, r in enumerate(sorted(cuts), 1):
            y = top - r * row_height
            rule(f"footer-row-{j}-{n}", x, y, xs[j + 1], y)
    for cell in cells:
        name = cell.name
        if name not in visible:
            continue
        x, end = xs[cell.col], xs[cell.end]
        mid = top - (cell.row + cell.stop) * row_height / 2
        align = table["fieldAlign"].get(name, "center" if name == "logo" else "left")
        if name == "logo":
            height = mark_width / brand.ratio
            start = {
                "left": x + logo_pad,
                "right": end - logo_pad - mark_width,
                "center": (x + end - mark_width) / 2,
            }[align]
            mark = (start, mid + height / 2, mark_width, height)
            continue
        caption, value = values[name]
        key = FIELDS[name]
        y = top - snap(top - mid)
        if caption:
            fields.append((key + "Label", caption, "detail", x + pad, y, "LEFT_MIDDLE"))
            x += captions[cell.col]
        anchor = _anchor(x + pad, end - pad, align, snap)
        fields.append(
            (
                key if value else key + "Empty",
                value or "—",
                role(name),
                anchor,
                y,
                align.upper() + "_MIDDLE",
            )
        )
    return top if table["edge"] == "bottom" else bottom, fields, rules, mark


def frame_layout(
    style,
    width,
    height,
    product_name,
    name,
    path,
    block,
    software,
    topic,
    page_size,
    comments,
    sections,
):
    """Keep all placement in sheet coordinates until the native symbol is serialized."""
    grid = style.new_sheet["preferredGridMm"] / 0.254

    def snap(distance):
        return math.ceil(distance / grid - 1e-10) * grid

    roles, labels, layout = style.roles, style.labels, style.layout
    header, body = layout["header"], layout["sections"]
    inset = snap(style.new_sheet["contentMarginMm"] / 0.254)
    right = -snap(inset - width)
    top = -snap(-height) - inset
    product, sheet, folio, section = (
        roles[k]["fontSize"] for k in ("product", "sheetTitle", "folio", "sectionTitle")
    )
    size = max(product, sheet, folio)
    values = {
        "sheetPath": (labels["sheet"], path),
        "file": (labels["file"], f"{name}.esch2"),
        "software": ("", software),
        "documentNumber": (labels["document"], block["documentNumber"]),
        "date": (labels["date"], block["date"]),
        "company": ("", block["company"]),
        **{k: (labels[k], block[k]) for k in ("drawnBy", "checkedBy", "approvedBy")},
    }
    assigned = {key for row in layout["footer"]["rows"] for key in row}
    distinct = (
        name != product_name
        and "product" not in assigned
        and "product" not in header["hidden"]
    )
    header_fields = (
        ("product", "Product", product_name, "product", distinct),
        ("title", "Title", name, "sheetTitle" if distinct else "product", True),
        ("topic", "Topic", topic, "detail", True),
        ("page", "Sheet", "01  OF  01", "folio", True),
        ("pageSeparator", "PageSeparator", "/", "folio", True),
        (
            "revisionSeparator",
            "RevisionSeparator",
            "·",
            "folio",
            bool(block["revision"]),
        ),
        ("size", "Size", page_size, "folio", True),
        ("revision", "Rev", block["revision"], "folio", True),
    )
    moved = {}
    for slot, key, value, role, _ in header_fields:
        if slot in assigned:
            values[slot] = ("", value)
            moved[slot] = role
    at_top = header["edge"] == "top"
    foot, entries, rules, mark = _footer_table(
        style, values, moved, inset, right, inset if at_top else top, snap
    )
    row = (
        top - snap(size * header["insetEm"])
        if at_top
        else inset + snap(size * header["insetEm"])
    )
    line = row + (-1 if at_top else 1) * snap(size * header["ruleGapEm"])
    left, end = _band(header, inset, right, snap)
    rules.insert(0, ("header", left, line, end, line, header["rule"]))
    fields = []

    def field(key, value, role, x, y, align, visible=True):
        fields.append((key, value, role, x, y, align, bool(value) and visible))

    absent = set(header["hidden"]) | moved.keys()
    if "size" in absent or "revision" in absent:
        absent.add("revisionSeparator")
    if "size" in absent or "page" in absent:
        absent.add("pageSeparator")
    for slot, key, value, role, visible in header_fields:
        if slot in moved:
            continue
        if slot in absent:
            visible = False
        spec = header["fields"][slot]
        align = spec["align"]
        anchor = _anchor(left, end, align, snap)
        if align == "center" and header["widthPercent"] == 100:
            anchor = snap(width / 2)
        offset = spec["offsetEm"] * (folio if role == "folio" else product)
        if (
            slot == "title"
            and align == header["fields"]["product"]["align"]
            and align != "center"
        ):
            offset = (
                max(
                    offset,
                    header["fields"]["product"]["offsetEm"] * product
                    + _text_width(product_name, product)
                    + product * header["productGapEm"],
                )
                if distinct
                else 0
            )
        x = anchor + (-1 if align == "right" else 1) * snap(offset)
        if visible and not left <= x <= end:
            raise ValueError(f"Header field {slot} does not fit the selected paper")
        field(key, value, role, x, row, align.upper() + "_MIDDLE", visible)

    for entry in entries:
        field(*entry)
    # Omitted table fields remain queryable in the saved title block.
    placed = {entry[0] for entry in entries}
    for key, (_, value) in values.items():
        if FIELDS[key] not in placed and (value or key in moved or key == "drawnBy"):
            field(FIELDS[key], value, "note", inset, foot, "LEFT_MIDDLE", False)

    line_height = snap(
        max(roles[k]["fontSize"] for k in ("brand", "detail", "note"))
        * layout["comments"]["lineHeightEm"]
    )
    start, stop = (line, foot) if at_top else (foot, line)
    first = start - snap(section * body["topGapEm"])
    bottom = stop + len(comments) * line_height

    def aligned(key, text, role, lo, hi, y, align):
        field(
            key, text, role, _anchor(lo, hi, align, snap), y, align.upper() + "_MIDDLE"
        )

    def note_role(text):
        return "caution" if is_caution(text, labels["caution"]) else "note"

    for n, (i, value) in enumerate(comments.items()):
        aligned(
            f"Comment{i}",
            value,
            note_role(value),
            inset,
            right,
            bottom - n * line_height,
            layout["comments"]["align"],
        )

    cols = body["columns"]
    rows = max(1, math.ceil(len(sections) / cols))
    if rows > body["maxRows"]:
        limit = cols * body["maxRows"]
        raise ValueError(f"Expected up to {'four' if limit == 4 else limit} sections")
    gap = snap(style.new_sheet["columnGapMm"] / 0.254)
    span = right - inset + gap
    step = (first - bottom) / rows
    rule_gap = snap(section * body["ruleGapEm"])
    note_gap = snap(line_height * body["noteLines"])
    if right - inset < 4 * max(product, sheet) or step <= max(
        section * 3, rule_gap + note_gap + section
    ):
        raise ValueError("Schematic layout does not fit the selected paper")
    for i, (heading, detail, *notes) in enumerate(sections):
        r, c = divmod(i, cols)
        lo = inset + snap(c * span / cols)
        hi = (
            right
            if body["spanLast"] and i == len(sections) - 1
            else inset + snap((c + 1) * span / cols) - gap
        )
        if cols == 2 and c == 1:
            lo = snap(width / 2) + snap(gap / 2)
        if hi <= lo:
            raise ValueError("Sections do not fit the selected paper")
        y = snap(first - r * step)
        aligned(
            f"Section{i + 1}",
            "00   " + heading,
            "sectionTitle",
            lo,
            hi,
            y,
            body["headingAlign"],
        )
        aligned(f"Detail{i + 1}", detail, "detail", lo, hi, y, body["detailAlign"])
        if notes:
            aligned(
                f"Caption{i + 1}",
                notes[0],
                note_role(notes[0]),
                lo,
                hi,
                snap(first - (r + 1) * step) + note_gap,
                body["noteAlign"],
            )
        rules.append(
            (f"divider{i + 1}", lo, y - rule_gap, hi, y - rule_gap, body["rule"])
        )
    strokes = [
        (key, x1, y1, x2, y2, _ink(rule, roles), rule["width"])
        for key, x1, y1, x2, y2, rule in rules
        if rule["width"]
    ]
    border = layout["border"]
    return fields, strokes, mark, (_ink(border, roles), border["width"])
