"""Preview rule names and omissions. Optionally export a new review bundle."""

import argparse
import json

from coppertoys.profiles import export_profile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("manifest")
output = parser.add_mutually_exclusive_group()
output.add_argument("--out")
output.add_argument("--local")
args = parser.parse_args()
bundle = export_profile(args.manifest)
print(json.dumps(bundle.preview(), indent=2))
if args.out:
    bundle.publish(args.out)
if args.local:
    bundle.publish(args.local, local=True)
