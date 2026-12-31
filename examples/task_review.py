"""Review one saved path against an independent drawing. Adapt the selectors first."""

import json
import sys
from hashlib import sha256
from pathlib import Path

from coppertoys import Project, __version__, profiles, quality
from coppertoys.task_review import review_items


def review_path(manifest, drawing, board):
    project = Project.read(manifest)
    request = {
        "id": "feed",
        "kind": "path",
        "roles": {"start": "U1.1", "end": "C1.1"},
        "limit": {"metric": "length_mm", "maximum": 3},
        "strength": "required",
        "source": "Drawing A, section 2",
    }
    context = {
        "task": "Check the feed length only",
        "stage": "saved",
        "version": __version__,
        "source_sha256": sha256(drawing.read_bytes()).hexdigest(),
    }
    bound = profiles.resolve_requirements(manifest, [request], board=board)
    report = quality.measure_requirements(project, bound)
    report["evidence"].update(context)
    identity = {
        **context,
        "project_sha256": Project.read(manifest).digest,
        "board": board,
        "variant_sha256": None,
        "source_sha256": sha256(drawing.read_bytes()).hexdigest(),
    }
    return review_items(identity, [dict(request, units="mm")], report)


if __name__ == "__main__":
    manifest, drawing, board = sys.argv[1:]
    print(json.dumps(review_path(manifest, Path(drawing), board), indent=2))
