"""Acquire official Pro library reports and review embedded devices."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from coppertoys import Project
from coppertoys.eprj3 import decode, inventory
from coppertoys.library_compare import compare_device

from .output import outside_project, publish


def register(commands):
    sub = commands.add_parser(
        "parts", help="Fetch and review official Pro library data."
    )
    actions = sub.add_subparsers(dest="operation", required=True)
    fetch = actions.add_parser(
        "fetch", help="Query the official Pro library by LCSC ID.", allow_abbrev=False
    )
    fetch.add_argument("--session", required=True, help="Authorized Pro session ID.")
    fetch.add_argument("--lcsc", required=True, help="Exact LCSC part number.")
    fetch.add_argument("--client", type=Path, help="Pro executable.")
    fetch.add_argument("--out", type=Path, help="New native report outside projects.")
    check = actions.add_parser(
        "compare",
        help="Compare native lib inspect output with an embedded device.",
        allow_abbrev=False,
    )
    check.add_argument(
        "--path", required=True, type=Path, help="Saved folder manifest."
    )
    check.add_argument(
        "--device", required=True, help="Exact embedded DEVICE UUID from ctc health."
    )
    check.add_argument(
        "--pro", required=True, type=Path, help="Saved JSON from SDK lib inspect."
    )
    check.add_argument(
        "--expected-sha256", help="Expected SHA-256 of the native report."
    )
    check.add_argument(
        "--out", type=Path, help="New comparison report outside the project."
    )


def _read_report(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")
    return path.read_bytes()


def _fetch(args):
    target = None
    if args.out:
        parent = outside_project(args.out.parent)
        target = parent / args.out.name
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
    from coppertoys import Client
    from coppertoys.circuit import inspect_library

    result = inspect_library(Client(args.client), args.session, args.lcsc)
    if target is not None and result["status"] == "inspected":
        publish(
            target,
            json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2).encode(),
        )
    return result


def _compare(args):
    project = Project.read(args.path)
    raw = _read_report(args.pro)
    sha = hashlib.sha256(raw).hexdigest()
    if args.expected_sha256 is not None and sha != args.expected_sha256:
        raise ValueError("Stale or replaced native library report")
    result = compare_device(project, args.device, decode(raw))
    result.update(pro_sha256=sha, checked_at=datetime.now(UTC).isoformat())
    if (
        _read_report(args.pro) != raw
        or inventory(project.manifest.parent) != project.files
    ):
        raise ValueError("Native report or project changed during comparison")
    if args.out:
        publish(
            args.out,
            json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2).encode(),
            project.manifest.parent,
        )
    return result


def dispatch(args):
    return _fetch(args) if args.operation == "fetch" else _compare(args)
