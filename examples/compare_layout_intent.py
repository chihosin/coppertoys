"""Check project measurements and print the ranking of eligible candidates."""

import argparse
import json

from coppertoys.profiles import check_intent

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("profile")
parser.add_argument("manifest")
parser.add_argument("facts")
args = parser.parse_args()
print(json.dumps(check_intent(args.profile, args.manifest, args.facts), indent=2))
