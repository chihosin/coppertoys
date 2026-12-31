"""Read-only block placement in Y-up schematic units, using resolved terminal geometry."""

from __future__ import annotations

import math
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from html import escape

from ._assessment import digest
from .pcb_graphics import BoundingBox
from .schematic_layout import _text_width

_DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "top": (0, 1), "bottom": (0, -1)}
_LINES = {"lead", "stub", "direct"}
_FONT = 7
_GAP = 16


def _shift(box, x, y):
    a, b, c, d = box
    return [a + x, b + y, c + x, d + y]


@dataclass
class _Tile:
    items: list[dict]
    offsets: dict[str, tuple[float, float]]

    def box(self):
        result = BoundingBox()
        for item in self.items:
            result.merge(BoundingBox(*item["bounds"]))
        return result

    def add(self, other, dx, dy):
        for item in other.items:
            self.items.append({**item, "bounds": _shift(item["bounds"], dx, dy)})
        for ref, (x, y) in other.offsets.items():
            self.offsets[ref] = (x + dx, y + dy)


def _pack(tiles):
    boxes = [tile.box() for tile in tiles]
    width = math.sqrt(2 * sum((b.width + _GAP) * (b.height + _GAP) for b in boxes))
    result = _Tile([], {})
    rows = []
    x = 0
    for tile, box in zip(tiles, boxes):
        if not rows or x + box.width / 2 > width:
            rows.append([])
            x = 0
        rows[-1].append((tile, box, x))
        x += box.width + _GAP
    y = 0
    for row in rows:
        height = max(b.height for _, b, _ in row)
        for tile, box, x in row:
            result.add(tile, x - box.min_x, y - height / 2 - box.center[1])
        y -= height + _GAP
    return result


def _segment(kind, pin, x, y, u, v):
    return dict(pin, kind=kind, bounds=[min(x, u), min(y, v), max(x, u), max(y, v)])


def _label(kind, text, x, y, vertical=False, **data):
    size = 11 if kind == "heading" else _FONT
    w, h = _text_width(text, size) / 2 + 3, size / 2 + 1
    if kind in ("ground", "supply"):
        w += 6
    if vertical:
        w, h = h, w
    return dict(
        data,
        kind=kind,
        text=text,
        size=size,
        vertical=vertical,
        bounds=[x - w, y - h, x + w, y + h],
    )


def _pin_text(number, pin):
    name = pin.get("name")
    return f"{number} {name}" if name and name not in (number, "~") else number


def _finite(values, count):
    return (
        isinstance(values, (tuple, list))
        and len(values) == count
        and all(type(n) in (int, float) and math.isfinite(n) for n in values)
    )


def _part(part, roles, unresolved):
    ref, bounds = part["ref"], part.get("bounds")
    tile = _Tile([], {ref: (0, 0)})
    if bounds is None:
        unresolved.append({"ref": ref, "reason": "missing symbol bounds"})
    else:
        if not _finite(bounds, 4) or bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
            raise ValueError(f"Invalid symbol bounds for {ref}")
        tile.items.append({"kind": "body", "ref": ref, "bounds": bounds})

    terminals = defaultdict(list)
    for number, pin in sorted(part["pins"].items()):
        terminal = {"ref": ref, "number": number}
        side = pin.get("side")
        x, y = pin.get("x"), pin.get("y")
        if side not in _DIRECTIONS or not _finite([x, y], 2):
            unresolved.append(dict(terminal, reason="missing pin geometry"))
            continue
        name = f"{ref}.{number}"
        for other in terminals[x, y]:
            unresolved.append({"code": "STUB_COLLISION", "pins": [other, name]})
        terminals[x, y].append(name)
        dx, dy = _DIRECTIONS[side]
        if bounds:
            a, b, c, d = bounds
            u = a if dx < 0 else c if dx else x
            v = b if dy < 0 else d if dy else y
            if not (a <= u <= c and b <= v <= d and (x - u) * dx + (y - v) * dy >= 0):
                unresolved.append(
                    dict(terminal, reason="pin does not face out of symbol")
                )
            elif (u, v) != (x, y):
                tile.items.append(_segment("lead", terminal, u, v, x, y))
        state, net = pin.get("state"), pin.get("net")
        if state == "connected" and isinstance(net, str) and net.strip():
            kind = roles.get(net, "signal")
            if kind == "signal":
                kind = "port"
            terminal["net"] = net
            u, v = x + dx * _GAP, y + dy * _GAP
            tile.items.append(_segment("stub", terminal, x, y, u, v))
            x, y = u, v
            text = net
        elif state in ("nc", "mechanical") and not net:
            kind, text = state, state.upper()
            x, y = x + dx * 2, y + dy * 2
        else:
            kind, text = "unverified", "?"
            unresolved.append(dict(terminal, reason="unverified terminal"))
        label = _label(
            kind, f"{_pin_text(number, pin)} · {text}", 0, 0, bool(dy), **terminal
        )
        box = BoundingBox(*label["bounds"])
        label["bounds"] = _shift(
            label["bounds"], x + dx * box.width / 2, y + dy * box.height / 2
        )
        tile.items.append(label)

    box = tile.box()
    caption = " ".join(filter(None, (ref, part.get("value"))))
    if bounds:
        body = BoundingBox(*bounds)
        x, y = body.center
        width = _text_width(caption, _FONT) + 6
        if body.width < width + 2 or body.height < _FONT + 4:
            if any(pin.get("side") == "top" for pin in part["pins"].values()):
                x = box.max_x + width / 2 + 4
            else:
                y = box.max_y + 10
    else:
        x, y = (box.center[0], box.max_y + 10) if box.is_valid() else (0, 0)
    tile.items.append(_label("reference", caption, x, y, ref=ref))
    return tile


def _contact(a, b):
    for wire, target in ((a, b), (b, a)):
        if (
            wire["kind"] == "reference"
            and target["kind"] == "body"
            and wire["ref"] == target["ref"]
        ):
            return True
        if wire["kind"] not in _LINES:
            continue
        w, t = wire["bounds"], target["bounds"]
        axis = int(w[0] == w[2])
        if not (
            math.isclose(w[axis], t[axis + 2], abs_tol=1e-8, rel_tol=0)
            or math.isclose(w[axis + 2], t[axis], abs_tol=1e-8, rel_tol=0)
        ):
            continue
        endpoints = [[wire["ref"], wire["number"]], wire.get("to")]
        if target["kind"] == "body" and any(
            e and e[0] == target["ref"] for e in endpoints
        ):
            return True
        if (
            target["kind"] not in ("stub", "direct")
            and [target.get("ref"), target.get("number")] in endpoints
        ):
            return True
    return False


def audit_blocks(plan: dict) -> list[dict]:
    """Report overlapping drawing items by index. Intentional pin contacts are allowed."""
    active = []
    collisions = []
    items = plan["items"]
    boxes = []
    for item in items:
        box = BoundingBox(*item["bounds"])
        if item["kind"] in _LINES or item["kind"] == "body":
            box = box.expand_by(0.5)
        elif item["kind"] in ("port", "supply", "ground"):
            box = box.expand_by(0.3)
        boxes.append(box)
    for i in sorted(range(len(items)), key=lambda n: boxes[n].min_x):
        item, box = items[i], boxes[i]
        active = [j for j in active if boxes[j].max_x >= box.min_x]
        for j in active:
            other = items[j]
            if (
                box.min_y <= boxes[j].max_y
                and boxes[j].min_y <= box.max_y
                and not _contact(item, other)
            ):
                collisions.append(
                    {"items": [j, i], "refs": [other.get("ref"), item.get("ref")]}
                )
        active.append(i)
    return collisions


def _join(first, second, a, b):
    """Replace two facing signal ports only if wire, label and remaining objects fit."""
    ref, number, pin = a
    other, n, peer = b
    dx, dy = _DIRECTIONS[pin["side"]]
    vertical = bool(dy)
    text = f"{_pin_text(number, pin)} · {pin['net']} · {_pin_text(n, peer)}"
    label = _label("net", text, 0, 0, vertical, ref=ref, net=pin["net"])
    length = _text_width(text, _FONT) + _GAP
    ox, oy = first.offsets[ref]
    px, py = second.offsets[other]
    x, y = pin["x"] + ox, pin["y"] + oy
    u, v = x + length * dx, y + length * dy
    label["bounds"] = _shift(
        label["bounds"], (x + u) / 2 - dy * 6, (y + v) / 2 + dx * 6
    )
    tile = _Tile([], {})
    tile.add(first, 0, 0)
    tile.add(second, u - peer["x"] - px, v - peer["y"] - py)
    tile.items = [
        i
        for i in tile.items
        if not (i["kind"] in ("port", "stub") and i.get("net") == pin["net"])
    ]
    data = {"ref": ref, "number": number, "net": pin["net"], "to": [other, n]}
    tile.items.extend([_segment("direct", data, x, y, u, v), label])
    if not audit_blocks({"items": tile.items}):
        return tile


def layout_blocks(resolved: dict, *, groups=None, net_roles=None) -> dict:
    """Pack resolved components by function. Return a detached, JSON-compatible preview."""
    binding = resolved.get("binding_sha256")
    if (
        binding is not None
        and digest({k: v for k, v in resolved.items() if k != "binding_sha256"})
        != binding
    ):
        raise ValueError("Terminal map changed after resolution")
    parts = deepcopy(resolved["components"])
    refs = {p["ref"] for p in parts}
    groups, roles = groups or {}, net_roles or {}
    if not parts or len(refs) != len(parts) or groups.keys() - refs:
        raise ValueError("Expected unique components and known group references")
    diagnostics = deepcopy(resolved.get("diagnostics", []))
    unresolved = [d for d in diagnostics if d.get("code") != "STUB_COLLISION"]
    if not diagnostics and resolved.get("status") != "verified":
        unresolved.append({"reason": "unverified terminal map"})
    by_group = defaultdict(list)
    group_of = {}
    nets = defaultdict(list)
    pad_nets = set()
    tiles = {}
    for part in parts:
        ref = part["ref"]
        if not part.get("pins"):
            unresolved.append({"ref": ref, "reason": "no symbol pins"})
        if not _finite(part["anchor"], 2):
            raise ValueError(f"Invalid anchor for {ref}")
        group = groups.get(ref, part.get("group") or "Circuit")
        if not isinstance(group, str) or not group.strip():
            raise ValueError(f"Invalid group for {ref}")
        part["group"] = group_of[ref] = group
        by_group[group].append(ref)
        pad_nets.update(
            row["net"] for row in part.get("pad_only", {}).values() if row.get("net")
        )
        for number, pin in part["pins"].items():
            if pin.get("net"):
                nets[pin["net"]].append((ref, number, pin))
        tiles[ref] = _part(part, roles, unresolved)
    if roles.keys() - nets.keys() or any(
        role not in ("signal", "ground", "supply") for role in roles.values()
    ):
        raise ValueError("Expected known nets with signal, ground or supply roles")

    if not unresolved:
        for net, pair in sorted(nets.items()):
            if (
                net in pad_nets
                or len(pair) != 2
                or roles.get(net, "signal") != "signal"
            ):
                continue
            a, b = pair
            if a[2]["side"] in ("left", "bottom"):
                a, b = b, a
            r, s = a[0], b[0]
            if tiles[r] is tiles[s] or group_of[r] != group_of[s]:
                continue
            if (a[2]["side"], b[2]["side"]) not in (
                ("right", "left"),
                ("top", "bottom"),
            ):
                continue
            joined = _join(tiles[r], tiles[s], a, b)
            if joined:
                for ref in joined.offsets:
                    tiles[ref] = joined

    blocks = []
    for name, members in by_group.items():
        tile = _pack(
            [tiles[ref] for ref in members if ref == next(iter(tiles[ref].offsets))]
        )
        title = _label("heading", name, 0, 12)
        title["bounds"] = _shift(title["bounds"], -title["bounds"][0], 0)
        tile.items.append(title)
        box = tile.box().expand_by(10)
        tile.items.append(
            {
                "kind": "frame",
                "name": name,
                "refs": members,
                "bounds": [box.min_x, box.min_y, box.max_x, box.max_y],
            }
        )
        blocks.append(tile)
    page = _pack(blocks)
    for part in parts:
        x, y = page.offsets[part["ref"]]
        part["anchor"] = [part["anchor"][0] + x, part["anchor"][1] + y]
        if part.get("bounds"):
            part["bounds"] = _shift(part["bounds"], x, y)
        for pin in part["pins"].values():
            if _finite([pin.get("x"), pin.get("y")], 2):
                pin["x"] += x
                pin["y"] += y
    plan = {
        "components": parts,
        "native_verified": False,
        "source_binding_sha256": binding,
        "source_diagnostics": diagnostics,
        "blocks": [i for i in page.items if i["kind"] == "frame"],
        "items": [i for i in page.items if i["kind"] != "frame"],
        "unresolved": unresolved,
    }
    plan["collisions"] = audit_blocks(plan)
    plan["status"] = "unverified" if unresolved or plan["collisions"] else "preview"
    return plan


def render_blocks_svg(plan: dict) -> str:
    """Draw symbol envelopes, terminal labels, wires and any unresolved findings."""
    extent = BoundingBox()
    for block in plan["blocks"]:
        extent.merge(BoundingBox(*block["bounds"]))
    width, height = max(220, extent.width) + 20, extent.height + 46
    collisions = audit_blocks(plan)
    warning = {idx for c in collisions for idx in c["items"]}
    count = len(plan["unresolved"]) + len(collisions)
    status = f"Unverified · {count} findings" if count else "Schematic preview"
    out = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -36 {width} {height}" '
            'font-family="monospace" fill="#143649" xml:space="preserve">'
        ),
        f"<title>{status}</title>",
        '<rect x="-10" y="-36" width="100%" height="100%" fill="white"/>',
        f'<text x="0" y="-12" font-size="12">{status}</text>',
    ]
    for item in plan["blocks"]:
        box = BoundingBox(*item["bounds"])
        out.append(
            f'<rect x="{box.min_x}" y="{-box.max_y}" width="{box.width}" height="{box.height}" '
            'rx="5" fill="#f7fbfc" stroke="#90adb8"/>'
        )
    for i, item in enumerate(plan["items"]):
        kind = item["kind"]
        box = BoundingBox(*item["bounds"])
        x, y = box.center
        ink = "#ac2933" if i in warning or kind == "unverified" else "#116458"
        out.append(f'<g data-kind="{escape(kind)}">')
        if kind == "body":
            out.append(
                f'<rect x="{box.min_x}" y="{-box.max_y}" width="{box.width}" height="{box.height}" '
                f'rx="1" fill="#e0eef5" stroke="{ink}"/>'
            )
        elif kind in _LINES:
            out.append(
                f'<path d="M{box.min_x},{-box.min_y} L{box.max_x},{-box.max_y}" stroke="{ink}"/>'
            )
        else:
            w, h = (
                (box.height, box.width) if item["vertical"] else (box.width, box.height)
            )
            out.append(
                f'<g transform="translate({x} {-y}) rotate({-90 if item["vertical"] else 0})">'
            )
            offset = 0
            if kind in ("port", "supply", "ground"):
                out.append(
                    f'<rect x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}" rx="2" '
                    f'fill="white" stroke="{ink}" stroke-width=".6"/>'
                )
                if kind in ("supply", "ground"):
                    offset = 6
                    path = (
                        "M0,3V-3 M-3,0L0,-3L3,0"
                        if kind == "supply"
                        else "M0,-3V0 M-4,0H4 M-3,1.5H3 M-1.5,3H1.5"
                    )
                    out.append(
                        f'<path transform="translate({-w / 2 + 7} 0) rotate({90 if item["vertical"] else 0})" '
                        f'd="{path}" fill="none" stroke="{ink}"/>'
                    )
            text = escape(item["text"])
            fill = (
                "#143649"
                if kind in ("heading", "reference") and i not in warning
                else ink
            )
            out.append(
                f'<text x="{offset}" y="{item["size"] * 0.335}" fill="{fill}" font-size="{item["size"]}" '
                f'text-anchor="middle">{text}</text></g>'
            )
        out.append("</g>")
    return "".join(out) + "</svg>"
