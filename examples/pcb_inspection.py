"""Run a synthetic process and bypass review, or inspect a verified native bundle."""

import argparse
import itertools
import json
from pathlib import Path

from coppertoys import Project, delivery, inspection, native, profiles, quality
from coppertoys.copper import CopperBoard, Trace, Via
from coppertoys.design import Pad
from coppertoys.dfm import inspect_layers
from shapely import LineString, Polygon, box


def synthetic():
    def pad(ref, pin, net, x, y):
        g = box(x - 0.1, y - 0.1, x + 0.1, y + 0.1)
        return Pad(ref, pin, net, (1,), (x, y), g, g, Polygon(), False)

    points = [(1, 1), (5, 1), (5, 1.25), (1, 1.25)]
    image = LineString(points).buffer(0.1)
    tracks = [
        Trace("S", 1, 0.2, a, b, f"arm{i}")
        for i, (a, b) in enumerate(itertools.pairwise(points))
    ]
    coupon = CopperBoard([], tracks, [], [], box(0, 0, 6, 4))
    profile = {
        "id": "slit",
        "vendor": "fixture",
        "service": "coupon",
        "source": "https://example.org/fixture",
        "revision": "A",
        "units": "mm",
        "finish": "test",
        "mask": "test",
        "routing": "mill",
        "layers": {layer: {"role": "outer", "oz": 1} for layer in (1, 2)},
        "rules": [{"check": "gap", "minimum": 0.25, "relation": "same", "layer": 1}],
    }
    result = inspect_layers(coupon, {1: {"copper": image}}, [], profile)
    board = CopperBoard(
        [
            pad("U1", "1", "V", 1, 1),
            pad("C1", "1", "V", 2, 1),
            pad("C1", "2", "G", 2, 2),
        ],
        [
            Trace("V", 1, 0.15, (1, 1), (2, 1), "supply"),
            Trace("G", 1, 0.15, (2, 2), (2, 5), "return"),
        ],
        [Via("G", (2.5, 2), 0.4, 0.2, "near"), Via("G", (2, 5), 0.4, 0.2, "far")],
        [("G", 2, box(1, 1, 4, 6))],
        box(0, 0, 6, 7),
    )
    paths = quality.bypass_paths(
        board,
        [
            {
                "load": "U1.1",
                "supply": "C1.1",
                "ground": "C1.2",
                "net": "V",
                "reference": "G",
                "layer": 2,
            }
        ],
        fitted={"U1", "C1"},
        via_length=1.6,
    )
    # The centerline turns by 45 degrees inside the pad. The same-net
    # fill covers the gap between the diagonal stroke and the left edge.
    land = box(-0.5, -0.4, 0.5, 0.4)
    entry = CopperBoard(
        [Pad("J1", "2", "S", (1,), (0, 0), land, land, Polygon(), False)],
        [
            Trace("S", 1, 0.2, (-1.45, -1), (-0.45, 0), "diagonal"),
            Trace("S", 1, 0.2, (-0.45, 0), (0, 0), "entry"),
        ],
        [],
        [("S", 1, box(-0.92, -0.4, -0.4, 0.1))],
        box(-2, -2, 2, 2),
    )
    return {
        "pad_notches": quality.pad_notches(entry),
        "gap": result["failed"],
        "bypass": paths["evaluated"],
        "vias": quality.route_inventory(board)["vias"],
    }


def inspect_prints(
    manifest, check, films, variant, labels, pairs, *, mechanical=None, **lettering
):
    """Compare selected bottom and top STRING IDs and inspect both stencil faces."""
    source = manifest, check, films
    legend = inspection.inspect_legend(
        *source, labels=labels, reading_controls=pairs, **lettering
    )
    parts = variant["parts"]
    dnp = [ref for ref, part in parts.items() if part["fit"] == "dnp"]
    if mechanical is None:
        report = native.read_check(check, Project.read(manifest))["report"]
        mechanical = [
            props["Designator"]
            for component in report["pcbNetlist"]["components"].values()
            if (props := component["props"])["Add into BOM"] == "no"
            and parts[props["Designator"]]["fit"] == "manual"
        ]
    review = delivery.review(
        *source, variant=variant, paste_drills=True, dnp=dnp, mechanical=mechanical
    )
    for side in ("top", "bottom"):
        face = review["layers"][side]
        holes = face["paste_drills"]
        print(
            side, holes["affected"], "overlaps in", holes["checked"], "checked drills"
        )
        print(holes["unresolved"], face["stencil"])
    return legend, review


def delivery_review(bundle, design_profile, labels, font, minimum, *, four_layer=False):
    manifest, check, films, profile, variant = bundle
    source = manifest, check, films
    process = json.loads(profile.read_bytes())
    parts = json.loads(variant.read_bytes())
    omitted = [ref for ref, part in parts["parts"].items() if part["fit"] == "dnp"]
    lettering = {"silk_font": font, "minimum_silk_iou": minimum}
    report = inspection.inspect_design(
        *source,
        artwork=True,
        allow_four_layer=four_layer,
        variant=variant,
        dnp=omitted,
        **lettering,
    )
    legend = inspection.inspect_legend(
        *source, labels=json.loads(labels.read_bytes()), **lettering
    )
    agreement = profiles.compare_process(
        design_profile,
        manifest,
        check=check,
        process=process,
        variant=parts,
    )
    measurements = inspection.inspect_process(*source, profile=process, variant=parts)
    return inspection.summarize_delivery(
        report,
        required=("native", "artwork", "legend", "assembly", "process", "agreement"),
        legend=legend,
        process=measurements,
        agreement=agreement,
        variant=variant,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle",
        nargs=5,
        type=Path,
        metavar=("MANIFEST", "CHECK", "FILMS", "PROFILE", "VARIANT"),
    )
    parser.add_argument(
        "--delivery",
        nargs=4,
        metavar=("DESIGN", "LABELS", "FONT", "MINIMUM_IOU"),
        help="Include strict artwork, independent lettering and process agreement",
    )
    parser.add_argument("--allow-four-layer", action="store_true")
    args = parser.parse_args()
    if args.allow_four_layer and not args.delivery:
        parser.error("--allow-four-layer requires --delivery")
    if args.delivery:
        if not args.bundle:
            parser.error("--delivery requires --bundle")
        design, labels, font, minimum = args.delivery
        result = delivery_review(
            args.bundle,
            Path(design),
            Path(labels),
            Path(font),
            float(minimum),
            four_layer=args.allow_four_layer,
        )
    elif args.bundle:
        manifest, check, films, profile, variant = args.bundle
        result = inspection.inspect_process(
            manifest,
            check,
            films,
            profile=json.loads(profile.read_text()),
            variant=json.loads(variant.read_text()),
        )
    else:
        result = synthetic()
    print(json.dumps(result, default=inspection.encode, indent=2, allow_nan=False))
    if args.bundle:
        return 1 if result["failed"] else 2 if result["unresolved"] else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
