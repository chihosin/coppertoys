"""Review Orbit offline or inspect a site on a board with native evidence."""

import json
import sys
from pathlib import Path
from runpy import run_path

from coppertoys import EasyEDADesign, Project, inspection, quality, route_checks
from coppertoys.copper import CopperBoard
from coppertoys.native import read_check
from coppertoys.review import review_project, summarize_review


def native_views(manifest, check, family, *, films=None, routing_style=None):
    """Yield the first three locations with their aligned in-memory SVGs."""
    project = Project.read(manifest)
    report = review_project(
        project, evidence=read_check(check, project), routing_style=routing_style
    )
    brief = summarize_review(report, sites=True, examples_per_check=3)
    for site in brief["sites"].get(family, {}).get("examples", []):
        yield inspection.review_site(manifest, check, report, site, films=films)


def compare_steps(project, *, minimum_mm, parallel_range_mm, evidence=None):
    """Review local steps after any independent annotations have been frozen."""
    result = review_project(
        project,
        checks=["routing"],
        evidence=evidence,
        routing_style={
            "detours": {"minimumMm": minimum_mm, "parallelRangeMm": parallel_range_mm}
        },
    )
    for step in result["checks"]["routing_style"]["steps"]:
        comparison = step["comparison"]
        print(step["net"], step["primitive_ids"], step["advice"])
        for row in comparison.get("candidates", []):
            print(
                row["name"],
                row["clearance_margin_mm"],
                row["blockers"],
                row["tradeoffs"],
            )
    return result


def example(output: Path) -> None:
    output.mkdir()
    make_project = run_path(str(Path(__file__).with_name("orbit.py")))["make_project"]
    project = Project.read(make_project(output / "orbit"))
    labels = [{"layer": 3, "text": name} for name in ("ORBIT", "24 CH", "U1")]
    result = review_project(
        project,
        checks=["routing", "copper", "silk"],
        labels=labels,
        routing_style="orthogonal-45",
    )
    brief = summarize_review(result, sites=True)
    style = result["checks"]["routing_style"]
    print(style["coverage"], "authored geometry")
    for site in brief["sites"].get("routing_style", {}).get("examples", []):
        print(site["kind"], site["net"], site["xy"], site["pointers"])
    sites = brief["sites"]["acute_junctions"]
    print(sites["row_count"], "angles at", sites["site_count"], "junctions")
    with EasyEDADesign.from_file(project.manifest) as design:
        intent = design.preview()
    unchanged = route_checks.compare_saved_routes(
        project, Project.read(project.manifest), preview=intent, include_arcs=True
    )
    print("Unchanged control", unchanged["status"], unchanged["lines"])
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
