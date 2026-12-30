"""Capture independent Pro readings on a verified, disposable project copy."""

from __future__ import annotations

import json
import shutil
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .._desktop import _cleanup, _IdentityError
from ..circuit import _closed_project
from ..client import Client
from ..eprj3 import Project, tree_inventory
from ..pcb_rules import _selector
from ..stackup import Stackup

RULES = ("configuration", "net", "region", "net_by_net")
SCOPES = (*RULES, "stackup", "physical")


@dataclass(frozen=True)
class Capture:
    target: dict
    scopes: dict
    issues: tuple[str, ...]
    unmatched_nets: tuple[dict, ...] = ()
    evidence: dict | None = None

    def value(self, key):
        return self.scopes[key].get("value")


@contextmanager
def isolated_copy(project, workspace=None):
    root = project.manifest.parent
    work = Path(workspace or Path.home() / ".cache/coppertoys").resolve()
    if work.is_relative_to(root):
        raise ValueError("Choose a workspace outside the project")
    work.mkdir(exist_ok=True, parents=True)
    baseline = tree_inventory(root)
    if baseline[0] != project.files:
        raise ValueError("Stale project")
    with TemporaryDirectory(dir=work, prefix="profile-") as tmp:
        stage = Path(tmp) / "copy"
        shutil.copytree(root, stage, symlinks=True)

        def verify():
            for directory in (root, stage):
                files, folders = tree_inventory(directory)
                if (files, folders) != baseline:
                    changed = [
                        k
                        for k in files.keys() | project.files.keys()
                        if files.get(k) != project.files.get(k)
                    ]
                    raise ValueError(
                        f"Project changed in {directory}: {changed}, folders {set(folders) ^ set(baseline[1])}"
                    )

        verify()
        failure = None
        try:
            yield stage / project.manifest.name, verify
        except BaseException as error:
            failure = error
            raise
        finally:
            with _cleanup(failure, operation="Copy verification"):
                verify()


def _unmatched_nets(pcb, rows):
    names = {r.get("name") for r in rows if r.get("type") == "net"}
    for atom in pcb.of("RULE_SELECTOR"):
        match _selector(atom):
            case ["NET", str(name)] if name and name not in names:
                yield {"name": name, "source": atom.location(), "assignment": atom.body}


def capture_board(manifest, *, client=None, workspace=None):
    project = Project.read(manifest)
    board = project.board()
    pcb = board.pcb
    with (
        isolated_copy(project, workspace) as (path, verify),
        (client or Client()).task() as owned,
        _closed_project(owned, path, require_half_offline=True) as session,
    ):

        def guard():
            owned._require_local_project(session, path)
            verify()

        guard()
        info = owned.inspect_project(session)
        if len(info["boards"]) != 1:
            raise _IdentityError("Profile board identity mismatch")
        (live,) = info["boards"]
        if (live.get("uuid"), live["name"], [p["uuid"] for p in live["pcbs"]]) != (
            board.uuid,
            board.title,
            [pcb.uuid],
        ):
            raise _IdentityError("Profile board identity mismatch")
        target = {
            "project": info["project"]["uuid"],
            "board": board.title,
            "boardId": board.uuid,
            "pcb": pcb.uuid,
        }
        guard()
        response = owned._invoke(session, "profile.js", target, timeout=90)
        guard()
        data = json.loads(response["json"])
        if (
            any(data.get(k) != v for k, v in target.items())
            or data.get("version") != info["client_version"]
        ):
            raise _IdentityError("Profile target or client changed")
        scopes = data["scopes"]
        if set(scopes) != set(SCOPES) or any(
            (v["status"] == "ok") != ("value" in v) for v in scopes.values()
        ):
            raise ValueError("Invalid profile capture")
        identity = {
            "path": str(project.manifest),
            "digest": project.digest,
            "board": board.uuid,
            "pcb": pcb.uuid,
            "version": data["version"],
            "build": owned._desktop.version,
        }
    issues = []
    if scopes["stackup"]["status"] == "ok":
        try:
            Stackup.read(
                [(a.header, a.body) for a in pcb.atoms], scopes["stackup"]["value"]
            )
        except (ValueError, KeyError, TypeError) as error:
            issues.append(f"stackup: {error}")
    from ..stackup import copper_ids
    from .apply import reconcile_sizes

    layers = copper_ids([(a.header, a.body) for a in pcb.atoms])
    identity["routed"] = any(
        a.key[1] in ("VIA", "POUR", "POURED")
        or a.key[1] in ("ARC", "LINE", "FILL", "POLY")
        and a.body.get("layerId") in layers
        for a in pcb.atoms
    )
    identity["assignments"] = bool(pcb.of("RULE_SELECTOR"))
    if scopes["configuration"]["status"] == "ok":
        try:
            reconcile_sizes(pcb, scopes["configuration"]["value"])
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            issues.append(f"configuration: {error}")
    unmatched = tuple(_unmatched_nets(pcb, scopes["net"].get("value", [])))
    if unmatched:
        issues.append(
            f"net: {len(unmatched)} saved selectors missing from Pro readback"
        )
    # Only reached after successful session close, inventory checks and scratch cleanup.
    evidence = {
        "copy": str(path),
        "project": target["project"],
        "session": session,
        "mode": "HALF_OFFLINE",
        "headless": True,
        "closeStatus": "closed",
        "verifiedDigest": project.digest,
        "copyRemoved": not path.parent.exists(),
    }
    return Capture(identity, scopes, tuple(issues), unmatched, evidence)
