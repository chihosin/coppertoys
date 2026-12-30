"""Measure sourced circuit requirements on a saved project without opening Pro."""

import argparse
import json
from pathlib import Path

from coppertoys import Project, profiles, quality
from coppertoys.eprj3 import decode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("manifest", type=Path)
parser.add_argument("requests", type=Path, help="JSON array of circuit requests")
parser.add_argument("--board", help="Board UUID")
parser.add_argument("--profile", type=Path, help="DESIGN.md")
parser.add_argument("--variant", type=Path, help="Complete assembly plan")
parser.add_argument("--check", type=Path, help="Matching native-check/2 receipt")
args = parser.parse_args()

project = Project.read(args.manifest)
requests = args.requests.read_bytes()
variant = args.variant.read_bytes() if args.variant else None
bound = profiles.resolve_requirements(
    args.manifest,
    decode(requests),
    board=args.board,
    profile=args.profile,
    variant=decode(variant) if variant is not None else None,
)
result = quality.measure_requirements(project, bound, evidence=args.check)
if args.requests.read_bytes() != requests or (
    args.variant and args.variant.read_bytes() != variant
):
    raise ValueError("Changed request or variant file")
print(json.dumps(result, indent=2, allow_nan=False))
