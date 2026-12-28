"""Compare a selected DESIGN.md or a portable board directory with a closed target."""

import argparse
import json

from coppertoys.profiles import review_profile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("profile")
parser.add_argument("manifest")
args = parser.parse_args()
review = review_profile(args.profile, args.manifest)
print(json.dumps(review, ensure_ascii=False, indent=2))
