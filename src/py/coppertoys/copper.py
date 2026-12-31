"""Independent planar connectivity checks. All coordinates and widths in mm."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from itertools import pairwise
from typing import NamedTuple

from shapely import Point, STRtree, get_parts

from .design import MIL, Design, Pad, outline, poured_shapes, records, route_points
from .plane import document_planes, plane_shape
from .stackup import Stackup, land_layers, through_span


class CopperEvidenceError(ValueError):
    """A fill or readback is missing or no longer matches the board."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def _matches_source(saved, live):
    """getDocumentSource rounds native mil coordinates to four decimals."""
    if isinstance(saved, list):
        return (
            isinstance(live, list)
            and len(saved) == len(live)
            and all(_matches_source(a, b) for a, b in zip(saved, live))
        )
    if isinstance(saved, dict):
        return (
            isinstance(live, dict)
            and saved.keys() == live.keys()
            and all(_matches_source(v, live[k]) for k, v in saved.items())
        )
    if type(saved) in (int, float):
        return type(live) in (int, float) and abs(saved - live) <= 0.0001
    return saved == live


class UnsupportedCopper(ValueError):
    def __init__(self, gaps):
        self.gaps = gaps
        first = gaps[0]
        super().__init__(
            f"Unsupported copper-layer object {first['kind']} {first['id']} on layer {first['layer']}: {first['reason']}"
        )


def _solid_fill(row, *, tear=False):
    from shapely import Polygon, union_all

    from .design import path_points
    from .fab.paths import fill_groups, solid_paths

    if not isinstance(row.get("netName"), str) or not row["netName"]:
        raise ValueError("Expected a named copper net")
    paths = []
    for path, width in solid_paths(row, tear=tear):
        if path[0] == "CIRCLE":
            path = [*path[:3], path[3] + width / 2]
        paths.append(path)
    polygons = []
    for outer, *holes in fill_groups(paths):
        polygon = Polygon(
            path_points(paths[outer]), [path_points(paths[i]) for i in holes]
        )
        if not polygon.is_valid or not polygon.area:
            raise ValueError("Invalid fill polygon")
        polygons.append(polygon)
    return union_all(polygons)


def _conductive_contact(a, b):
    """Area overlap or a shared edge, excluding isolated point contacts."""
    return a.relate_pattern(b, "2********") or a.intersection(b).length > 1e-8


def _tear_targets(design):
    """Index the actual lands and strokes addressed by teardrop refs."""
    from shapely import LineString

    targets = {}

    def add(uid, net, lands):
        if uid in targets:
            raise ValueError("Ambiguous teardrop target")
        targets[uid] = (net, lands)

    for pad in design.pads():
        owner = design.parts[pad.ref][0] if pad.ref else ""
        add(
            owner + pad.local_id,
            pad.net,
            {layer: pad.land(layer) for layer in pad.layers},
        )
    for h, r in records(design.doc, "VIA"):
        shape = Point(r["centerX"] * MIL, -r["centerY"] * MIL).buffer(
            r["viaDiameter"] * MIL / 2
        )
        add(
            h["id"],
            r["netName"],
            {layer: shape for layer in land_layers(r, design.layers)},
        )
    for kind in ("LINE", "ARC"):
        for h, r in records(design.doc, kind):
            if r["layerId"] in design.layers:
                shape = LineString(route_points(r)).buffer(r["width"] * MIL / 2)
                add(h["id"], r["netName"], {r["layerId"]: shape})
    return targets


def fixed_copper(design, *, text=None):
    """Return fixed positive copper. A board cutout is handled by the outline."""
    shapes = {}
    gaps = []
    glyphs = None
    glyph_error = None
    targets = None
    for owner, doc in [
        ("", design.doc),
        *((ref, lib) for ref, (_, _, lib) in design.parts.items()),
    ]:
        for h, r in doc:
            layer, kind, uid = r.get("layerId"), h["type"], h.get("id")
            if layer not in design.layers and kind != "TEARDROP":
                if not owner and kind == "FILL" and r.get("netName") and layer != 12:
                    raise ValueError(f"Fill on disabled copper layer {uid}")
                continue
            if kind in {
                "COMPONENT",
                "LINE",
                "ARC",
                "POUR",
                "REGION",
                "LAYER",
                "ACTIVE_LAYER",
                "PAD",
            }:
                continue
            reason = "No verified contour"
            if kind in ("FILL", "TEARDROP") and not owner:
                try:
                    if (
                        type(layer) is not int
                        or layer not in design.layers
                        or not uid
                        or (layer, uid) in shapes
                    ):
                        raise ValueError("Ambiguous fill identity")
                    shape = _solid_fill(r, tear=kind == "TEARDROP")
                    if kind == "TEARDROP":
                        refs = r.get("refs")
                        if (
                            not isinstance(refs, list)
                            or not refs
                            or not all(isinstance(v, str) and v for v in refs)
                            or len(set(refs)) != len(refs)
                        ):
                            raise ValueError("Missing or ambiguous teardrop references")
                        if targets is None:
                            targets = _tear_targets(design)
                        for ref in refs:
                            net, lands = targets.get(ref, (None, {}))
                            if (
                                net != r["netName"]
                                or layer not in lands
                                or not _conductive_contact(shape, lands[layer])
                            ):
                                raise ValueError(f"Unverified teardrop target {ref}")
                except (TypeError, ValueError, IndexError) as error:
                    reason = str(error)
                else:
                    shapes[layer, uid] = r["netName"], shape
                    continue
            elif kind == "STRING" and not owner:
                from ._copper_text import text_shapes

                if glyphs is None and glyph_error is None:
                    try:
                        glyphs = text_shapes(design, text)
                    except ValueError as exc:
                        glyph_error = str(exc)
                if glyph_error:
                    reason = glyph_error
                elif (layer, uid) in shapes:
                    reason = "Ambiguous copper text identity"
                else:
                    shapes[layer, uid] = "", glyphs[layer, uid]
                    continue
            gaps.append(
                {
                    "kind": kind,
                    "id": uid,
                    "layer": layer,
                    "owner": owner,
                    "reason": reason,
                }
            )
    if gaps:
        raise UnsupportedCopper(gaps)
    return shapes


def _matches_pour_path(saved, live):
    """Pro may reverse a closed line contour while keeping the starting vertex."""
    if _matches_source(saved, live):
        return True
    if (
        not isinstance(saved, list)
        or not isinstance(live, list)
        or len(saved) != len(live)
    ):
        return False
    for a, b in zip(saved, live):
        if _matches_source(a, b):
            continue
        if (
            not isinstance(a, list)
            or len(a) < 9
            or len(a) % 2 != 1
            or a[2] != "L"
            or a[:2] != a[-2:]
        ):
            return False
        if any(type(v) not in (int, float) for v in a[:2] + a[3:]):
            return False
        reverse = (
            a[:3] + [v for i in range(len(a) - 4, 2, -2) for v in a[i : i + 2]] + a[:2]
        )
        if not _matches_source(reverse, b):
            return False
    return True


@dataclass(frozen=True)
class Trace:
    net: str
    layer: int
    width: float
    a: tuple
    b: tuple
    primitive_id: str | None = None


@dataclass(frozen=True)
class Via:
    net: str
    at: tuple
    diameter: float
    drill: float
    primitive_id: str | None = None
    unused: tuple[int, ...] = ()


class PlanGeometry(NamedTuple):
    """Unfilled geometry for planning only. Retains the four-item tuple API."""

    pads: list[Pad]
    traces: list[Trace]
    vias: list[Via]
    edge: object

    @property
    def evidence(self):
        return "plan"


@dataclass(frozen=True)
class CopperFinding:
    """Post-drill witnesses, one net, layer and board point per physical object.

    A disconnected pair locates separate fragments, including parts of the same
    primitive. This describes observed geometry, without applying a design rule.
    """

    code: str
    nets: tuple[str, ...]
    objects: tuple[str, ...]
    layers: tuple[int, ...]
    points_mm: tuple[tuple[float, float], ...]
    evidence: str


@dataclass
class CopperBoard:
    pads: list[Pad]
    traces: list[Trace]
    vias: list[Via]
    zones: list
    edge: object
    stackup: Stackup | None = None
    pour_ids: tuple[str, ...] = ()
    # All zones conduct, but only native POURs follow the copper zone rules.
    # Caller-supplied boards can identify those by layer and primitive ID.
    dynamic_pours: frozenset[tuple[int, str]] | None = dataclass_field(
        default=None, kw_only=True
    )

    _project_sha256: str | None = dataclass_field(
        default=None, init=False, repr=False, compare=False
    )
    _binding: tuple | None = dataclass_field(
        default=None, init=False, repr=False, compare=False
    )

    def _snapshot(self):
        # The primitives and Shapely geometries are immutable. Keep references,
        # avoiding geometry serialization or hashing in the connectivity loop.
        return (
            tuple(self.pads),
            tuple(self.traces),
            tuple(self.vias),
            tuple(self.zones),
            self.edge,
            self.stackup,
            self.pour_ids,
            self.dynamic_pours,
        )

    @property
    def evidence(self) -> str:
        """Source of physical shapes. Supplied boards have no readback binding.

        To run a what-if check, dataclasses.replace(board, traces=...) creates
        a caller-supplied board independent of the original evidence.
        """
        if self.pour_ids and len(self.pour_ids) != len(self.zones):
            raise CopperEvidenceError(
                "MISSING_COPPER", "Missing or extra physical fill"
            )
        if self._binding is None:
            return "supplied"
        origin, snapshot = self._binding
        if snapshot != self._snapshot():
            raise CopperEvidenceError(
                "STALE_COPPER", f"Stale {origin} copper evidence after geometry changes"
            )
        return origin

    @property
    def layers(self):
        return self.stackup.layers if self.stackup else (1, 2)

    @classmethod
    def from_project(cls, project, board=None, *, evidence=None):
        """Read a selected Board UUID and its own embedded footprint definitions."""
        if project.duplicates:
            raise ValueError("Duplicate project records")
        selected = project.board(board)
        pcb = selected.pcb
        docs = project.streams[pcb.atoms[0].path].documents()
        design = Design(docs)
        if evidence is None:
            result = cls.from_saved(design)
            result._project_sha256 = project.digest
            return result
        report = evidence.get("report", evidence)
        if "project_sha256" in report and report["project_sha256"] != project.digest:
            raise CopperEvidenceError(
                "STALE_COPPER", "Saved project differs from native evidence"
            )
        if report.get("board") != selected.title or report.get("pcb") != pcb.uuid:
            raise ValueError(f"Wrong Board for {selected.uuid}")
        result = cls.from_report(design, evidence)
        result._project_sha256 = project.digest
        return result

    @classmethod
    def from_report(cls, design: Design, evidence: dict):
        """Accept raw examine output or a native-check receipt and verify its binding."""
        from .native import design_digest, verified

        if "schema" in evidence or "sha256" in evidence:
            try:
                verified(evidence, "native-check/2")
            except ValueError as exc:
                raise CopperEvidenceError("STALE_COPPER", str(exc)) from exc
        report = evidence.get("report", evidence)
        if report.get("pcb") != design.doc[0][1]["uuid"]:
            raise ValueError("Mismatched board file")
        if "design_sha256" in report and report["design_sha256"] != design_digest(
            design.docs
        ):
            raise CopperEvidenceError(
                "STALE_COPPER", "Saved design differs from native evidence"
            )
        if "stackup" not in report or not isinstance(report["stackup"], dict):
            raise CopperEvidenceError("MISSING_COPPER", "Missing native stackup")
        if "copper" not in report or not isinstance(report["copper"], list):
            raise CopperEvidenceError("MISSING_COPPER", "Missing native copper fills")
        if not report.get("source") or not isinstance(report.get("components"), list):
            raise CopperEvidenceError(
                "MISSING_COPPER", "Incomplete native geometry evidence"
            )
        stack = Stackup.read(design.doc, report["stackup"])
        if design.stackup and design.stackup != stack:
            raise CopperEvidenceError("STALE_COPPER", "Different native stackup")
        if design.layers != stack.layers:
            raise CopperEvidenceError("STALE_COPPER", "Different layer order")
        result = cls.from_design(
            design, report["copper"], stackup=stack, _text=report.get("copperText")
        )
        result.verify_readback(design, report)
        result._binding = ("native", result._snapshot())
        return result

    @staticmethod
    def actual_pours(design, copper):
        """Join each native fill to its saved solid pour and restore the drawn edge."""
        widths = {}
        for h, r in records(design.doc, "POUR"):
            spec = r.get("pourType") or {}
            key = (r["layerId"], h["id"])
            if (
                key in widths
                or spec.get("pourType") != "SOLID"
                or not spec.get("fineness")
            ):
                raise ValueError(f"Unresolved solid pour {key}")
            widths[key] = spec["fineness"]
        if copper is None:
            raise CopperEvidenceError(
                "MISSING_COPPER", "Missing physical fill evidence"
            )
        seen = {(p["Layer"], p["PourPrimitiveId"]) for p in copper}
        if seen != widths.keys():
            raise CopperEvidenceError(
                "MISSING_COPPER",
                f"Actual copper does not cover each zone. Missing {sorted(widths.keys() - seen)}, extra {sorted(seen - widths.keys())}",
            )
        for p in copper:
            if not p.get("fills"):
                raise CopperEvidenceError(
                    "MISSING_COPPER", f"Missing physical fill {p['PourPrimitiveId']}"
                )
        return poured_shapes(copper, fineness_mil=widths)

    @staticmethod
    def _linked_fills(doc):
        pours = {h["id"]: r["layerId"] for h, r in records(doc, "POUR")}
        copper = []
        for h, r in records(doc, "POURED"):
            kind, key = json.loads(h["id"])
            if kind != "POURED" or key not in pours:
                continue
            copper.append(
                {
                    "Layer": pours[key],
                    "PourPrimitiveId": key,
                    "fills": [
                        {
                            "fill": f["fill"],
                            "width": f["strokeWidth"],
                            "path": f["path"],
                        }
                        for f in r.get("pourFill") or ()
                    ],
                }
            )
        return copper

    @classmethod
    def from_saved(cls, design: Design):
        """Read linked POURED caches. Orphan caches cannot supply live copper."""
        result = cls.from_design(design, cls._linked_fills(design.doc))
        result._binding = ("saved", result._snapshot())
        return result

    @classmethod
    def from_design(cls, b: Design, copper: list, *, stackup=None, _text=None):
        if b.needs_repour:
            raise CopperEvidenceError(
                "STALE_COPPER", "Reload the saved candidate after native repour"
            )
        stackup = stackup or b.stackup
        if not stackup and records(b.doc, "LAYER"):
            stackup = Stackup.read(b.doc)
        if stackup and b.layers != stackup.layers:
            raise ValueError("Layer order requires a matching stackup")
        fixed = fixed_copper(b, text=_text)
        pads, traces, vias, edge = cls._plan_geometry(b)
        nets = {
            (r["layerId"], h["id"]): r["netName"] for h, r in records(b.doc, "POUR")
        }
        dynamic_pours = frozenset(nets)
        shapes = cls.actual_pours(b, copper)
        for key, (net, shape) in fixed.items():
            if key in nets:
                raise ValueError("Ambiguous fixed copper source")
            nets[key] = net
            shapes[key] = shape
        for region in document_planes(b.doc).values():
            key = (region.layer_id, region.uuid)
            if key in nets or region.layer_id not in b.layers:
                raise ValueError("Ambiguous plane source")
            nets[key] = region.net_name
            shapes[key] = plane_shape(region)
        if any(not edge.buffer(0.01).covers(g) for g in shapes.values()):
            raise ValueError("Fill outside board")
        return cls(
            pads,
            traces,
            vias,
            [(nets[k], k[0], g) for k, g in shapes.items()],
            edge,
            stackup,
            tuple(key[1] for key in shapes),
            dynamic_pours=dynamic_pours,
        )

    @staticmethod
    def plan_geometry(b: Design):
        """Return pads, traces, vias and edge before repour. No inferred ground plane."""
        fixed_copper(b)
        return CopperBoard._plan_geometry(b)

    @staticmethod
    def _plan_geometry(b):
        b.keepouts()
        if any(r["layerId"] not in b.layers for _, r in records(b.doc, "POUR")):
            raise ValueError("Disabled pour layer")
        for h, r in b.doc:
            if (
                h["type"] in ("LINE", "ARC")
                and r["layerId"] not in b.layers
                and r.get("netName")
            ):
                raise ValueError(f"Route on disabled copper layer {h['id']}")
        for _, _, doc in b.parts.values():
            if records(doc, "VIA") or any(
                r.get("layerId") in b.layers
                for kind in ("LINE", "ARC", "POUR")
                for _, r in records(doc, kind)
            ):
                raise ValueError("Unsupported copper inside footprint")
        traces = [
            Trace(
                r["netName"],
                r["layerId"],
                r["width"] * MIL,
                (r["startX"] * MIL, -r["startY"] * MIL),
                (r["endX"] * MIL, -r["endY"] * MIL),
                h["id"],
            )
            for h, r in records(b.doc, "LINE")
            if r["layerId"] in b.layers
        ]
        for h, r in records(b.doc, "ARC"):
            if r["layerId"] in b.layers:
                traces.extend(
                    Trace(
                        r["netName"],
                        r["layerId"],
                        r["width"] * MIL,
                        a,
                        z,
                        h["id"] + f"/{i}",
                    )
                    for i, (a, z) in enumerate(pairwise(route_points(r)))
                )
        vias = []
        stack = b.via_stack
        for h, r in records(b.doc, "VIA"):
            through_span(r, stack, h["id"])
            land_layers(r, b.layers)
            vias.append(
                Via(
                    r["netName"],
                    (r["centerX"] * MIL, -r["centerY"] * MIL),
                    r["viaDiameter"] * MIL,
                    r["holeDiameter"] * MIL,
                    h["id"],
                    tuple(r.get("unusedInnerLayers", [])),
                )
            )
        edge = outline(b.doc)
        for h, r in records(b.doc, "FILL"):
            if r["layerId"] != 12:
                continue
            (path,) = r["path"]
            if (
                r.get("netName")
                or path[0] not in ("CIRCLE", "R")
                or r.get("fillStyle", "SOLID") != "SOLID"
            ):
                raise ValueError("Unsupported board cutout")
            from shapely import Polygon

            from .design import path_points

            edge = edge.difference(Polygon(path_points(path)))
        from shapely import Polygon

        pads = b.pads()
        for ref, (_, component, doc) in b.parts.items():
            for h, r in records(doc, "FILL"):
                if r["layerId"] != 12:
                    continue
                path = r["path"]
                if len(path) == 1:
                    path = path[0]
                if r.get("netName") or path[0] != "CIRCLE":
                    raise ValueError(f"Unsupported footprint cutout {ref}")
                _, x, y, radius = path
                at = b.footprint_pose(ref).point(x, y)
                center = Point(at.x, at.y)
                drill = center.buffer(radius * MIL, quad_segs=96)
                pads.append(
                    Pad(
                        "",
                        ref + "." + h["id"],
                        "",
                        b.layers,
                        center.coords[0],
                        Polygon(),
                        Polygon(),
                        drill,
                        False,
                        local_id=h["id"],
                    )
                )
        return PlanGeometry(pads, traces, vias, edge)

    def verify_readback(self, design: Design, report: dict):
        """Reject stale, incomplete, or differently addressed runtime geometry."""
        if self.stackup != Stackup.read(design.doc, report["stackup"]):
            raise ValueError("Stackup mismatch")
        from .native import parse_documents

        live = parse_documents(report["source"])[report["pcb"]]

        def selected(doc, kind):
            rows = [
                (h["id"], r)
                for h, r in records(doc, kind)
                if r.get("layerId") in self.layers or kind == "TEARDROP"
            ]
            if len(dict(rows)) != len(rows):
                raise CopperEvidenceError("STALE_COPPER", f"Duplicate {kind} source")
            return dict(rows)

        for kind in ("FILL", "TEARDROP", "STRING"):
            saved, current = selected(design.doc, kind), selected(live, kind)
            if saved.keys() != current.keys():
                raise CopperEvidenceError(
                    "STALE_COPPER", f"Runtime {kind} count mismatch"
                )
            for uid, r in saved.items():
                other = current[uid]
                # Pro serializes a single empty FILL reference as null on readback.
                # Preserve named references and every TEARDROP binding.
                if (
                    kind == "FILL"
                    and r.get("fillStyle") == "SOLID"
                    and r.get("refs") == [None]
                    and "refs" in other
                    and other["refs"] is None
                ):
                    other = dict(other, refs=[None])
                if kind == "STRING" and any(
                    not _matches_source(r.get(key), other.get(key))
                    for key in (
                        "x",
                        "y",
                        "angle",
                        "text",
                        "fontFamily",
                        "fontSize",
                        "strokeWidth",
                        "bold",
                        "italic",
                        "origin",
                        "mirror",
                        "reverse",
                        "expansion",
                    )
                ):
                    raise CopperEvidenceError(
                        "STALE_COPPER", f"Runtime STRING mismatch {uid}"
                    )
                if not _matches_pour_path(r.get("path"), other.get("path")) or any(
                    not _matches_source(r.get(k, default), other.get(k, default))
                    for k, default in (
                        ("layerId", None),
                        ("netName", None),
                        ("fillStyle", None),
                        ("width", 0),
                        ("isBridgingCopper", False),
                        ("networkList", []),
                        ("refs", None),
                    )
                ):
                    raise CopperEvidenceError(
                        "STALE_COPPER", f"Runtime {kind} mismatch {uid}"
                    )
        saved_planes, live_planes = document_planes(design.doc), document_planes(live)
        if saved_planes.keys() != live_planes.keys():
            raise CopperEvidenceError("STALE_COPPER", "Runtime plane region mismatch")
        for uid, plane in saved_planes.items():
            found = live_planes[uid]
            if (
                found.layer_id != plane.layer_id
                or found.net_name != plane.net_name
                or not _matches_pour_path(
                    [list(p) for p in plane.path], [list(p) for p in found.path]
                )
            ):
                raise CopperEvidenceError(
                    "STALE_COPPER", f"Runtime plane region mismatch {uid}"
                )
        for kind, fields in [
            ("LINE", ("startX", "startY", "endX", "endY", "width")),
            ("ARC", ("startX", "startY", "endX", "endY", "width", "angle")),
            ("VIA", ("centerX", "centerY", "viaDiameter", "holeDiameter")),
        ]:
            current = {h["id"]: r for h, r in records(live, kind)}
            saved = records(design.doc, kind)
            if len(current) != len(saved) or len(current) != len(records(live, kind)):
                changed = {h["id"] for h, _ in saved}.symmetric_difference(current)
                raise CopperEvidenceError(
                    "STALE_COPPER", f"Routing count mismatch {kind} {sorted(changed)}"
                )
            for h, r in saved:
                if h["id"] not in current:
                    raise CopperEvidenceError(
                        "STALE_COPPER", f"Missing runtime {kind} {h['id']}"
                    )
                found = current[h["id"]]
                if kind == "VIA":
                    through_span(found, self.stackup, h["id"])
                    if land_layers(found, self.layers) != land_layers(r, self.layers):
                        raise CopperEvidenceError(
                            "STALE_COPPER", f"Runtime via lands differ {h['id']}"
                        )
                if any(abs(found[k] - r[k]) > 0.0001 for k in fields) or any(
                    found.get(k) != r.get(k) for k in ("netName", "layerId", "viaType")
                ):
                    raise CopperEvidenceError(
                        "STALE_COPPER", "Runtime route mismatch " + h["id"]
                    )
        # Standalone holes are absent from the component pin enumeration.
        standalone = records(live, "PAD")
        by_id = {h["id"]: row for h, row in standalone}
        expected = records(design.doc, "PAD")
        if len(by_id) != len(standalone) or len(standalone) != len(expected):
            raise CopperEvidenceError(
                "STALE_COPPER", "Runtime standalone pad count mismatch"
            )
        for h, row in expected:
            other = by_id.get(h["id"])
            if other is None or any(
                not _matches_source(row.get(k), other.get(k))
                for k in (
                    "layerId",
                    "netName",
                    "num",
                    "centerX",
                    "centerY",
                    "padOffsetX",
                    "padOffsetY",
                    "padAngle",
                    "relativeAngle",
                    "hole",
                    "plated",
                    "defaultPad",
                    "specialPad",
                    "unusedInnerLayers",
                    "topSolderExpansion",
                    "bottomSolderExpansion",
                    "topPasteExpansion",
                    "bottomPasteExpansion",
                )
            ):
                raise CopperEvidenceError(
                    "STALE_COPPER", f"Runtime standalone pad mismatch {h['id']}"
                )
        # A raw examine result may predate digest receipts. Its live PCB still
        # contains both the pour definitions and the linked POURED cache.
        runtime = {h["id"]: row for h, row in records(live, "POUR")}
        saved = records(design.doc, "POUR")
        if len(runtime) != len(saved):
            raise CopperEvidenceError("STALE_COPPER", "Runtime pour count mismatch")
        cached = {c["PourPrimitiveId"]: c["fills"] for c in self._linked_fills(live)}
        fills = {c["PourPrimitiveId"]: c["fills"] for c in report["copper"]}
        for h, row in saved:
            key = h["id"]
            other = runtime.get(key)
            if (
                not other
                or not _matches_pour_path(row.get("path"), other.get("path"))
                or any(
                    not _matches_source(row.get(k), other.get(k))
                    for k in (
                        "netName",
                        "layerId",
                        "pourType",
                        "order",
                        "keepIsland",
                    )
                )
            ):
                raise CopperEvidenceError(
                    "STALE_COPPER", f"Runtime pour mismatch {key}"
                )
            if cached.get(key) != fills[key]:
                raise CopperEvidenceError(
                    "STALE_COPPER", f"Runtime fill mismatch {key}"
                )
        if len(design.parts) != len(report["components"]) or set(design.parts) != {
            c["Designator"] for c in report["components"]
        }:
            raise CopperEvidenceError("MISSING_COPPER", "Incomplete component coverage")
        pads = [p for p in self.pads if p.ref]
        for c in report["components"]:
            name = c["Designator"]
            owner, _, footprint = design.parts[name]
            if "Footprint" not in design.attrs[owner]:
                observed = c.get("Footprint")
                if (
                    not isinstance(observed, dict)
                    or observed.get("uuid") != footprint[0][1]["uuid"]
                ):
                    raise CopperEvidenceError(
                        "STALE_COPPER", "Runtime footprint mismatch " + name
                    )
            x, y, angle = design.pose(name)
            if (
                c["PrimitiveId"] != owner
                or c["Layer"] != design.parts[name][1]["layerId"]
                or math.dist((x, y), (c["X"] * MIL, -c["Y"] * MIL)) > 0.002
                or abs(math.remainder(c["Rotation"] - angle, 360)) > 0.001
            ):
                raise CopperEvidenceError(
                    "STALE_COPPER", "Runtime pose mismatch " + name
                )
            for p in c["pads"]:
                layers = self.layers if p["Layer"] == 12 else (p["Layer"],)
                match = next(
                    (
                        i
                        for i, a in enumerate(pads)
                        if p["PrimitiveId"] == c["PrimitiveId"] + a.local_id
                        and (a.ref, a.pin, a.net) == (name, p["PadNumber"], p["Net"])
                        and (
                            a.layers == layers
                            or (p["Layer"] == 12 and {1, 2} <= set(a.layers))
                        )
                        and math.dist(a.center, (p["X"] * MIL, -p["Y"] * MIL)) <= 0.002
                    ),
                    None,
                )
                if match is None:
                    raise CopperEvidenceError(
                        "STALE_COPPER",
                        "Runtime pad mismatch " + name + "." + p["PadNumber"],
                    )
                pads.pop(match)
        if pads:
            raise CopperEvidenceError("MISSING_COPPER", "Missing runtime pads")

    def walls(self):
        for p in self.pads:
            if p.plated and not p.hole.is_empty:
                yield p.net, p.hole, p.identity
        for i, v in enumerate(self.vias):
            if not v.net or not 0 < v.drill < v.diameter:
                raise ValueError("Invalid via")
            yield (
                v.net,
                Point(v.at).buffer(v.drill / 2, quad_segs=32),
                v.primitive_id or f"via:{i}",
            )

    def conductors(self, covered=None):
        """Yield connected planar fragments after routing the board and drilling it."""
        from shapely import union_all

        from .geometry import features

        _ = self.evidence
        objects = list(features(self))
        drills = [f for f in objects if f.kind == "hole"]
        holes = [f.geometry for f in drills]
        tree = STRtree(holes)
        for f in objects:
            if f.kind in ("hole", "opening"):
                continue
            g = f.geometry
            if (
                not g.is_valid
                or g.is_empty
                or not f.layers
                or not set(f.layers) <= set(self.layers)
            ):
                raise ValueError("Invalid geometry " + f.name)
            if not self.edge.covers(g):
                g = g.intersection(self.edge)
            indices = tree.query(g, predicate="intersects")
            if len(indices):
                g = g.difference(union_all([holes[i] for i in indices]))
            parts = [part for part in get_parts(g) if part.area > 0]
            if not parts:
                if f.kind == "track" and any(
                    n == f.net and hole.covers(f.geometry)
                    for n, hole, _ in self.walls()
                ):
                    if covered is not None:
                        covered.append(f.name)
                    continue
                raise ValueError(
                    f"No remaining copper {f.name} on {f.layers}, net {f.net!r}, "
                    f"area {f.geometry.area:.6g} mm2, on board {f.geometry.intersection(self.edge).area:.6g} mm2, "
                    f"drills {[drills[i].name for i in indices]}"
                )
            for layer in f.layers:
                for part in parts:
                    yield f.net, layer, part, f.name, f.kind

    def audit(self):
        """Connect planar fragments on positive contact and plated walls across their full span."""
        return self._audit(None)

    def audit_findings(self) -> tuple[CopperFinding, ...]:
        """Locate shorts, dangling endpoints, point contacts, breaks and isolated fills."""
        findings = []
        self._audit(findings)
        return tuple(findings)

    def connectivity(self):
        """Return the exact drilled fragments, contacts and component IDs from audit."""
        graph = {"contacts": [], "walls": {}}
        graph["audit"] = self._audit(None, graph)
        return graph

    def _audit(self, findings, graph=None):
        from shapely.ops import nearest_points

        covered = []
        items = list(self.conductors(covered))
        tree = STRtree([z[2] for z in items])
        parent = list(range(len(items)))
        origin = self.evidence if findings is not None else None

        def pair_finding(code, a, b):
            n, layer, g, tag, _ = a
            net, side, other, name, _ = b
            points = tuple(p.coords[0] for p in nearest_points(g, other))
            findings.append(
                CopperFinding(
                    code, (n, net), (tag, name), (layer, side), points, origin
                )
            )

        def single_finding(code, net, tag, layer, at):
            findings.append(
                CopperFinding(code, (net,), (tag,), (layer,), (tuple(at),), origin)
            )

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        shorts = []
        ends = []
        contacts = []
        closest = None
        for i, (n, layer, g, tag, kind) in enumerate(items):
            # Only pairs closer than the current minimum can affect the report.
            for j in tree.query(
                g,
                predicate="dwithin",
                distance=max(1e-8, closest[0]) if closest else self.edge.length,
            ):
                if j <= i:
                    continue
                net, side, other, name, _ = items[j]
                if layer != side:
                    continue
                if n != net or not n:
                    d = g.distance(other)
                    if d <= 1e-8:
                        shorts.append((tag, name))
                        if findings is not None:
                            pair_finding("SHORT", items[i], items[j])
                    pair = (d, tag, name, layer, i, int(j))
                    if closest is None or pair < closest:
                        closest = pair
                elif g.intersects(other):
                    if _conductive_contact(g, other):
                        parent[root(i)] = root(int(j))
                        if graph is not None:
                            graph["contacts"].append((i, int(j)))
                    else:
                        if findings is not None:
                            pair_finding("POINT_CONTACT", items[i], items[j])
                        contacts.append(
                            [
                                tag,
                                name,
                                layer,
                                list(
                                    g.intersection(other)
                                    .representative_point()
                                    .coords[0]
                                ),
                            ]
                        )
        walls = list(self.walls())
        wall_tree = STRtree([g for _, g, _ in walls])
        unplated = STRtree(
            [p.hole for p in self.pads if not p.plated and not p.hole.is_empty]
        )
        for n, hole, tag in walls:
            if (
                not self.edge.covers(hole)
                or len(wall_tree.query(hole, predicate="intersects")) != 1
                or len(unplated.query(hole, predicate="intersects"))
            ):
                raise ValueError("Interrupted plated wall " + tag)
            linked = []
            for j in tree.query(hole, predicate="intersects"):
                net, layer, g, name, _ = items[j]
                if g.intersection(hole.boundary).length < 1e-8:
                    continue
                if net != n:
                    shorts.append((tag, name))
                    if findings is not None:
                        pair_finding(
                            "SHORT", (n, layer, hole.boundary, tag, "wall"), items[j]
                        )
                else:
                    linked.append(int(j))
            if not {self.layers[0], self.layers[-1]} <= {items[i][1] for i in linked}:
                raise ValueError("Incomplete plated wall " + tag)
            if graph is not None:
                graph["walls"].setdefault(tag, []).extend(linked)
            for j in linked[1:]:
                parent[root(j)] = root(linked[0])
        if graph is not None:
            graph["fragments"] = items
            graph["components"] = [root(i) for i in range(len(items))]
        from .dangling import continues

        traces = {t.primitive_id or f"track:{i}": t for i, t in enumerate(self.traces)}
        exposed = defaultdict(list)
        for i, t in enumerate(self.traces):
            if not t.net:
                raise ValueError("Invalid trace")
            tag = t.primitive_id or f"track:{i}"
            for at, back in ((t.a, t.b), (t.b, t.a)):
                pt = Point(at)
                if any(
                    walls[j][0] == t.net
                    for j in wall_tree.query(pt, predicate="covered_by")
                ):
                    continue
                for j in tree.query(pt, predicate="dwithin", distance=0.003):
                    n, side, _, name, kind = items[j]
                    if n != t.net or side != t.layer or name == tag:
                        continue
                    if kind != "track" or continues(
                        at, back, traces[name].a, traces[name].b, 0.003
                    ):
                        break
                else:
                    exposed[t.net, t.layer, at].append((i, tag))
        for (net, layer, at), sources in exposed.items():
            ends.append((net, sources[0][0], at))
            if findings is not None:
                names = tuple(sorted(tag for _, tag in sources))
                count = len(names)
                findings.append(
                    CopperFinding(
                        "OPEN_END",
                        (net,) * count,
                        names,
                        (layer,) * count,
                        (tuple(at),) * count,
                        origin,
                    )
                )
        groups = defaultdict(lambda: defaultdict(list))
        for i, (n, _, _, _, _) in enumerate(items):
            if n:
                groups[n][root(i)].append(i)
        islands = []
        opens = {}
        for net, components in groups.items():
            parts = list(components.values())
            for group in parts:
                if all(items[i][4] == "pour" for i in group):
                    islands.append((net, [items[i][3] for i in group]))
                    if findings is not None:
                        for i in group:
                            _, layer, shape, tag, _ = items[i]
                            single_finding(
                                "ISOLATED_FILL",
                                net,
                                tag,
                                layer,
                                shape.representative_point().coords[0],
                            )
            if len(parts) > 1:
                opens[net] = [[items[i][3] for i in group] for group in parts]
                if findings is not None:
                    # Pick a nearest pair across each split. The two layers
                    # remain explicit even if their projected points coincide.
                    for a, b in pairwise(parts):
                        _, i, j = min(
                            (items[i][2].distance(items[j][2]), i, j)
                            for i in a
                            for j in b
                        )
                        pair_finding("DISCONNECTED", items[i], items[j])
        where = None
        if closest:
            d, a, b, layer, i, j = closest
            where = {
                "mm": d,
                "layer": layer,
                "objects": [a, b],
                "points": [
                    list(p.coords[0]) for p in nearest_points(items[i][2], items[j][2])
                ],
            }
        openings = [p for p in self.pads if not p.opening.is_empty]
        mask = STRtree([p.opening for p in openings])
        nearest = min(
            (
                (
                    openings[j].opening.distance(Point(v.at)) - v.diameter / 2,
                    i,
                    openings[j].identity,
                )
                for i, v in enumerate(self.vias)
                for j in mask.query_nearest(Point(v.at))
            ),
            default=None,
        )
        return {
            "shorts": shorts,
            "disconnected": opens,
            "open_ends": ends,
            "isolated_fills": islands,
            "closest_gap": closest[:3] if closest else None,
            "minimum": where,
            "point_contacts": contacts,
            "inside_drill": covered,
            "via_to_mask": nearest,
        }


def violation_delta(before, after):
    """Explain native DRC list differences without changing the strict reopen check.

    Only the display index and row order are ignored when matching. Retain
    multiplicity, unknown fields, full coordinates and both object identities.
    """

    def bucket(rows):
        groups = defaultdict(list)
        for row in rows:
            key = json.dumps(
                {k: v for k, v in row.items() if k != "globalIndex"},
                sort_keys=True,
                allow_nan=False,
            )
            groups[key].append(row)
        return groups

    def extra(left, right):
        return [
            row for key, rows in left.items() for row in rows[len(right.get(key, ())) :]
        ]

    a, b = bucket(before), bucket(after)
    removed, added = extra(a, b), extra(b, a)
    return {
        "removed": removed,
        "added": added,
        "reordered_only": before != after and not (removed or added),
    }


def reopen_delta(design: Design, saved: dict, reopened: dict) -> dict:
    """Compare independent native readings. Leave numeric tolerances to the recipe."""
    from .native import verified

    for reading in (saved, reopened):
        if "schema" in reading or "sha256" in reading or "report" in reading:
            verified(reading, "native-check/2")
    a, b = [r.get("report", r) for r in (saved, reopened)]
    if not a["session"] or not b["session"] or a["session"] == b["session"]:
        raise ValueError("Independent reopen required")
    for report in (a, b):
        CopperBoard.from_report(design, report)
    changes = [
        key
        for key in (
            "project",
            "board",
            "pcb",
            "sheets",
            "components",
            "pcbNetlist",
            "rules",
            "stackup",
            "version",
        )
        if a[key] != b[key]
    ]
    for field in ("totalCount", "state", "failedItems", "violations"):
        if a["drc"][field] != b["drc"][field]:
            changes.append("drc." + field)
    left, right = (CopperBoard.actual_pours(design, r["copper"]) for r in (a, b))
    if left.keys() != right.keys():
        raise ValueError("Pours differ on reopen")
    return {
        "changed": changes,
        "violations": violation_delta(a["drc"]["violations"], b["drc"]["violations"]),
        "fills": [
            {
                "layer": k[0],
                "id": k[1],
                "delta_mm2": g.symmetric_difference(right[k]).area,
            }
            for k, g in left.items()
        ],
    }


def copper_issues(audit):
    """Separate demonstrated physical failures from missing evidence."""
    failed, missing = [], []
    for key in (
        "shorts",
        "disconnected",
        "open_ends",
        "isolated_fills",
        "point_contacts",
        "inside_drill",
    ):
        value = audit.get(key) if isinstance(audit, dict) else None
        if not isinstance(value, dict if key == "disconnected" else list):
            missing.append(key)
        elif value:
            failed.append(key)
    return failed, missing
