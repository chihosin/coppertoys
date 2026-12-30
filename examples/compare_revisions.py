"""Compare saved revisions of one Board and PCB without starting the editor."""

import argparse
import json
from pathlib import Path

from coppertoys import EasyEDADesign


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--native-checks", type=Path, nargs=2, metavar=("OLD", "NEW"))
    parser.add_argument(
        "--impact", action="store_true", help="Include reasons for reinspection"
    )
    parser.add_argument(
        "--variants", nargs=2, type=Path, metavar=("OLD_PLAN", "NEW_PLAN")
    )
    args = parser.parse_args()
    if args.variants and not args.impact:
        parser.error("--variants requires --impact")
    try:
        with (
            EasyEDADesign.from_file(args.before) as before,
            EasyEDADesign.from_file(args.after) as after,
        ):
            delta = before.compare_revision(
                after,
                native_checks=tuple(args.native_checks) if args.native_checks else None,
            )
        if args.impact:
            from coppertoys import inspection

            delta = {
                "delta": delta,
                "impact": inspection.change_impact(delta, variants=args.variants),
            }
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(delta, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
