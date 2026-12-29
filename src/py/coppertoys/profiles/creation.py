"""Schematic defaults and project-local overrides for new projects only."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..drawing_assets import Brand
from ..schematic_language import captions, language_tag
from .document import _tokens, load_profile
from .layout import DEFAULT as _DEFAULT
from .layout import LAYOUT, resolve_layout
from .pcb import links, preset

_SCHEMATIC = "easyeda/schematic.json"


def init_profile(
    directory: Path | str,
    *,
    language: str | None = None,
    pcb: bool = False,
    layers: int | None = None,
    priority: str | None = None,
) -> Path:
    """Seed a workspace with schematic and optional PCB starters. Never replace a file."""
    if language is not None:
        language_tag(language)
    root = Path(directory)
    folder = root / "easyeda"
    targets = (
        preset(layers if layers is not None else 2, priority or "compact")
        if pcb or layers is not None or priority is not None
        else {}
    )
    assets = {
        folder / f"{role}.json": (json.dumps(doc, indent=2) + "\n").encode()
        for role, doc in targets.items()
    }
    paths = (root / _SCHEMATIC, root / LAYOUT, *assets, root / "DESIGN.md")
    if (
        root.is_symlink()
        or folder.is_symlink()
        or any(p.exists() or p.is_symlink() for p in paths)
    ):
        raise ValueError("Choose a workspace without an existing or linked profile")
    resolved = root.resolve()
    if any(any(p.glob("*.eprj3")) for p in (resolved, *resolved.parents, folder)):
        raise ValueError("Keep the profile outside the EPRJ3 folder")
    created = []
    try:
        for path in (root, folder):
            if not path.is_dir():
                path.mkdir()
                created.append(path)
        for path in paths:
            data = assets.get(path) or (_DEFAULT / path.relative_to(root)).read_bytes()
            if targets and path == paths[-1]:
                data += links(targets).encode()
            if language is not None and path == root / _SCHEMATIC:
                schema = json.loads(data)
                schema["language"] = language
                data = (
                    json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
                ).encode()
            with path.open("xb") as stream:
                created.append(path)
                stream.write(data)
    except BaseException:
        for path in reversed(created):
            if path in paths:
                path.unlink(missing_ok=True)
            else:
                path.rmdir()
        raise
    return paths[-1]


def native_style(component, size):
    """Return the native fields shared by new sheets and detached reviews."""
    weight = component.get("typography", {}).get("fontWeight")
    color = component.get("textColor")
    if (
        weight in (400, 700)
        and type(size) is int
        and 1 <= size <= 255
        and re.fullmatch("#[0-9A-Fa-f]{6}", str(color))
    ):
        return {"fontSize": size, "fontWeight": weight == 700, "color": color}
    return None


@dataclass(frozen=True)
class SchematicStyle:
    """Resolved new-page policy and native text fields by semantic role."""

    source: Path
    new_sheet: dict
    sections: dict
    roles: dict
    title_block: dict
    language: str
    labels: dict[str, str]
    brand: Brand | None = None
    layout: dict = field(default_factory=resolve_layout)


def schematic_style(
    directory: Path | str | None = None,
    *,
    profile: Path | str | None = None,
    language: str | None = None,
) -> SchematicStyle:
    """Prefer an explicit Markdown file, then the workspace's own DESIGN.md."""
    if profile is None and directory is not None:
        root = Path(directory)
        doc = root / "DESIGN.md"
        if doc.exists() or doc.is_symlink():
            profile = doc
        else:
            for name in (_SCHEMATIC, LAYOUT):
                if (root / name).exists() or (root / name).is_symlink():
                    raise ValueError(f"Link {name} from a project DESIGN.md")

    return _resolve_style(
        load_profile(profile) if profile is not None else None, language
    )


def _resolve_style(local, language):
    # The bundled front matter is JSON-compatible YAML so the base SDK stays
    # dependency-free. All external inputs go through the full profile reader.
    source = _DEFAULT / "DESIGN.md"
    raw = json.loads(source.read_text(encoding="utf-8").split("---", 2)[1])
    schema = json.loads((_DEFAULT / _SCHEMATIC).read_bytes())
    brand = None
    override = {}
    layout = None
    if local is not None:
        if local.path.is_dir():
            raise ValueError("Expected a DESIGN.md document")
        source = local.path
        brand = local.brand
        data = local.data
        override = data["files"].get("schematic", {})
        layout = data["files"].get("schematic-layout")
        for name in (_SCHEMATIC, LAYOUT):
            file = source.parent / name
            if file.stem not in data["files"] and (file.exists() or file.is_symlink()):
                raise ValueError(f"Link {name} from the project DESIGN.md")
        if override and override["format"] != "easyeda.schematic-style.v1":
            raise ValueError("Draft schematic styles are review only")
        for group in ("colors", "typography", "components"):
            for key, value in data["raw"].get(group, {}).items():
                if isinstance(value, dict) and isinstance(raw[group].get(key), dict):
                    raw[group][key].update(value)
                else:
                    raw[group][key] = value
        for key in ("newSheet", "sections", "roles", "titleBlock"):
            schema[key].update(override.get(key, {}))
        if "minimumNativeFontSize" in override:
            schema["minimumNativeFontSize"] = override["minimumNativeFontSize"]
    components = _tokens(raw, [])["components"]
    layout = resolve_layout(layout)
    roles = {}
    for role, entry in schema["roles"].items():
        item = native_style(components[entry["component"]], entry["nativeFontSize"])
        enabled = role != "net" or layout["labels"]["net"]["enabled"]
        if not item or (enabled and item["fontSize"] < schema["minimumNativeFontSize"]):
            raise ValueError(f"Unsupported schematic style for {role} in {source}")
        roles[role] = item
    page = schema["newSheet"]
    if page["orientation"] != "landscape" or page["paper"] not in (
        "A0",
        "A1",
        "A2",
        "A3",
        "A4",
        "A5",
    ):
        raise ValueError("Expected landscape paper A0–A5")
    if language is None:
        language = override.get("language", schema["language"])
    labels = captions(language, override.get("translations", {}))
    return SchematicStyle(
        source,
        page,
        schema["sections"],
        roles,
        schema["titleBlock"],
        language,
        labels,
        brand=brand,
        layout=layout,
    )
