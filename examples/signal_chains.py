"""Measure an independent list of signal chains on one saved board."""

import argparse
import json
from pathlib import Path

from coppertoys import Project
from coppertoys.eprj3 import decode
from coppertoys.signal_chains import measure_signal_chains

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("manifest", type=Path)
parser.add_argument(
    "requests", type=Path, help="JSON object with chains and optional groups"
)
parser.add_argument("--board", help="Board UUID")
parser.add_argument("--profile", type=Path, help="DESIGN.md")
parser.add_argument("--variant", type=Path, help="Complete assembly plan")
parser.add_argument("--check", type=Path, help="Matching native-check/2 receipt")
args = parser.parse_args()

project = Project.read(args.manifest)
inputs = {p: p.read_bytes() for p in (args.requests, args.variant) if p}
requests = decode(inputs[args.requests])
if not isinstance(requests, dict) or requests.keys() not in (
    {"chains"},
    {"chains", "groups"},
):
    raise ValueError("Expected chains and optional groups")
report = measure_signal_chains(
    project,
    **requests,
    board=args.board,
    profile=args.profile,
    variant=decode(inputs[args.variant]) if args.variant else None,
    evidence=args.check,
)
if any(p.read_bytes() != data for p, data in inputs.items()):
    raise ValueError("Changed signal requests or assembly plan")
print(json.dumps(report, indent=2, allow_nan=False))
