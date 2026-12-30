"""Generate a read-only Orbit review and paired crops outside the project."""

import json
import sys
from pathlib import Path
from runpy import run_path

from coppertoys import Project, quality
from coppertoys.copper import CopperBoard
from coppertoys.review import review_project, summarize_review


def example(output: Path) -> None:
    output.mkdir()
    make_project = run_path(str(Path(__file__).with_name("orbit.py")))["make_project"]
    project = Project.read(make_project(output / "orbit"))
    labels = [{"layer": 3, "text": name} for name in ("ORBIT", "24 CH", "U1")]
    result = review_project(
        project, checks=["routing", "copper", "silk"], labels=labels
    )
    brief = summarize_review(result)
    hit = brief["groups"]["acute_junctions"]["examples"][0]
    board = CopperBoard.from_project(project)
    for visible in (True, False):
        svg = quality.review_svg(
            board, layer=hit["layer"], xy=hit["xy"], net=hit["net"], pours=visible
        )
        (output / ("zones.svg" if visible else "objects.svg")).write_text(
            svg, encoding="utf-8"
        )
    (output / "review.json").write_text(
        json.dumps(result, indent=2, allow_nan=False), encoding="utf-8"
    )
    print(result["status"], result["advisory"], result["missing"])
    print(hit["pointer"], hit["net"], hit["primitive_ids"], hit["xy"])


if __name__ == "__main__":
    example(Path(sys.argv[1]))
