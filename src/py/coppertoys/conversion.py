"""Explicit copy-only maintenance for converted folder projects."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import native
from .eprj3 import Project, Stream, _config_records, _same_value, _settings
from .transaction import publish_copy


def _snapshot(report):
    """Ignore only path-derived project IDs and primitive enumeration order."""
    components = {}
    for item in report["components"]:
        uid = item["PrimitiveId"]
        pads = {p["PrimitiveId"]: p for p in item["pads"]}
        if uid in components or len(pads) != len(item["pads"]):
            raise ValueError("Ambiguous native component or pad")
        fp = dict(item["Footprint"])
        if fp.get("libraryUuid") == report["project"]:
            del fp["libraryUuid"]
        components[uid] = dict(item, pads=pads, Footprint=fp)
    nets = dict(report["pcbNetlist"])
    if nets.pop("projectId") != report["project"]:
        raise ValueError("Unexpected native netlist")
    return report["board"], report["pcb"], components, nets


def _remove_rows(manifest, issues):
    (name,) = {i["source"]["path"] for i in issues}
    if Path(name).suffix != ".epcb2":
        raise ValueError("Expected one PCB stream")
    stream = Stream.parse((manifest.parent / name).read_bytes(), name)
    lines = stream.lines.copy()
    for issue in issues:
        src = issue["source"]
        key = (src["document"], "PAD_NET", src["id"])
        rows = [a for a in stream.atoms if a.key == key]
        if (
            len(rows) != 1
            or rows[0].location() != src
            or rows[0].body != {"padNet": issue["net"]}
            or not isinstance(issue["net"], str)
            or set(rows[0].header) - {"type", "ticket", "id"}
        ):
            raise ValueError("Ambiguous or extended PAD_NET record")
        lines[src["line"] - 1] = b""
    return {name: b"".join(lines)}


def repair_pad_references(
    client, manifest, destination, *, expected_digest, remove_ids
):
    """Remove explicitly reviewed stale rows only after two isolated Pro readbacks.

    Pass the complete list of source IDs approved from native.preview_pad_references.
    No local ID is inferred from a pin number. The result still needs a new check.
    """
    manifest = Path(manifest)
    preview = native.preview_pad_references(manifest)
    if preview["project_sha256"] != expected_digest:
        raise ValueError("Stale project")
    issues = preview["pad_references"]
    requested = list(remove_ids)
    if (
        not issues
        or len(set(requested)) != len(issues)
        or sorted(requested) != sorted(i["source"]["id"] for i in issues)
        or any(i["preview"] != "review_removal" for i in issues)
    ):
        raise ValueError(
            "Approve every removable PAD_NET ID and resolve conflicts first"
        )

    with client.task() as task:
        with TemporaryDirectory() as folder:
            # Pro must never open the caller's input, even for the first readback.
            copy = publish_copy(
                manifest, Path(folder) / "before", expected_digest, {}, lambda _: None
            )
            before = native.examine(
                task, copy, schematic=False, expected_digest=expected_digest
            )
            native._corroborate_pad_references(preview, before)
            if any(i["preview"] != "review_removal" for i in issues):
                raise ValueError("Unverified native PAD_NET reference")
            if native.project_digest(copy) != expected_digest:
                raise ValueError("Project changed during pad preview")
            updates = _remove_rows(copy, issues)

        def verify(path):
            project = Project.read(path)
            if project.duplicates or project.board().pcb.uuid != before["pcb"]:
                raise ValueError("Ambiguous repaired PCB")
            native.validate_sources(task, project)
            after = native.examine(
                task, path, schematic=False, expected_digest=project.digest
            )
            if not _same_value(_snapshot(before), _snapshot(after)):
                raise ValueError(
                    "Native components, pads or netlist changed during repair"
                )

        return publish_copy(manifest, destination, expected_digest, updates, verify)


def migrate_config(client, manifest, destination, *, expected_digest):
    """Create and reopen a settings copy of a recognized legacy config stream."""
    project = Project.read(manifest)
    if project.digest != expected_digest:
        raise ValueError("Stale project")
    if not isinstance(project.config, str) or not project.config.strip():
        raise ValueError("Expected a legacy config stream")
    data = project.manifest_data.copy()
    # The legacy singleton headers carry bookkeeping only. Never silently
    # discard extended fields, duplicate singleton records or foreign documents.
    records = list(_config_records(project.config))
    seen = set()
    for head, body in records:
        if set(head) - {"type", "ticket", "id"}:
            raise ValueError("Unrecognized legacy config header")
        kind = head.get("type")
        if (
            kind not in ("DOCHEAD", "META", "UNIVERSAL")
            or kind in seen
            or head.get("id", kind) != kind
        ):
            raise ValueError("Unrecognized legacy config record")
        if kind == "DOCHEAD" and (
            seen
            or body.get("uuid") != "CONFIG"
            or body.get("docType") != "CONFIG"
            or set(body)
            - {"uuid", "docType", "version", "client", "updateTime", "user"}
        ):
            raise ValueError("Unrecognized legacy config document")
        seen.add(kind)
    settings = _settings(records)["settings"]
    meta = settings.pop(
        "META", {"data": {"defaultSheet": data.get("default_sheet", "")}}
    )
    universal = settings.get("UNIVERSAL", {})
    if (
        set(settings) != {"UNIVERSAL"}
        or universal.get("dataType") != "UNIVERSAL"
        or not isinstance(universal.get("data"), dict)
        or set(universal) != {"data", "dataType"}
        or meta.get("dataType", "META") != "META"
        or set(meta) - {"dataType", "data"}
        or not isinstance(meta.get("data"), dict)
        or set(meta["data"]) != {"defaultSheet"}
    ):
        raise ValueError("Unrecognized legacy config")
    sheet = meta["data"]["defaultSheet"]
    if (
        not isinstance(sheet, str)
        or data.get("default_sheet", sheet) != sheet
        or (sheet and sheet not in project.profile["sheets"])
    ):
        raise ValueError("Conflicting default sheet")
    data["default_sheet"] = sheet
    data["config"] = {"defaultSheet": sheet, "settings": settings}
    updates = {
        project.manifest.name: json.dumps(
            data, ensure_ascii=False, indent=2, allow_nan=False
        ).encode()
    }

    def verify(path):
        converted = Project.read(path)
        if not _same_value(data, converted.manifest_data):
            raise ValueError("Unexpected migrated profile")
        with client.task() as task:
            native.validate_sources(task, converted)
            native.examine(
                task,
                path,
                expected_digest=converted.digest,
                schematic=bool(project.profile["sheets"]),
            )

    return publish_copy(project.manifest, destination, expected_digest, updates, verify)
