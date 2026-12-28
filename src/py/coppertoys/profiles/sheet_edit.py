"""Recompute the exact selection a presentation-only review would authorize."""

from pathlib import Path

from ..eprj3 import Project
from ..native import drc_passed, examine, validate_sources
from ..transaction import _replace_body, publish_copy
from .capture import isolated_copy
from .document import load_profile
from .equivalence import STYLE, compare_circuit
from .references import fingerprint
from .sheets import _check_sheets
from .transfer import check_inputs, destination_for


def review_sheet_edit(profile, manifest, *, roles, selection):
    """Return only resolved unlocked records. Never publish or change a project."""
    return _selection(load_profile(profile), Project.read(manifest), roles, selection)


def _selection(profile, project, roles, selection):
    selected = list(selection)
    if not selected or any(
        not isinstance(pair, (tuple, list))
        or len(pair) != 2
        or not all(isinstance(v, str) and v for v in pair)
        for pair in selected
    ):
        raise ValueError("Select page and record identities")
    wanted = {tuple(pair) for pair in selected}
    if len(wanted) != len(selected):
        raise ValueError("Select distinct page and record identities")
    check = _check_sheets(profile, project, roles, None, wanted)
    edits = []
    for page in check["pages"]:
        for item in page["items"]:
            src = item["source"]
            key = (page["instance"], src["id"])
            if key not in wanted:
                continue
            wanted.remove(key)
            if (
                item["action"] == "review"
                or src["document"] != page["document"]
                or not src["path"].endswith(".esch2")
            ):
                raise ValueError(f"Unresolved or locked item {key}")
            if sum(p["document"] == page["document"] for p in check["pages"]) != 1:
                raise ValueError("Shared schematic needs an occurrence review")
            if item["action"] == "match":
                continue
            if set(item["expected"]) != STYLE or src["type"] not in ("ATTR", "TEXT"):
                raise ValueError("Unapproved visual fields")
            edits.append(
                {"record": src, "before": item["observed"], "after": item["expected"]}
            )
    if wanted:
        raise ValueError(f"Unmatched items {sorted(wanted)}")
    return {
        "coverage": "selected records only",
        "unselected": sum(len(p["items"]) for p in check["pages"]) - len(selected),
        "operation": "sheet-style",
        "edits": edits,
        "eligible": False,
        "blocked": "Native print and electrical acceptance required",
        "review_id": fingerprint(
            [
                "sheet-style",
                str(profile.path),
                str(Path(roles).resolve()) if roles else None,
                check["review_id"],
                sorted(map(tuple, selected)),
                edits,
            ]
        ),
    }


def _sheet_updates(project, edits):
    pages = {}
    approved = {}
    for edit in edits:
        src, style = edit["record"], edit["after"]
        path, line = src["path"], src["line"]
        stream = project.streams[path]
        (atom,) = (a for a in stream.active[src["document"]] if a.line == line)
        if (
            (path, line) in approved
            or atom.location() != src
            or atom.key[1] not in ("TEXT", "ATTR")
            or atom.body.get("locked")
            or set(style) != STYLE
            or any(atom.body.get(k) != v for k, v in edit["before"].items())
        ):
            raise ValueError("Unexpected sheet record")
        approved[path, line] = style
        if path not in pages:
            pages[path] = stream.lines.copy()
        lines = pages[path]
        lines[line - 1] = _replace_body(lines[line - 1], atom.body, atom.body | style)
    return {p: b"".join(lines) for p, lines in pages.items()}, approved


def _sheet_trial(
    client, profile, manifest, *, roles, selection, destination=None, approved=None
):
    """Qualify one selected delta in isolation. Keep the CLI read-only until print review."""
    if (destination is None) != (approved is None):
        raise ValueError("Supply both a review ID and a destination")
    profile = load_profile(profile)
    project = Project.read(manifest)
    build = client._desktop.version
    selection = tuple(tuple(pair) for pair in selection)

    def review():
        result = _selection(profile, project, roles, selection)
        check_inputs(project, profile, build, client)
        board = project.board()
        return dict(
            result,
            build=build,
            review_id=fingerprint(
                [1, result["review_id"], build, board.uuid, board.pcb.uuid]
            ),
        )

    plan = review()
    if destination is None:
        return plan
    dest = destination_for(destination, project, profile)
    if approved != plan["review_id"]:
        raise ValueError("Stale sheet approval")
    if not plan["edits"]:
        return dict(plan, status="unchanged")
    changes, allowed = _sheet_updates(project, plan["edits"])

    def inspect(owned, path, digest):
        report = examine(owned, path, expected_digest=digest)
        if not drc_passed(report["drc"]):
            raise ValueError("Unresolved PCB DRC")
        return dict(report, project_sha256=digest)

    with client.task() as owned:
        with isolated_copy(project, dest.parent) as (path, verify):
            before = inspect(owned, path, project.digest)
            verify()
        if review() != plan:
            raise ValueError("Sheet inputs changed before staging")

        def validate(path):
            candidate = Project.read(path)
            validate_sources(owned, candidate)
            after = inspect(owned, path, candidate.digest)
            proof = compare_circuit(
                project.manifest, path, reports=(before, after), approved=allowed
            )
            if proof["status"] != "equivalent":
                raise ValueError(f"Electrical comparison failed: {proof}")
            if _selection(profile, candidate, roles, selection)["edits"]:
                raise ValueError("Style readback differs from selection")
            if (
                review() != plan
                or destination_for(destination, project, profile) != dest
            ):
                raise ValueError("Sheet inputs changed during verification")
            receipt.update(
                digest=candidate.digest,
                comparison=proof,
                before=before,
                after=after,
                pages_written=sorted(changes),
            )

        receipt = {}
        out = publish_copy(project.manifest, dest, project.digest, changes, validate)
    return dict(plan, status="incomplete", manifest=str(out), receipt=receipt)
