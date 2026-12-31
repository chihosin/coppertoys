"""Freeze a blind review or verify a return against a saved packet."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from coppertoys.eprj3 import decode
from coppertoys.independent_review import reconcile_review, render_review_html
from coppertoys.review_inputs import prepare_review


def prepare(config, output):
    sources = decode(config.read_bytes())
    for source in sources.values():
        for key in ("manifest", "check"):
            if key in source:
                source[key] = config.parent / source[key]
        if output.resolve().is_relative_to(source["manifest"].parent.resolve()):
            raise ValueError("Keep the review outside the project")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    packet = prepare_review(sources)
    with TemporaryDirectory(dir=output.parent) as work:
        draft = Path(work) / "review"
        draft.mkdir()
        (draft / "review.html").write_text(render_review_html(packet), encoding="utf-8")
        (draft / "packet.json").write_text(
            json.dumps(packet, allow_nan=False), encoding="utf-8"
        )
        draft.rename(output)
    return {"batch": packet["batch"], "cases": len(packet["cases"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Window selections or frozen packet")
    parser.add_argument("path", type=Path, help="New output folder or returned JSON")
    parser.add_argument("--reconcile", action="store_true")
    args = parser.parse_args()
    if args.reconcile:
        result = reconcile_review(
            decode(args.input.read_bytes()), args.path.read_text(encoding="utf-8")
        )
    else:
        result = prepare(args.input, args.path)
    print(json.dumps(result, indent=2, allow_nan=False))
