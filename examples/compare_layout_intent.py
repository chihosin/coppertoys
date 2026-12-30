"""Check project measurements and print the ranking of eligible candidates."""

import argparse
import json

from coppertoys.profiles import check_intent

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("profile")
parser.add_argument("manifest")
parser.add_argument("facts")
parser.add_argument(
    "--explain",
    action="store_true",
    help="Show submitted values and scoped rule limits",
)
args = parser.parse_args()
report = check_intent(args.profile, args.manifest, args.facts, explain=args.explain)
print(json.dumps(report, indent=2))
