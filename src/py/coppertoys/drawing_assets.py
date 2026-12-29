"""Read the simple vector subset of embedded artwork. Never copy active XML or CSS."""

import base64
import math
import re
from dataclasses import dataclass, field
from html import escape
from xml.etree import ElementTree

from .fab.svg import _num

_SVG = "{http://www.w3.org/2000/svg}"
_GEOMETRY = {
    "path": {"d"},
    "polygon": {"points"},
    "polyline": {"points"},
    "rect": {"x", "y", "width", "height", "rx", "ry"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "line": {"x1", "y1", "x2", "y2"},
}
_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?"
_PRESENTATION = {
    "fill": r"#[a-fA-F0-9]{3,4}|#[a-fA-F0-9]{6}|#[a-fA-F0-9]{8}|[a-zA-Z]+",
    "stroke-width": _NUMBER,
    "stroke-linejoin": "round|miter|bevel",
    "stroke-linecap": "butt|round|square",
    "fill-rule": "evenodd|nonzero",
    "opacity": _NUMBER,
    "fill-opacity": _NUMBER,
    "stroke-opacity": _NUMBER,
    "transform": r"\s*(?:(?:matrix|translate|scale|rotate|skewX|skewY)\([0-9Ee.,+\s-]+\)[,\s]*)+",
}
_PRESENTATION["stroke"] = _PRESENTATION["fill"]


def _static_svg(raw):
    """Rebuild known geometry only. Do not carry over links, handlers or stylesheets."""
    if b"<!" in raw.replace(b"<!--", b""):
        return None
    root = ElementTree.fromstring(raw.decode("utf-8-sig"))
    if root.tag != _SVG + "svg":
        return None
    frame = [float(v) for v in root.attrib["viewBox"].replace(",", " ").split()]
    if (
        len(frame) != 4
        or min(frame[2:]) <= 0
        or not all(math.isfinite(v) for v in frame)
    ):
        return None
    palette = {}
    for item in root.iter(_SVG + "style"):
        for rule in (item.text or "").split("}"):
            if not rule.strip():
                continue
            selector, _, body = rule.partition("{")
            key, _, color = body.strip().rstrip(";").partition(":")
            if not selector.strip().startswith(".") or key.strip() != "fill":
                return None
            palette[selector.strip()[1:]] = color.strip()
    count = 0

    def emit(item, depth):
        nonlocal count
        tag = item.tag.removeprefix(_SVG)
        if tag in {"style", "title", "desc"} and not len(item):
            return ""
        group = item is root or tag == "g"
        if depth > 32 or (not group and (tag not in _GEOMETRY or len(item))):
            raise ValueError("Unsupported SVG element")
        values = dict(item.attrib)
        if item is root:
            for k in ("width", "height", "viewBox", "role", "aria-label", "version"):
                values.pop(k, None)
            values.setdefault("fill", "#000000")
        values.pop("id", None)
        css = values.pop("class", None)
        if css in palette:
            values["fill"] = palette[css]
        if "style" in values:
            for declaration in values.pop("style").split(";"):
                if not declaration.strip():
                    continue
                key, _, value = declaration.partition(":")
                if key.strip() not in _PRESENTATION:
                    raise ValueError("Unsupported SVG style")
                values[key.strip()] = value.strip()
        attrs = ""
        for k, v in values.items():
            pattern = _PRESENTATION.get(k)
            if k in _GEOMETRY.get(tag, set()):
                pattern = {
                    "d": r"[Mm][0-9AaCcEeHhLlMmQqSsTtVvZz.,+\s-]+",
                    "points": r"[0-9Ee.,+\s-]+",
                }.get(k, _NUMBER)
            if not pattern or not re.fullmatch(pattern, v):
                raise ValueError("Unsupported SVG attribute")
            attrs += f' {k}="{escape(v)}"'
        if group:
            children = "".join(emit(child, depth + 1) for child in item)
            return f"<g{attrs}>{children}</g>" if attrs else children
        required = {
            "path": {"d"},
            "circle": {"r"},
            "ellipse": {"rx", "ry"},
            "rect": {"width", "height"},
            "polygon": {"points"},
            "polyline": {"points"},
        }
        if not required.get(tag, set()).issubset(values) or not _GEOMETRY[
            tag
        ].intersection(values):
            raise ValueError("Missing SVG geometry")
        count += 1
        return f"<{tag}{attrs}/>"

    art = emit(root, 0)
    if count:
        return " ".join(_num(v) for v in frame), art


@dataclass(frozen=True)
class Brand:
    content: str = field(repr=False)
    ratio: float


def read_brand(raw):
    """Freeze a static SVG in the native data URL representation."""
    if len(raw) > 1024 * 1024:
        raise ValueError("Brand SVG exceeds 1 MiB")
    try:
        result = _static_svg(raw)
        if not result:
            raise ValueError("Missing static artwork")
        frame, art = result
        _, _, width, height = frame.split()
        if not 0 < float(width) / float(height) < math.inf:
            raise ValueError("Invalid SVG dimensions")
    except (ValueError, KeyError, ZeroDivisionError, ElementTree.ParseError) as exc:
        raise ValueError(
            "Expected a static brand.svg with a positive viewBox and outlined graphics"
        ) from exc
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{frame}" width="{width}" height="{height}" fill="#000000" stroke="none">{art}</svg>'
    return Brand(
        "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode(),
        float(width) / float(height),
    )


def embedded_content(project, ref):
    if project is None or not isinstance(ref, str) or not ref.startswith("blob:"):
        return None
    for copies in project.documents.values():
        if copies[0].kind != "BLOB":
            continue
        for item in project.library_document(copies[0].uuid).of("BLOB"):
            if item.key[2] != ref[5:]:
                continue
            data = item.body.get("content")
            return data if isinstance(data, str) else None
    return None


def embedded_art(project, ref):
    data = embedded_content(project, ref)
    if not data:
        return None
    header, _, encoded = data.partition(",")
    if header != "data:image/svg+xml;base64":
        return None
    try:
        return _static_svg(base64.b64decode(encoded, validate=True))
    except (ValueError, KeyError, ElementTree.ParseError):
        return None
