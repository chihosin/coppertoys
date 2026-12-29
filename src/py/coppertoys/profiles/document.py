"""Load the supported Google DESIGN.md alpha subset and explicit local EDA files."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from ..drawing_assets import Brand, read_brand
from ..schematic_language import captions
from .pcb import TARGETS, resolve_targets, validate_preferences, validate_target
from .references import Inputs

ROLES = {
    "product",
    "sheetTitle",
    "folio",
    "detail",
    "brand",
    "sectionTitle",
    "reference",
    "net",
    "value",
    "note",
    "caution",
}
FORMATS = {
    "schematic": "schematic-style",
    "schematic-layout": "schematic-layout",
    "pcb": "pcb-intent",
    "rules": "rules",
    "stackup": "stackup",
}
DIMENSION = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:px|rem|em)")
REFERENCE = re.compile(r"\{([^{}\s]+\.[^{}\s]+)\}")
GROUPS = {"colors", "typography", "spacing", "rounded", "motion", "components"}


@dataclass(frozen=True)
class Profile:
    path: Path
    digest: str
    text: str
    _json: str
    brand: Brand | None = None

    @property
    def data(self):
        return json.loads(self._json)

    def verify(self):
        if load_profile(self.path).digest != self.digest:
            raise ValueError("Stale profile")


def _yaml(text, offset, locations):
    import yaml

    class Loader(yaml.SafeLoader):
        depth = count = 0

        def compose_node(self, parent, index):
            self.count += 1
            self.depth += 1
            if (
                self.depth > 25
                or self.count > 20000
                or self.check_event(yaml.AliasEvent)
            ):
                raise ValueError("YAML aliases or resource limit")
            node = super().compose_node(parent, index)
            self.depth -= 1
            return node

        def construct_mapping(self, node, deep=False):
            result = {}
            for key, value in node.value:
                name = self.construct_object(key)
                if not isinstance(name, str) or not name or name in result:
                    raise ValueError(
                        f"Duplicate or invalid key {name} at line {offset + key.start_mark.line}"
                    )
                result[name] = self.construct_object(value, deep=True)
            return result

    loader = Loader(text)

    def locate(node, prefix=""):
        if isinstance(node, yaml.MappingNode):
            for key, val in node.value:
                path = prefix + str(key.value)
                locations[path] = offset + key.start_mark.line
                locate(val, path + ".")

    try:
        node = loader.get_single_node()
        if not node:
            return {}
        data = loader.construct_document(node)
        if not isinstance(data, dict):
            raise TypeError("Expected a token map")
        locate(node)
        json.dumps(data, allow_nan=False)
        return data
    except (yaml.YAMLError, TypeError, ValueError) as error:
        raise ValueError(f"YAML starting at line {offset}: {error}") from error
    finally:
        loader.dispose()


def _parse(text):
    try:
        from markdown_it import MarkdownIt
    except ImportError as exc:
        raise ImportError(
            "Install coppertoys[profile] or coppertoys-cruncher[profile]"
        ) from exc
    lines = text.splitlines()
    locations, tokens, refs, headings = {}, {}, {}, set()

    def merge(body, offset):
        parsed = _yaml(body, offset, locations)
        conflict = tokens.keys() & parsed.keys()
        if conflict:
            raise ValueError(
                f"Duplicate token group {sorted(conflict)} at line {offset}"
            )
        tokens.update(parsed)

    if lines and lines[0] == "---":
        if "---" not in lines[1:]:
            raise ValueError("Unclosed front matter")
        end = lines.index("---", 1)
        merge("\n".join(lines[1:end]), 2)
        lines[: end + 1] = [""] * (end + 1)
    blocks = MarkdownIt("commonmark").enable("table").parse("\n".join(lines))
    for i, block in enumerate(blocks):
        if block.type == "fence" and block.info.strip().lower() in ("yaml", "yml"):
            merge(block.content, block.map[0] + 2)
        if block.type == "heading_open" and block.tag == "h2":
            name = blocks[i + 1].content.casefold()
            if name in headings:
                raise ValueError(f"Duplicate heading {name}")
            headings.add(name)
        if block.type != "inline":
            continue
        link = None
        for child in block.children:
            if child.type == "link_open":
                link = child.attrGet("href")
            elif child.type == "link_close":
                link = None
            elif child.type == "code_inline":
                ref = re.fullmatch(r"@([^#\s]+\.[^/#\s]+)(?:#(\S+))?", child.content)
                if ref:
                    line = (block.map or blocks[i - 1].map or [0])[0] + 1
                    if (
                        link is not None
                        and link.removeprefix("./") != child.content[1:]
                    ):
                        raise ValueError(
                            f"Mismatched link {link} for {child.content} at line {line}"
                        )
                    refs.setdefault(ref[1], []).append((line, ref[2]))
    return tokens, locations, refs


def _tokens(raw, warnings):
    if raw.get("version", "alpha") != "alpha":
        raise ValueError("Unsupported DESIGN.md version")
    for key in ("name", "description"):
        if key in raw and not isinstance(raw[key], str):
            raise ValueError(f"Expected text for {key}")
    for key in raw.keys() - GROUPS - {"name", "version", "description", "omitted"}:
        warnings.append(f"Unknown token group {key}")
    omitted = raw.get("omitted", [])
    if not isinstance(omitted, list) or any(
        not (
            isinstance(v, str)
            or isinstance(v, dict)
            and isinstance(v.get("section"), str)
            and isinstance(v.get("reason", ""), str)
        )
        for v in omitted
    ):
        raise ValueError("Invalid omitted sections")
    resolved, seen = {}, set()

    def resolve(path, trail=()):
        if path in trail or len(trail) > 48:
            raise ValueError(f"Cyclic or deep token reference {path}")
        if path in resolved:
            return resolved[path]
        parts = path.split(".")
        group, key = parts[0], parts[-1]
        value = raw
        for part in parts:
            if not isinstance(value, dict) or part not in value:
                raise ValueError(f"Unknown token {path}")
            value = value[part]
        if isinstance(value, dict):
            if group in {"components", "motion"} and len(parts) > 2:
                raise ValueError(f"Unexpected nested property {path}")
            if len(parts) > 22 or any("." in k for k in value):
                raise ValueError(f"Invalid token group {path}")
            result = {k: resolve(f"{path}.{k}", trail + (path,)) for k in value}
        else:
            slug = path.replace(".", "-")
            if slug in seen:
                raise ValueError(f"Token name collision {path}")
            seen.add(slug)
            result = value
            ref = REFERENCE.fullmatch(value) if isinstance(value, str) else None
            if (
                isinstance(value, str)
                and not ref
                and (value.startswith("{") or value.endswith("}"))
            ):
                raise ValueError(f"Malformed token reference {path}")
            if ref:
                target = ref[1].split(".")[0]
                expected = (
                    {
                        "textColor": "colors",
                        "backgroundColor": "colors",
                        "typography": "typography",
                        "rounded": "rounded",
                    }.get(key)
                    if group == "components"
                    else group
                )
                if target not in GROUPS or (expected and expected != target):
                    raise ValueError(f"Wrong token type {path} -> {ref[1]}")
                result = resolve(ref[1], trail + (path,))
                if isinstance(result, dict) and (
                    group != "components"
                    or key != "typography"
                    or not any(not isinstance(v, dict) for v in result.values())
                ):
                    raise ValueError(f"Invalid group reference {path}")
            if (
                group == "colors"
                or group == "components"
                and key in ("textColor", "backgroundColor")
            ):
                if not isinstance(result, str):
                    raise ValueError(f"Expected color at {path}")
                if not re.fullmatch(
                    r"#(?:[a-fA-F0-9]{3,4}|[a-fA-F0-9]{6}|[a-fA-F0-9]{8})", result
                ):
                    if re.fullmatch(
                        r"(?:rgba?|hsla?|hwb|oklch|oklab|lch|lab|color-mix)\(.+\)",
                        result,
                    ):
                        warnings.append(
                            f"CSS function preserved without native conversion at {path}"
                        )
                    elif result not in ("transparent", "rebeccapurple"):
                        try:
                            from webcolors import name_to_hex

                            name_to_hex(result)
                        except ValueError as exc:
                            raise ValueError(f"Invalid color at {path}") from exc
            elif group == "typography" and key == "fontWeight":
                if (
                    not re.fullmatch(r"\d{1,4}", str(result))
                    or not 1 <= int(result) <= 1000
                ):
                    raise ValueError(f"Invalid weight at {path}")
                result = int(result)
            elif (
                group == "rounded"
                or group == "typography"
                and key in ("fontSize", "letterSpacing")
            ):
                if not DIMENSION.fullmatch(str(result)):
                    raise ValueError(f"Invalid dimension at {path}")
            elif (
                group == "motion"
                and key in ("duration", "delay")
                and not re.fullmatch(r"\d+(?:\.\d+)?ms", str(result))
            ):
                raise ValueError(f"Invalid duration at {path}")
            elif (
                group == "typography"
                and key in ("fontFamily", "fontFeature", "fontVariation")
                and not isinstance(result, str)
            ):
                raise ValueError(f"Expected text at {path}")
            elif (
                group == "typography"
                and key == "lineHeight"
                and not (
                    type(result) in (int, float)
                    or DIMENSION.fullmatch(str(result))
                    or re.fullmatch(r"\d+(?:\.\d+)?", str(result))
                )
            ):
                raise ValueError(f"Invalid line height at {path}")
            elif group == "components":
                if key in (
                    "padding",
                    "size",
                    "height",
                    "width",
                    "rounded",
                ) and not DIMENSION.fullmatch(str(result)):
                    raise ValueError(f"Expected dimension at {path}")
                if key == "typography" and not isinstance(result, dict):
                    raise ValueError(f"Expected typography at {path}")
                if key not in {
                    "textColor",
                    "backgroundColor",
                    "padding",
                    "size",
                    "rounded",
                    "width",
                    "height",
                    "typography",
                }:
                    warnings.append(f"Unknown property {path}")
            elif not isinstance(result, str) and (
                type(result) not in (int, float) or not math.isfinite(result)
            ):
                raise ValueError(f"Invalid token {path}")
        resolved[path] = result
        return result

    for key in GROUPS & raw.keys():
        if not isinstance(raw[key], dict):
            raise TypeError(f"Expected object for {key}")
        if key in ("components", "typography", "motion") and any(
            not isinstance(v, dict) for v in raw[key].values()
        ):
            raise ValueError(f"Expected {key} objects")
    return {k: resolve(k) if k in GROUPS else v for k, v in raw.items()}


def validate_title_block(fields):
    allowed = {
        "revision",
        "date",
        "company",
        "drawnBy",
        "checkedBy",
        "approvedBy",
        "documentNumber",
    }
    if not isinstance(fields, dict) or fields.keys() - allowed:
        raise ValueError("Unexpected titleBlock fields")
    for key, value in fields.items():
        if not isinstance(value, str) or (value and not value.isprintable()):
            raise ValueError(f"Expected single-line text for titleBlock.{key}")


def _eda(role, data, warnings):
    fmt = "easyeda." + FORMATS[role]
    tag = data.get("format")
    if role in TARGETS and tag == TARGETS[role]:
        validate_target(role, data)
        return
    if tag != fmt + ".v1":
        if tag == fmt + ".draft-1" or (tag is None and role in ("rules", "stackup")):
            warnings.append(f"{role}: draft, review only")
        else:
            raise ValueError(f"Expected {fmt}.v1")
    if role == "schematic-layout":
        from .layout import resolve_layout

        resolve_layout(data)
    elif role == "schematic":
        captions(data.get("language", "en"), data.get("translations", {}))
        validate_title_block(data.get("titleBlock", {}))
        page = data.get("newSheet", {})
        sections = data.get("sections", {})
        if not isinstance(page, dict) or not isinstance(sections, dict):
            raise ValueError("Expected page and section objects")
        for key in ("contentMarginMm", "columnGapMm", "preferredGridMm"):
            if key in page and (type(page[key]) not in (int, float) or page[key] <= 0):
                raise ValueError(f"Invalid {key}")
        for key in ("start", "minimumDigits"):
            if key in sections and (
                type(sections[key]) is not int
                or not 1 <= sections[key] <= (16 if key == "minimumDigits" else 999999)
            ):
                raise ValueError(f"Invalid section {key}")
        if (
            sections.get("order", "rows-left-to-right") != "rows-left-to-right"
            or sections.get("scope", "document") != "document"
        ):
            raise ValueError("Unsupported numbering policy")
        if (
            type(data.get("minimumNativeFontSize", 1)) is not int
            or data.get("minimumNativeFontSize", 1) < 1
        ):
            raise ValueError("Invalid minimumNativeFontSize")
        roles = data.get("roles")
        if not isinstance(roles, dict) or not roles or roles.keys() - ROLES:
            raise ValueError("Invalid schematic roles")
        for name, item in roles.items():
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("component"), str)
                or type(item.get("nativeFontSize")) not in (int, float)
                or item["nativeFontSize"] <= 0
            ):
                raise ValueError(f"Invalid schematic role {name}")
    elif role == "pcb":
        validate_preferences(data)
        if "ordinarySignal" in data:
            signal = data.get("ordinarySignal")
            if not isinstance(signal, dict) or any(
                type(signal.get(k)) not in (int, float) or signal[k] <= 0
                for k in ("preferredWidthMil", "escapeWidthMil")
            ):
                raise ValueError("Invalid ordinarySignal widths")
            if (
                signal["escapeWidthMil"] > signal["preferredWidthMil"]
                or type(signal.get("restorePreferredWidthAfterEscape", True))
                is not bool
            ):
                raise ValueError("Invalid signal escape policy")
        if data.get("outline", "preserve-existing") not in (
            "preserve-existing",
            "variable",
        ):
            raise ValueError("Unsupported outline policy")
        if not isinstance(data.get("silkscreen", {}), dict):
            raise ValueError("Invalid silkscreen policy")
        for key in ("layerRolesTopToBottom", "requiresProjectRules"):
            if key in data and (
                not isinstance(data[key], list)
                or not all(isinstance(x, str) and x for x in data[key])
            ):
                raise ValueError(f"Invalid {key}")
        order = data.get("rankFeasibleLayoutsBy", [])
        if (
            not isinstance(order, list)
            or not all(isinstance(k, str) for k in order)
            or len(set(order)) != len(order)
        ):
            raise ValueError("Invalid ranking order")
    else:
        from .board import validate_board_file

        validate_board_file(role, data)
        for scope, status in data.get("coverage", {}).items():
            if status != "ok":
                warnings.append(f"{role}.{scope}: {status}")
        if data.get("omitted"):
            warnings.append(f"{role}: review omissions before comparing")


def load_profile(path):
    """Read one DESIGN.md or a directory containing an exported board bundle."""
    if "://" in str(path):
        raise ValueError("Select a local profile")
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Select a regular profile")
    if not path.exists():
        raise ValueError(f"Missing profile {path}")
    path = path.resolve(strict=True)
    inputs = Inputs(path if path.is_dir() else path.parent)
    text, warnings, files, sources, tokens, locations, raw = "", [], {}, {}, {}, {}, {}
    if path.is_dir():
        refs = {
            f"{k}.json": []
            for k in ("rules", "stackup")
            if (path / f"{k}.json").exists()
        }
        if not refs:
            raise ValueError("No board bundle found")
    else:
        if path.suffix.lower() != ".md":
            raise ValueError("Select a Markdown document or board bundle")
        text = inputs.read(path.name).decode("utf-8-sig")
        raw, locations, refs = _parse(text)
        tokens = _tokens(raw, warnings)
    brand = None
    for name, citations in refs.items():
        body = inputs.read(name)
        for line, fragment in citations:
            if fragment and name.lower().endswith(
                (".md", ".markdown", ".html", ".htm")
            ):
                source = body.decode("utf-8")
                headings = {
                    re.sub(r"[^\w -]", "", v.lower()).replace(" ", "-")
                    for v in re.findall(r"^#+\s+(.+)$", source, re.MULTILINE)
                }
                if fragment not in headings and not re.search(
                    r"""(?:id=["']"""
                    + re.escape(fragment)
                    + r"""["']|<!--\s*COMPONENT:\s*"""
                    + re.escape(fragment)
                    + r"\s*-->)",
                    source,
                ):
                    raise ValueError(f"Missing fragment {name}#{fragment}")
        if Path(name).name.lower() == "brand.svg":
            if brand or any(fragment for _, fragment in citations):
                raise ValueError("Expected one complete brand.svg reference")
            brand = read_brand(body)
            sources["brand"] = {"file": name, "lines": [n for n, _ in citations]}
        role = Path(name).stem
        if role in FORMATS and name.endswith(".json"):
            if role in files:
                raise ValueError(f"Ambiguous {role} reference")
            data = inputs.json(name)
            if "format" not in data and name != "easyeda/" + role + ".json":
                raise ValueError(f"Missing format for {name}")
            try:
                _eda(role, data, warnings)
            except (TypeError, ValueError, KeyError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
            files[role] = data
            sources[role] = {"file": name, "lines": [n for n, f in citations]}
    resolve_targets(files)
    for role, entry in files.get("schematic", {}).get("roles", {}).items():
        if entry["component"] not in tokens.get("components", {}):
            raise ValueError(f"Unknown component for {role}: {entry['component']}")
    data = {
        "tokens": tokens,
        "raw": raw,
        "locations": locations,
        "files": files,
        "sources": sources,
        "hashes": inputs.hashes,
        "warnings": sorted(warnings),
    }
    return Profile(
        path, inputs.finish(), text, json.dumps(data, allow_nan=False), brand
    )
