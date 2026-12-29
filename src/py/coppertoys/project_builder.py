"""Assemble new folder projects in private snapshots, without touching a user tree."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from pathlib import Path
from time import time_ns
from uuid import uuid4

from .eprj3 import SDK_METADATA_KEY, compact
from .schematic_language import page_number


class Draft:
    """Lifetime shared by forks. Adding a member always creates a fresh snapshot."""

    def __init__(self, destination, design_profile, language, style=None):
        self.language = language
        self.destination = destination
        self.design_profile = design_profile
        self.style = style
        self._directory = tempfile.TemporaryDirectory(prefix="coppertoys-project-")
        self.root = Path(self._directory.name).resolve()

    def __deepcopy__(self, memo):
        return self


def manifest_bytes(data):
    """Match the desktop client's folder manifest formatting on first open."""
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False).encode()


def _id():
    return uuid4().hex[:16]


def _name(value):
    if (
        not isinstance(value, str)
        or not value
        or value in (".", "..")
        or any(ch in value for ch in "/\\:\x00\r\n")
    ):
        raise ValueError(f"Invalid project or sheet name {value!r}")
    return value


def create(cls, name, directory, project_path, design_profile, language):
    filename = _name(name) + ".eprj3"
    if project_path is not None:
        path = Path(project_path)
        if path.suffix != ".eprj3" or (
            directory is not None and path.parent != Path(directory)
        ):
            raise ValueError("Expected an .eprj3 manifest inside the project directory")
        directory, filename = path.parent, _name(path.name)
    draft = Draft(directory, design_profile, language)
    board = _id()
    manifest = draft.root / filename
    profile = {
        "boards": {board: {"uuid": board, "title": "Board1", "zIndex": 1}},
        "schematics": {},
        "sheets": {},
        "pcbs": {},
        "panels": {},
        "blockSymbols": {},
    }
    manifest.write_bytes(
        manifest_bytes({"name": name, "format": "folder", "profile": profile})
    )
    project = cls.from_file(manifest)
    object.__setattr__(project, "_draft", draft)
    return project


def _record(kind, key, body):
    header = {"type": kind, "ticket": 1}
    if key is not None:
        header["id"] = key
    return compact(header) + "||" + compact(body) + "|\n"


def _document(kind, uid, meta, stamp):
    head = {
        "docType": kind,
        "uuid": uid,
        "client": _id(),
        "updateTime": stamp,
        "version": str(stamp),
        "user": {},
    }
    return _record("DOCHEAD", None, head) + _record("META", "META", meta)


def _prepare(project):
    if project._draft is None:
        raise ValueError("Adding native documents requires a new project")
    design = project._design()
    design.assert_current()
    if design._has_document_edits():
        raise ValueError("Finish assembling the project before editing its documents")
    return design, project.to_json(), time_ns() // 1_000_000


def _paginate(root, sheets, style):
    """Number only the generated frame attributes in a new private generation."""
    from .eprj3 import Stream
    from .transaction import patch

    policy = style.sections
    counter = policy["start"]
    for n, info in enumerate(sorted(sheets.values(), key=lambda row: row["zIndex"]), 1):
        path = root / "sch" / "Schematic1" / (info["title"] + ".esch2")
        stream = Stream.parse(path.read_bytes())
        docs = stream.documents()
        for header, body in docs[info["uuid"]]:
            if header["type"] == "META":
                body["zIndex"] = info["zIndex"]
            if header["type"] != "ATTR" or body.get("parentId") != "frame":
                continue
            key = body["key"]
            if key == "Sheet":
                body["value"] = page_number(style.language, n, len(sheets))
            elif key.startswith("Section"):
                text = body["value"].split("   ", 1)[1]
                body["value"] = (
                    str(counter).zfill(policy["minimumDigits"]) + "   " + text
                )
                counter += 1
        path.write_bytes(patch(stream, docs))


def _extend(design, data, additions, *, removed=None, restored=None):
    """Validate a new generation before switching the builder and its root handles."""
    project = design.project
    previous = project._draft
    draft = Draft(
        previous.destination, previous.design_profile, previous.language, previous.style
    )
    path = draft.root / project.project_path.name
    path.write_bytes(manifest_bytes(data))
    for member, stream in project.source.streams.items():
        if member == removed:
            continue
        target = draft.root / member
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(stream.encode())
    for member, text in additions.items():
        target = draft.root / member
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as out:
            out.write(text)
    if removed or any(member.endswith(".esch2") for member in additions):
        _paginate(draft.root, data["profile"]["sheets"], draft.style)
    candidate = type(project).from_file(path)
    new_design = type(design)(candidate)
    if new_design.top_schematic is not None:
        new_design.schematic_instances()
    design.assert_current()
    prior = {doc.uuid: doc for doc in [design.pcb, *design._sheets] if doc is not None}

    if restored is not None:
        prior[restored.uuid] = restored

    def bind(doc):
        if doc is None:
            return None
        saved = prior.get(doc.uuid)
        if saved is not None:
            saved.__dict__.clear()
            saved.__dict__.update(vars(doc))
            doc = saved
        object.__setattr__(doc, "design", design)
        return doc

    object.__setattr__(project, "source", candidate.source)
    object.__setattr__(project, "_manifest", candidate._manifest)
    object.__setattr__(project, "_candidate", None)
    object.__setattr__(project, "_draft", draft)
    design._pcb = bind(new_design.pcb)
    design._sheets = [bind(sheet) for sheet in new_design._sheets]
    design._model = design._netlist = None
    design.__dict__.pop("library", None)


# Landscape dimensions in millimetres. Pro sheet coordinates use 0.254 mm.
_SIZES = {
    "A0": (1189, 841),
    "A1": (841, 594),
    "A2": (594, 420),
    "A3": (420, 297),
    "A4": (297, 210),
    "A5": (210, 148),
}


def _next_index(profile):
    return max((p["zIndex"] for p in profile["sheets"].values()), default=0) + 1


def remove_page(design, page):
    """Keep the detached page readable through its previous private generation."""
    _, data, _ = _prepare(design.project)
    del data["profile"]["sheets"][page.uuid]
    previous = design.fork()
    member = page._document.atoms[0].path
    _extend(design, data, {}, removed=member)
    object.__setattr__(page, "design", previous)
    page._removed_from = design


def restore_page(design, page):
    """Reattach an unedited page to the end of the originating builder."""
    if getattr(page, "_removed_from", None) is not design:
        raise ValueError("Use project.add_schematic to create a new bound page")
    _, data, _ = _prepare(design.project)
    _, previous, _ = _prepare(page.design.project)
    profile = data["profile"]
    info = previous["profile"]["sheets"][page.uuid]
    info["zIndex"] = _next_index(profile)
    profile["sheets"][page.uuid] = info
    member = page._document.atoms[0].path
    stream = page.design.project.source.streams[member]
    _extend(design, data, {member: stream.encode().decode()}, restored=page)
    return page


def add_page(project, page_size, name, topic, sections, comments, overrides, editor):
    from datetime import date

    from ._version import __version__
    from .profiles import schematic_style
    from .profiles.document import validate_title_block
    from .schematic_layout import frame_layout

    design, data, stamp = _prepare(project)
    draft = project._draft
    if draft.style is None:
        workspace = Path(draft.destination).parent if draft.destination else Path.cwd()
        draft.style = schematic_style(
            workspace, profile=draft.design_profile, language=draft.language
        )
    style = draft.style
    if page_size is None:
        page_size = style.new_sheet["paper"]
    if page_size not in _SIZES or any(i > 9 for i in comments):
        raise ValueError("Expected A0–A5 and at most nine comments")
    data.setdefault(SDK_METADATA_KEY, {})["schematicStyle"] = style.roles
    labels = style.labels
    data[SDK_METADATA_KEY]["schematicLayout"] = style.layout
    data[SDK_METADATA_KEY]["schematicLanguage"] = style.language
    data[SDK_METADATA_KEY]["cautionPrefix"] = labels["caution"]
    name = _name(name)
    block = style.title_block | overrides
    validate_title_block(block)
    if block["date"] == "auto":
        block["date"] = date.today().isoformat()
    if editor is not None and (not isinstance(editor, str) or not editor.isprintable()):
        raise ValueError("Expected a single-line editor name and version")
    software = "   ·   ".join(filter(None, (editor, f"CopperToys {__version__}")))
    profile = data["profile"]
    additions = {}
    revision = {"source": "", "version": str(stamp), "updateTime": stamp}
    board = design.board_uuid
    folder = "sch/Schematic1"
    if not profile["schematics"]:
        root = _id()
        profile["schematics"][root] = dict(
            revision, uuid=root, name="Schematic1", board=board
        )
        additions[f"{folder}/Schematic1.ecfg"] = _document(
            "SCH",
            root,
            {"title": "Schematic1", "board": board, "source": "", "zIndex": None},
            stamp,
        )
    else:
        root = next(iter(profile["schematics"]))
    uid = _id()
    index = _next_index(profile)
    profile["sheets"][uid] = dict(
        revision, uuid=uid, title=name, schematic_uuid=root, zIndex=index
    )
    meta = {
        "title": name,
        "schematic": root,
        "source": "",
        "zIndex": index,
        "description": "",
    }
    canvas = _record(
        "CANVAS", "CANVAS", {"originX": 0, "originY": 0, "yAxisDirection": "up"}
    )
    page = _document("SCH_PAGE", uid, meta, stamp) + canvas
    symbol, device = _id(), _id()
    part = f"Frame-{page_size}.1"
    common = {"groupId": "", "locked": False, "rotation": 0, "yAxisDirection": "up"}
    width, height = (mm / 0.254 for mm in _SIZES[page_size])
    grid = style.new_sheet["preferredGridMm"] / 0.254
    data[SDK_METADATA_KEY]["schematicGrid"] = int(grid) if grid.is_integer() else grid

    def snap(distance):
        return math.ceil(distance / grid) * grid

    # Keep the usable sheet in the positive, Y-up quadrant used by circuit specs.
    top = -snap(-height)
    page += _record(
        "COMPONENT",
        "frame",
        dict(common, partId=part, zIndex=0, x=0, y=top, isMirror=False, attrs={}),
    )
    if any(
        not isinstance(pair, (list, tuple))
        or len(pair) not in (2, 3)
        or not all(
            isinstance(field, str) and not set(field).intersection("\r\n")
            for field in pair
        )
        or not pair[0].strip()
        for pair in sections
    ):
        raise ValueError("Expected sections with a title, detail and optional note")
    if not isinstance(topic, str) or set(topic).intersection("\r\n"):
        raise ValueError("Expected a single-line sheet topic")

    # Native sheet coordinates are Y-up. The frame symbol has its own local origin.
    roles, brand = style.roles, style.brand
    fields, rules, mark, border = frame_layout(
        style,
        width,
        height,
        project.name,
        name,
        f"/{profile['schematics'][root]['name']}/{name}",
        block,
        software,
        topic,
        page_size,
        comments,
        sections,
    )
    fields[:0] = [
        (key, value, "note", 0, top, "LEFT_MIDDLE", False)
        for key, value in (
            ("Device", device),
            ("Symbol", symbol),
            ("Name", part),
            ("Designator", ""),
        )
    ]
    for i, (key, value, role, x, y, align, visible) in enumerate(fields, 1):
        page += _record(
            "ATTR",
            f"a{i}",
            dict(
                common,
                partId="",
                zIndex=i,
                parentId="frame",
                key=key,
                value=value,
                keyVisible=False,
                valueVisible=visible,
                x=x,
                y=y,
                fillColor=None,
                fontFamily=None,
                strikeout=False,
                underline=False,
                italic=False,
                align=align,
                **roles[role],
            ),
        )
    page += _document(
        "DEVICE",
        device,
        {
            "title": part,
            "tags": [],
            "source": "",
            "images": [],
            "attributes": {"Symbol": symbol},
        },
        stamp,
    )
    page += _document(
        "SYMBOL",
        symbol,
        {"title": part, "tags": [], "source": "", "docType": 20, "description": ""},
        stamp,
    )
    page += canvas + _record("PART", part, {"title": part})
    page += _record(
        "RECT",
        "border",
        dict(
            common,
            partId=part,
            zIndex=0,
            dotX1=0,
            dotY1=0,
            dotX2=width,
            dotY2=-height,
            radiusX=0,
            radiusY=0,
            strokeColor=border[0],
            strokeWidth=border[1],
            strokeStyle="SOLID",
            fillColor=None,
            fillStyle="NONE",
        ),
    )
    for i, (key, x1, y1, x2, y2, color, weight) in enumerate(rules, 1):
        page += _record(
            "POLY",
            key,
            dict(
                common,
                partId=part,
                zIndex=i,
                points=[{"x": x1, "y": y1 - top}, {"x": x2, "y": y2 - top}],
                closed=False,
                strokeColor=color,
                strokeWidth=weight,
                strokeStyle="SOLID",
                fillColor=None,
                fillStyle="NONE",
            ),
        )
    if mark:
        mark_x, mark_y, mark_width, mark_height = mark
        blob_id = hashlib.sha256(brand.content.encode()).hexdigest()
        page += _record(
            "OBJ",
            "brand",
            dict(
                common,
                partId=part,
                zIndex=len(rules) + 1,
                startX=mark_x,
                startY=mark_y - top,
                width=mark_width,
                height=mark_height,
                isMirror=False,
                fileName="brand.svg",
                content="blob:" + blob_id,
            ),
        )
        page += _record("DOCHEAD", None, {"docType": "BLOB", "uuid": "BLOB"})
        page += _record(
            "BLOB", blob_id, {"filename": "brand.svg", "content": brand.content}
        )
    additions[f"{folder}/{name}.esch2"] = page
    _extend(design, data, additions)
    return design._sheets[-1]


_LAYERS = {
    1: ("TOP", "Top Layer"),
    2: ("BOTTOM", "Bottom Layer"),
    3: ("TOP_SILK", "Top Silkscreen Layer"),
    4: ("BOT_SILK", "Bottom Silkscreen Layer"),
    5: ("TOP_SOLDER_MASK", "Top Solder Mask Layer"),
    6: ("BOT_SOLDER_MASK", "Bottom Solder Mask Layer"),
    7: ("TOP_PASTE_MASK", "Top Paste Mask Layer"),
    8: ("BOT_PASTE_MASK", "Bottom Paste Mask Layer"),
    9: ("TOP_ASSEMBLY", "Top Assembly Layer"),
    10: ("BOT_ASSEMBLY", "Bottom Assembly Layer"),
    11: ("OUTLINE", "Board Outline Layer"),
    13: ("DOCUMENT", "Document Layer"),
    14: ("MECHANICAL", "Mechanical Layer"),
    362: ("SUBSTRATE", "Dielectric"),
}


def add_board(project, page_size):
    design, data, stamp = _prepare(project)
    if design.pcb is not None:
        raise ValueError("Project already has a PCB")
    if not isinstance(page_size, str) or not page_size.strip():
        raise ValueError("Invalid board paper")
    uid = _id()
    board = design.board_uuid
    data["profile"]["pcbs"][uid] = {
        "uuid": uid,
        "title": "PCB1",
        "board": board,
        "parent_uuid": "",
        "source": "",
        "version": str(stamp),
        "updateTime": stamp,
    }
    data.setdefault(SDK_METADATA_KEY, {}).setdefault("boards", {})[uid] = {
        "paper": page_size
    }
    meta = {
        "title": "PCB1",
        "board": board,
        "parent": "",
        "source": "",
        "zIndex": None,
        "description": "",
    }
    text = _document("PCB", uid, meta, stamp)
    text += _record(
        "CANVAS",
        "CANVAS",
        {
            "originX": 0,
            "originY": 0,
            "unit": "mil",
            "gridXSize": 5,
            "gridYSize": 5,
            "snapXSize": 5,
            "snapYSize": 5,
            "altSnapXSize": 5,
            "altSnapYSize": 5,
            "gridType": "NONE",
            "multiGridType": "NONE",
            "multiGridRatio": 5,
            "highlightValue": 0.5,
            "layerBrightness": "NORMAL",
        },
    )
    for i, (kind, name) in _LAYERS.items():
        color = {1: "#ff0000", 2: "#0000ff"}.get(i, "#cccccc")
        text += _record(
            "LAYER",
            compact(["LAYER", i]),
            {
                "layerType": kind,
                "layerName": name,
                "use": i != 362,
                "show": i != 362,
                "locked": False,
                "activeColor": color,
                "inactiveColor": color,
                "activateTransparency": 1,
                "inactiveTransparency": 1,
            },
        )
    for z, i in enumerate((1, 362, 2), 1):
        dielectric = i == 362
        text += _record(
            "LAYER_PHYS",
            compact(["LAYER_PHYS", i]),
            {
                "material": "FR4" if dielectric else "",
                "thickness": (1.53 if dielectric else 0.035) / 0.0254,
                "permittivity": 4.3 if dielectric else 0,
                "lossTangent": 0,
                "isKeepIsland": not dielectric,
                "zIndex": z,
            },
        )
    for film, fields in (
        ("PASTE", {"testPointTopExpan": -1000, "testPointBotExpan": -1000}),
        (
            "SOLDER",
            {
                "viaTopExpan": -1000,
                "viaBotExpan": -1000,
                "testPointTopExpan": 2,
                "testPointBotExpan": 2,
            },
        ),
    ):
        context = dict(unit="mm", padTopExpan=0, padBotExpan=0, **fields)
        text += _record(
            "RULE",
            compact(["RULE", film, "pad_to_mask_clearance"]),
            {"ruleState": "DEFAULT", "ruleContext": context},
        )
    _extend(design, data, {"pcb/PCB1.epcb2": text})
    return design.pcb
