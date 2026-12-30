"""Compare detached placements of R1 on a synthetic 10 mm square board."""

import json
from functools import cache
from itertools import combinations
from math import isfinite

from coppertoys import planning, quality
from coppertoys.design import MIL, Design, outline
from coppertoys.layout_rules import LayoutRules
from shapely import LineString, box
from shapely.affinity import rotate

RULES = LayoutRules(
    track_min_mil=4,
    track_mil=5,
    track_clearance_mil=6,
    via_min_outer_mil=16,
    via_min_drill_mil=10,
    via_outer_mil=20,
    via_drill_mil=12,
    pour_clearance_mil=8,
    smd_connection="DIRECT",
    smd_gap_mil=6,
    smd_spoke_mil=6,
    pth_connection="DIRECT",
    pth_gap_mil=6,
    pth_spoke_mil=6,
)
PLUG = box(2, 0, 6, 2.8)
POWER = box(0, 2, 10, 3)
RETURN = box(0, 7, 10, 8)
SECTIONS = (
    {
        "id": "data",
        "layer": 1,
        "cut_mm": [(4.4, 2), (4.4, 8)],
        "kind": "pair",
        "nets": ["P", "N"],
        "widths_mm": [0.18, 0.18],
        "gap_mm": 0.16,
        "outer_mm": [0.12, 0.14],
        "source": "synthetic pair minimum B",
    },
    {
        "id": "control",
        "layer": 1,
        "cut_mm": [(6, 2), (6, 8)],
        "kind": "ordinary",
        "nets": ["CTRL"],
    },
)


def _demands(sections):
    return {
        s["id"]: (
            s["layer"],
            s["kind"],
            tuple(s.get("nets", ())),
            tuple(s.get("widths_mm") or ()),
            s.get("gap_mm"),
            tuple(s.get("outer_mm") or ()),
            s.get("source"),
        )
        for s in sections
    }


REQUIRED = _demands(SECTIONS)
OPTIONS = {
    "south": {"pose": (4, 4.4, 0)},
    "north": {"pose": (4, 3.7, 0)},
    "rotated": {"pose": (4, 4.4, 90)},
    "no height": {"pose": (4, 4.1, 0), "fixture_height": None},
}


def board():
    """The connector and resistor share a synthetic two-pad land pattern."""
    pcb = [
        ({"type": "DOCHEAD"}, {"docType": "PCB", "uuid": "pcb"}),
        (
            {"type": "POLY", "id": "outline"},
            {"layerId": 11, "path": ["R", 0, 0, 10 / MIL, 10 / MIL, 0, 0]},
        ),
    ]
    footprint = [({"type": "DOCHEAD"}, {"docType": "FOOTPRINT", "uuid": "fp"})]
    for pin, x in (("1", -0.4), ("2", 0.4)):
        footprint.append(
            (
                {"type": "PAD", "id": pin},
                {
                    "num": pin,
                    "layerId": 1,
                    "centerX": x / MIL,
                    "centerY": 0,
                    "padAngle": 0,
                    "specialPad": [],
                    "padOffsetX": 0,
                    "padOffsetY": 0,
                    "plated": False,
                    "hole": {"width": 0},
                    "defaultPad": {
                        "padType": "RECT",
                        "width": 0.4 / MIL,
                        "height": 1 / MIL,
                    },
                    "topSolderExpansion": 0,
                    "bottomSolderExpansion": 0,
                },
            )
        )
    for ref, y, nets in [("J1", 1, ("P", "N")), ("R1", 4, ("GND", "CTRL"))]:
        pcb.append(
            (
                {"type": "COMPONENT", "id": ref},
                {
                    "layerId": 1,
                    "x": 4 / MIL,
                    "y": -y / MIL,
                    "locked": ref == "J1",
                    "angle": 0,
                },
            )
        )
        for key, value in [("Designator", ref), ("Footprint", "fp")]:
            pcb.append(
                (
                    {"type": "ATTR", "id": ref + key},
                    {
                        "parentId": ref,
                        "key": key,
                        "value": value,
                        "keyVisible": False,
                        "valueVisible": False,
                    },
                )
            )
        for pin, net in zip(("1", "2"), nets, strict=True):
            uid = json.dumps(["PAD_NET", ref, pin, pin])
            pcb.append(({"type": "PAD_NET", "id": uid}, {"padNet": net}))
    return Design({"pcb": pcb, "fp": footprint})


def _evaluate(
    design, measured, *, fitted=("J1", "R1"), enclosure=True, fixture_height=2
):
    """The fixture sweeps inward from J1 at the board surface to y=2.8 mm."""
    sections = measured["requested"]
    missing = [row["section"] for row in measured["unresolved"]]
    failed = [row["section"] for row in measured["failed"]]
    if _demands(sections) != REQUIRED:
        missing.append("incomplete demand set")
    for a, b in combinations(sections, 2):
        if a["layer"] == b["layer"] and LineString(a["cut_mm"]).intersects(
            LineString(b["cut_mm"])
        ):
            missing.append("shared opening needs a joint allocation")
    metrics = {r["section"]: r["margin_mm"] for r in measured["evaluated"]}
    x, y, angle = design.pose("R1")
    shape = rotate(box(x - 0.6, y - 0.4, x + 0.6, y + 0.4), -angle, origin=(x, y))
    board_area = outline(design.doc)
    pads = design.pads("R1")
    if not board_area.covers(shape) or any(
        not board_area.covers(pad.copper) for pad in pads
    ):
        failed.append("board edge")
    for name, area in [("power", POWER), ("return", RETURN)]:
        if any(pad.copper.intersects(area) for pad in pads):
            failed.append(name)
    complete = set(fitted) == design.parts.keys()
    if not complete:
        missing.append("incomplete population")
    if enclosure is not True:
        missing.append("unconfirmed enclosure")
    if fixture_height is None:
        missing.append("unknown fixture height")
    elif (
        type(fixture_height) not in (int, float)
        or not isfinite(fixture_height)
        or fixture_height <= 0
    ):
        raise ValueError("Fixture height must be positive")
    access = None
    if enclosure is True and fixture_height is not None and complete:
        body = {
            "ref": "R1",
            "layer": 1,
            "shape": shape,
            "source": "synthetic R1 drawing A",
            "kind": "resistor",
        }
        access = quality.body_clearance(
            [body], {"plug perimeter": PLUG.exterior.coords}, minimum=0.2
        )
        metrics["plug"] = shape.distance(PLUG)
        if access["failed"] or shape.intersects(PLUG):
            failed.append("plug")
    return {
        "metrics": metrics,
        "missing": missing,
        "failed": failed,
        "channels": measured,
        "access": access,
        "parts": {ref: design.pose(ref) for ref in sorted(design.parts)},
    }


def compare(options=OPTIONS, sections=SECTIONS):
    source = board()
    sections = tuple(sections)

    @cache
    def candidate(pose):
        design = source.fork()
        design.place({"R1": pose}, movable={"R1"}, local=True)
        measured = planning.measure_channels(
            design, sections=sections, rules=RULES, reserved={1: POWER.union(RETURN)}
        )
        return design, measured

    candidates = {}
    for name, option in options.items():
        args = {k: v for k, v in option.items() if k != "pose"}
        candidates[name] = _evaluate(*candidate(tuple(option["pose"])), **args)
    comparison = quality.compare_candidates(
        candidates, maximize=["data", "control", "plug"]
    )
    return candidates, comparison


def main():
    candidates, comparison = compare()
    print("10 x 10 mm, top view, Y down. J1 fixed at (4, 1). No placement decision.")
    print("Top power y=2..3, return y=7..8. Cuts at x=4.4 and 6. Plug ends at y=2.8.")
    print("Option       R1 (x, y, deg)       Pair margin   CTRL margin  Plug gap (mm)")
    for name, row in candidates.items():
        m = row["metrics"]
        gap = f"{m['plug']:.2f}" if "plug" in m else "unknown"
        print(
            f"{name:12} {row['parts']['R1']!s:21} {m['data']:+.3f}         {m['control']:+.3f}       {gap}"
        )
    print(
        "More pair space competes with plug clearance. Other routes and probe access remain unverified."
    )
    print(json.dumps(comparison, indent=2))


if __name__ == "__main__":
    main()
