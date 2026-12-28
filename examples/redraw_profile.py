"""Preview an explicit group plan after checking the native PCB receipt."""

import argparse
import json
from pathlib import Path

from coppertoys.eprj3 import decode
from coppertoys.profiles.redraw import review_redraw

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("profile")
parser.add_argument("manifest")
parser.add_argument("check")
parser.add_argument("groups", type=Path)
parser.add_argument("preview")
args = parser.parse_args()
review = review_redraw(
    args.profile,
    args.manifest,
    check=args.check,
    groups=decode(args.groups.read_bytes()),
    preview=args.preview,
)
print(json.dumps(review, indent=2))
