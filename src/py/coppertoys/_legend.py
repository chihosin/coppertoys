"""Read board STRINGs against the registered ink on each physical face."""

import hashlib
import math
from copy import deepcopy
from functools import cache, partial
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

from ._assessment import assessment, digest
from .eprj3 import Project, decode, inventory
from .fab import LAYERS, Item
from .fab.paths import MIL, Pose
from .fab.typeface import silk_match, silk_paths
from .native import read_check, verified

_SIDES = {3: "top", 4: "bottom"}
_GEOMETRY = ("layerId", "text", "x", "y", "angle", "origin", "fontFamily", "fontSize")
_FLAGS = ("bold", "italic", "mirror", "reverse")


def _strings(doc):
    strings = {}
    for head, row in doc:
        if head["type"] != "STRING" or row.get("layerId") not in _SIDES:
            continue
        key = head.get("id")
        if not key or key in strings:
            raise ValueError("Missing or duplicate board STRING identity")
        strings[key] = row
    return strings


def verify_strings(project, report, *, strict=True):
    """Bind each physical label to the saved and native STRING geometry."""
    from .copper import _matches_source
    from .native import parse_documents

    if project.duplicates:
        raise ValueError("Duplicate project records")
    if not report.get("source"):
        raise ValueError("Missing native board source")
    pcb = project.board().pcb
    saved = _strings((a.header, a.body) for a in pcb.atoms)
    docs = parse_documents(report["source"])
    if pcb.uuid not in docs:
        raise ValueError("Missing PCB in native board source")
    live = _strings(docs[pcb.uuid])
    if saved.keys() != live.keys():
        raise ValueError("Stale board text in native evidence")
    gaps = {}
    targets = {}
    for key, row in saved.items():
        other = live[key]
        for field in (*_GEOMETRY, "strokeWidth", "expansion", *_FLAGS):
            if field in _FLAGS:
                a, b = row.get(field, False), other.get(field, False)
                if a and field not in other:
                    gaps[key] = f"Missing STRING flag {field}"
                    continue
                if a not in (0, 1) or b not in (0, 1):
                    gaps[key] = f"Unsupported STRING flag {field}"
                    continue
                a, b = bool(a), bool(b)
            else:
                a, b = row.get(field), other.get(field)
                if a is None or b is None:
                    if field in _GEOMETRY or a != b:
                        gaps[key] = f"Missing STRING field {field}"
                    continue
            if not _matches_source(a, b):
                raise ValueError(f"Stale board text {key} in native evidence: {field}")
        if key not in gaps:
            target = tuple(row[k] for k in _GEOMETRY) + tuple(
                bool(row.get(k)) for k in ("bold", "italic", "reverse")
            )
            previous = targets.setdefault(target, key)
            if previous != key:
                gaps[previous] = gaps[key] = "Coincident labels share a single target"
    if strict and gaps:
        raise ValueError(f"Unverified board text: {gaps}")
    return gaps


def _pose(row):
    at = Pose().point(row["x"], row["y"])
    return Pose(at.x, at.y, row["angle"])


def _measure(side, item, ink, pose=None):
    label = {"side": side, "id": item.source, "text": item.label}
    if ink is None:
        return dict(label, reason="Missing or empty silk film")
    if pose is not None and side == "bottom":
        pose = Pose(pose.x, pose.y, -pose.angle)
    sample = silk_match(item.paths, ink, reflection=pose)
    if pose is not None:
        direct, reflected = sample["iou"], sample["reflected"]["iou"]
        if math.isclose(sample["symmetry_iou"], 1) or math.isclose(direct, reflected):
            sample["direction"] = "unverified"
        elif reflected > direct:
            sample["direction"] = "likely_reflected"
        else:
            sample["direction"] = "readable"
    return {**label, **sample}


def strict_labels(view, archive, silk_font, font_hash, layers, conflicts, *, pcb=None):
    """Preserve strict artwork's existing label and refusal records."""
    labels = []
    unsupported = list(view.silk_issues)
    if silk_font:
        from .artwork import film_geometry

        strings = {a.key[2]: a.body for a in pcb.of("STRING")} if pcb else {}
        for layer, side in _SIDES.items():
            targets = [
                x for x in view.layers.get(LAYERS[layer], ()) if x.kind == "silk_target"
            ]
            if not targets:
                continue
            ink = None
            if "silk" in layers[side]["areas"]:
                ink = film_geometry(archive, side, "silk")
            for item in targets:
                pose = _pose(strings[item.source]) if pcb else None
                label = _measure(side, item, ink, pose)
                if label.get("direction") != "likely_reflected":
                    for key in ("direction", "reflected", "symmetry_iou"):
                        label.pop(key, None)
                (unsupported if "reason" in label else labels).append(label)
        if not labels and not unsupported and not conflicts:
            raise ValueError("No board labels for the supplied font")
        if hashlib.sha256(silk_font.read_bytes()).hexdigest() != font_hash:
            raise ValueError("Silk font changed during review")
    return labels, unsupported


def _ink(archive, layer):
    from .artwork import gerber_geometry
    from .fab.films import Layer
    from .native_films import _LAYER_FILMS, EasyEDAError, _gerber

    side = _SIDES[layer]
    spec = _LAYER_FILMS[side]["silk"]
    expected = Layer(
        LAYERS[layer],
        spec[0].rsplit(".", 1)[1],
        "Legend,Top" if layer == 3 else "Legend,Bot",
        "SILKSCREEN",
        side.upper(),
    )
    with ZipFile(archive) as z:
        count = z.namelist().count(spec[0])
        if not count:
            return None
        if count != 1:
            raise ValueError("Expected one native silk film")
        try:
            film, _ = _gerber(z, spec, expected_layer=expected)
        except EasyEDAError as exc:
            if "no graphical objects" not in str(exc):
                raise
            return None
    return gerber_geometry(film)


def _outcomes(sample, minimum):
    if "reason" in sample:
        return (
            dict(sample, status="unresolved"),
            {
                "status": "unresolved",
                "direction": "unverified",
                "reason": sample["reason"],
            },
        )
    glyph = dict(sample)
    reflected = glyph.pop("reflected")
    symmetry = glyph.pop("symmetry_iou")
    orientation = glyph.pop("direction")
    direction = {
        "reflected": reflected,
        "symmetry_iou": symmetry,
        "status": "unresolved",
        "direction": "unverified",
    }
    if minimum is None:
        reason = "Missing minimum silk IoU"
        return dict(glyph, status="unresolved", reason=reason), dict(
            direction, reason=reason
        )
    matched = glyph["iou"] >= minimum
    glyph["status"] = "measured" if matched else "failed"
    if not matched:
        glyph["reason"] = "Printed glyph mismatch"
    if math.isclose(symmetry, 1):
        direction["reason"] = "Symmetric or indistinguishable glyphs"
    elif max(glyph["iou"], reflected["iou"]) < minimum:
        direction["reason"] = "Neither orientation matches"
    elif orientation == "unverified":
        direction["reason"] = "Indistinguishable orientation scores"
    elif orientation == "likely_reflected":
        direction.update(
            status="failed",
            direction="likely_reflected",
            reason="Reflected target matches better than the physical reading side",
        )
    else:
        direction.update(status="measured", direction="readable")
    return glyph, direction


def _printed(doc, ink, font, minimum, gaps):
    for head, row in doc:
        layer = row.get("layerId")
        if layer not in _SIDES or head["type"] not in ("IMAGE", "STRING"):
            continue
        key, side = head["id"], _SIDES[layer]
        subject = {"objects": [key], "layer": layer, "side": side, "id": key}
        if head["type"] == "IMAGE":
            yield dict(
                subject, check="glyph", status="unresolved", reason="unsupported IMAGE"
            )
            continue
        subject.update(
            text=row["text"],
            origin=row.get("origin"),
            angle=row.get("angle"),
        )
        if row.get("x") is not None and row.get("y") is not None:
            subject["xy"] = Pose().point(row["x"], row["y"])[:2]
        try:
            if key in gaps:
                raise ValueError(gaps[key])
            if font is None:
                raise ValueError("Missing silk font")
            pose = _pose(row)
            paths = silk_paths(font, row, pose)
        except (ValueError, KeyError, ImportError) as exc:
            sample = {"reason": str(exc)}
        else:
            item = Item(key, "silk_target", paths, label=row["text"])
            sample = _measure(side, item, ink(layer), pose)
        glyph, direction = _outcomes(sample, minimum)
        yield {**subject, **glyph, "check": "glyph"}
        yield {**subject, **direction, "check": "direction"}


def _reading_bounds(row):
    """Search window in board mm. Its size does not predict the glyph outline."""
    angle = row.get("angle")
    if row.get("origin") != "CENTER_MIDDLE" or angle not in (0, 90, 180, 270):
        return None
    size = row.get("fontSize")
    if type(size) not in (int, float) or size <= 0 or not math.isfinite(size):
        return None
    if row.get("x") is None or row.get("y") is None:
        return None
    anchor = _pose(row)
    dx, dy = (len(row["text"]) + 1) * size * MIL / 2, size * MIL
    if anchor.angle in (90, 270):
        dx, dy = dy, dx
    return (anchor.x - dx, anchor.y - dy, anchor.x + dx, anchor.y + dy)


class _ReadingGap(ValueError):
    """A pair cannot be compared on an otherwise valid export."""


def _reading_windows(strings, layer):
    from shapely import Point, STRtree, box

    windows = []
    for row in strings.values():
        if row["layerId"] != layer:
            continue
        if bounds := _reading_bounds(row):
            windows.append(box(*bounds))
        elif row.get("x") is not None and row.get("y") is not None:
            windows.append(Point(Pose().point(row["x"], row["y"])[:2]))
    return STRtree(windows)


def _relative_ink(back, front, ink, windows):
    from shapely import box
    from shapely.affinity import rotate, scale, translate

    from .artwork import _ARC_ERROR

    def crop(row):
        image = ink(row["layerId"])
        if image is None:
            raise _ReadingGap("Missing or empty silk film")
        window = box(*_reading_bounds(row))
        sample = image.intersection(window)
        if not sample.area:
            raise _ReadingGap("Missing ink at STRING anchor")
        if window.boundary.intersects(sample):
            raise _ReadingGap("Clipped or touching ink")
        owners = windows(row["layerId"]).query(sample, predicate="intersects")
        if len(owners) != 1:
            raise _ReadingGap("Ink overlaps multiple STRING windows")
        pose = _pose(row)
        return translate(sample, -pose.x, -pose.y)

    def matches(a, b):
        tolerance = 2 * _ARC_ERROR
        return a.buffer(tolerance).covers(b) and b.buffer(tolerance).covers(a)

    reference, opposite = crop(front), crop(back)
    upright = rotate(reference, front["angle"], origin=(0, 0))
    if matches(upright, scale(upright, xfact=-1)):
        raise _ReadingGap("Symmetric reference ink")
    physical = scale(opposite, xfact=-1, origin=(0, 0))

    def iou(sample):
        return reference.intersection(sample).area / reference.union(sample).area

    a, b = iou(physical), iou(opposite)
    direct = a > b
    if (
        math.isclose(a, b)
        or matches(reference, physical) != direct
        or matches(reference, opposite) == direct
    ):
        raise _ReadingGap("No unique unscaled ink match")
    return {
        "physical_iou": a,
        "opposite_iou": b,
        "relation": "physical_reads_closer" if direct else "opposite_reads_closer",
    }


def _check_pair(back, front, result, gaps, directions):
    for uid in result["objects"]:
        if uid in gaps:
            raise _ReadingGap(gaps[uid])
    fields = (
        "text",
        "fontFamily",
        "fontSize",
        "angle",
        "origin",
        "strokeWidth",
        "bold",
    )
    if any(back.get(k) != front.get(k) for k in fields):
        raise _ReadingGap("Different STRING content, font, scale, stroke or pose")
    if not result["bounds"] or any(
        r.get("reverse") or r.get("italic") or r.get("expansion") for r in (back, front)
    ):
        raise _ReadingGap("Unsupported STRING transform or style")
    if back["fontFamily"] == "default":
        text, stroke = back["text"], back.get("strokeWidth")
        if (
            back.get("bold")
            or not text.strip()
            or not text.isascii()
            or not text.isprintable()
        ):
            raise _ReadingGap("Unsupported built-in text")
        if type(stroke) not in (int, float) or not math.isfinite(stroke) or stroke <= 0:
            raise _ReadingGap("Missing or invalid built-in stroke width")
    else:
        for uid in result["objects"]:
            if directions[uid]["direction"] == "unverified":
                raise _ReadingGap(directions[uid]["reason"])


def _reading_rows(doc, controls, ink, gaps, version, rows):
    from .native_films import _LAYER_FILMS

    strings = _strings(doc)
    windows = cache(partial(_reading_windows, strings))
    directions = {r["id"]: r for r in rows if r["check"] == "direction"}
    for key, ref in controls.items():
        if (
            strings.get(key, {}).get("layerId") != 4
            or strings.get(ref, {}).get("layerId") != 3
        ):
            raise ValueError("Expected bottom and top board STRING IDs")
        back, front = strings[key], strings[ref]
        result = {
            "check": "reading_control",
            "objects": [key, ref],
            "side": "bottom",
            "layer": 4,
            "raw_mirror": back.get("mirror"),
            "member": _LAYER_FILMS["bottom"]["silk"][0],
            "bounds": _reading_bounds(back),
            "reference_member": _LAYER_FILMS["top"]["silk"][0],
            "reference_bounds": _reading_bounds(front),
            "reference_raw_mirror": front.get("mirror"),
            "direction": "unverified",
        }
        try:
            _check_pair(back, front, result, gaps, directions)
            comparison = _relative_ink(back, front, ink, windows)
        except _ReadingGap as exc:
            yield dict(result, status="unresolved", reason=str(exc))
        else:
            yield dict(result, status="review", **comparison)

    paired = set(controls) | set(controls.values())
    yield from _reading_groups(strings, paired, version, gaps)


def _reading_groups(strings, paired, version, gaps):
    from .native_films import _LAYER_FILMS

    groups = {}
    for key, row in strings.items():
        if key in paired:
            continue
        layer, raw = row["layerId"], row.get("mirror")
        side, font, angle = _SIDES[layer], row.get("fontFamily"), row.get("angle")
        bounds = _reading_bounds(row)
        risk = (
            version == "4.1.148"
            and layer == 4
            and raw == 1
            and font == "default"
            and bounds is not None
            and not any(row.get(k) for k in ("bold", "italic", "reverse", "expansion"))
            and key not in gaps
        )
        group = groups.setdefault(
            (layer, raw, font, angle, risk),
            {
                "check": "reading_group",
                "objects": [],
                "side": side,
                "layer": layer,
                "raw_mirror": raw,
                "font_family": font,
                "angle": angle,
                "member": _LAYER_FILMS[side]["silk"][0],
                "crops": {},
                "status": "review" if risk else "unresolved",
                "risk": "observed_reversal" if risk else "unverified",
                "direction": "unverified",
                "reason": "No paired STRING reference",
            },
        )
        group["objects"].append(key)
        group["crops"][key] = bounds
    yield from groups.values()


def _font_bytes(path):
    if path is not None and path.is_file():
        return path.read_bytes()
    return None


def inspect_legend(
    manifest,
    check,
    films,
    *,
    labels=None,
    silk_font=None,
    minimum_silk_iou=None,
    reading_controls=None,
):
    """Compare board STRINGs with an independent inventory and native silk films.

    Supply repeated {layer, text} entries, a static monospaced font and an
    agreed IoU in (0, 1]. Missing expectations leave inventory unresolved.
    A matched silhouette alone cannot establish its physical reading direction.

    Supply {bottom_id: top_id} for relative ink comparisons or {} for unpaired
    review. Only the independent static face can verify absolute direction.
    """
    from .delivery import verify_bundle
    from .quality import silk_inventory

    if minimum_silk_iou is not None and (
        type(minimum_silk_iou) not in (int, float) or not 0 < minimum_silk_iou <= 1
    ):
        raise ValueError("Expected minimum silk IoU in (0, 1]")
    if reading_controls is not None:
        if not isinstance(reading_controls, dict) or not all(
            isinstance(uid, str) and uid
            for pair in reading_controls.items()
            for uid in pair
        ):
            raise ValueError("Expected a mapping of bottom to top STRING IDs")
        reading_controls = reading_controls.copy()
    manifest, check, films = map(Path, (manifest, check, films))
    labels = deepcopy(labels)
    project = Project.read(manifest)
    proof = read_check(check, project)
    receipt = verified(decode((films / "receipt.json").read_bytes()), "native-films/2")
    report = verify_bundle(manifest, check, films)
    if report != proof["report"] or proof["sha256"] != receipt["check_sha256"]:
        raise ValueError("Changed inspection inputs")
    archive = BytesIO((films / "gerber.zip").read_bytes())
    if hashlib.sha256(archive.getvalue()).hexdigest() != receipt["files"]["gerber.zip"]:
        raise ValueError("Changed export gerber.zip")
    board = project.board()
    design = SimpleNamespace(doc=[(a.header, a.body) for a in board.pcb.atoms])
    gaps = verify_strings(project, report, strict=False)
    font = Path(silk_font) if silk_font is not None else None
    face = _font_bytes(font)
    evidence = {
        "project_sha256": project.digest,
        "board": board.uuid,
        "pcb": board.pcb.uuid,
        "check_sha256": proof["sha256"],
        "films_sha256": receipt["sha256"],
        "gerber_sha256": receipt["files"]["gerber.zip"],
        "silk_font_sha256": hashlib.sha256(face).hexdigest()
        if face is not None
        else None,
        "minimum_silk_iou": minimum_silk_iou,
        "labels_sha256": digest(labels) if labels is not None else None,
    }
    saved = silk_inventory(design, expected=labels)
    counts = {"check": "inventory", "status": "measured", "expected": saved["expected"]}
    if not labels:
        counts.update(
            status="unresolved", reason="Missing independent label expectations"
        )
    elif saved["missing"]:
        counts.update(
            status="failed", reason="Missing expected labels", missing=saved["missing"]
        )
    rows = [counts]
    ink = cache(partial(_ink, archive))
    rows.extend(
        _printed(
            design.doc,
            ink,
            BytesIO(face) if face is not None else None,
            minimum_silk_iou,
            gaps,
        )
    )
    if reading_controls is not None:
        evidence.update(
            project=report.get("project"),
            session=report.get("session"),
            version=report.get("version"),
            reading_controls_sha256=digest(reading_controls),
        )
        rows.extend(
            _reading_rows(
                design.doc, reading_controls, ink, gaps, report.get("version"), rows
            )
        )
    if not saved["strings"]:
        rows.append(
            {"check": "glyph", "status": "unresolved", "reason": "No board strings"}
        )
    requested = [
        {k: row[k] for k in ("check", "objects", "layer") if k in row} for row in rows
    ]
    if (
        inventory(manifest.parent) != project.files
        or verify_bundle(manifest, check, films) != report
        or decode((films / "receipt.json").read_bytes()) != receipt
        or decode(check.read_bytes()) != proof
        or _font_bytes(font) != face
    ):
        raise ValueError("Changed inspection inputs")
    return dict(assessment(evidence, requested, rows), inventory=saved)
