"""Read-only differences between two saved, single-board revisions."""

from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from ._assessment import assessment
from .eprj3 import Stream, _same_value, _stream_decoder, decode, digest
from .native import read_check
from .pcb import PCB
from .profiles.equivalence import _connections, _native
from .schematic import Schematic

_REVISION = {"client", "version", "updateTime"}
_SILK_FIELDS = {
    "x",
    "y",
    "angle",
    "layerId",
    "mirror",
    "fontFamily",
    "fontSize",
    "bold",
    "strokeWidth",
    "alignMode",
    "keyVisible",
    "valueVisible",
}
_KINDS = {
    "COMPONENT": "component",
    "PAD": "pad",
    "PAD_NET": "pad_net",
    "PIN": "endpoint",
    "ATTR": "property",
    "TEXT": "annotation",
    "LAYER": "stack",
    "LAYER_PHYS": "stack",
    "RULE": "rule",
    "RULE_SELECTOR": "rule",
    "PREFERENCE": "rule",
    "NET": "net",
    "DIFF_PAIR": "net",
    "NET_CLASS": "net",
    "EQLEN_GRP": "net",
    "WIRE": "net",
    "BUS": "net",
}


def _saved(design):
    design.assert_current()
    if (
        design._has_document_edits()
        or design.project._candidate is not None
        or design.project._draft is not None
    ):
        raise ValueError(
            "Use EasyEDADesign.diff() for a preview, or compare saved copies"
        )
    project = design.project.source
    manifest = decode(project.manifest.read_bytes())
    if (
        digest(project.files) != project.digest
        or not _same_value(manifest, project.manifest_data)
        or not _same_value(manifest["profile"], project.profile)
        or not _same_value(manifest.get("config"), project.config)
    ):
        raise ValueError("Changed in-memory project or manifest")
    board = project.board()
    if (
        design.board_uuid != board.uuid
        or design.pcb is None
        or design.pcb.uuid != board.pcb.uuid
    ):
        raise ValueError("Expected the saved Board and PCB")
    if (
        board.title != project.profile["boards"][board.uuid]["title"]
        or {sheet.uuid for sheet in board.sheets}
        != project.profile.get("sheets", {}).keys()
    ):
        raise ValueError("Changed in-memory Board")
    return project


def _identity(project):
    board = project.board()
    head = board.pcb.atoms[0].body
    return {
        "project_sha256": project.digest,
        "board": board.uuid,
        "pcb": board.pcb.uuid,
        "revision": {k: head[k] for k in sorted(_REVISION) if k in head},
        "sheets": sorted(s.uuid for s in board.sheets),
    }


def _fields(left, right):
    return sorted(
        key
        for key in left.keys() | right.keys()
        if key not in left or key not in right or not _same_value(left[key], right[key])
    )


def _change(delta, kind, subject, left, right):
    fields = _fields(left or {}, right or {})
    if not fields and left is not None and right is not None:
        return
    if (
        kind == "property"
        and subject["document"] == delta["before"]["pcb"]
        and left
        and right
        and set(fields) <= _SILK_FIELDS
        and all(body.get("layerId") in (3, 4) for body in (left, right))
        and any(
            body.get("keyVisible") or body.get("valueVisible") for body in (left, right)
        )
    ):
        kind = "legend"
    delta["changes"].append(
        {
            "kind": kind,
            "subject": subject,
            "before": left,
            "after": right,
            "fields": fields,
        }
    )
    if kind == "unknown":
        delta["unresolved"].append(
            {"subject": subject, "reason": "Unclassified saved change"}
        )


def _kind(doc, kind, body):
    if kind == "ATTR":
        if body.get("key") in ("NET", "_NETLABEL_", "Global Net Name"):
            return "net"
        if body.get("key") in ("Title", "Revision", "Date") or str(
            body.get("key")
        ).startswith("@"):
            return "annotation"
    if kind in (
        "STRING",
        "LINE",
        "ARC",
        "POLY",
        "FILL",
        "POUR",
        "POURED",
        "REGION",
        "VIA",
    ):
        if doc in ("SCH_PAGE", "SYMBOL"):
            return "net" if body.get("lineGroup") else "annotation"
        if body.get("layerId") == 11:
            return "outline"
        if body.get("layerId") in (3, 4):
            return "legend"
        return "copper"
    return _KINDS.get(kind, "unknown")


def _saved_atoms(project):
    """Check each decoded row against its saved line during indexing."""
    decoder = _stream_decoder()
    documents = set()
    for name, stream in project.streams.items():
        raw = stream.encode()
        if sha256(raw).hexdigest() != project.files.get(name):
            raise ValueError(f"Changed in-memory stream {name}")
        # Tombstones and repeated device definitions make the active count smaller.
        history = None
        if sum(map(len, stream.active.values())) != len(stream.atoms):
            history = Stream.parse(raw, name).active
            if history.keys() != stream.active.keys():
                raise ValueError(f"Changed in-memory documents in {name}")
        for uid, rows in stream.active.items():
            documents.add(uid)
            copies = project.documents.get(uid, ())
            if not copies or not any(doc.atoms is rows for doc in copies):
                raise ValueError(f"Changed in-memory document {uid}")
            if history is not None and len(history[uid]) != len(rows):
                raise ValueError(f"Changed in-memory records in {uid}")
            previous = 0
            for i, atom in enumerate(rows):
                if history is not None:
                    saved = history[uid][i]
                    header, body = saved.header, saved.body
                else:
                    line = stream.lines[atom.line - 1].decode("utf-8-sig").strip()
                    header, end = decoder.raw_decode(line)
                    body = decoder.decode(line[end + 2 :].removesuffix("|"))
                if (
                    atom.line <= previous
                    or atom.path != name
                    or atom.uuid != uid
                    or not _same_value(header, atom.header)
                    or not _same_value(body, atom.body)
                ):
                    raise ValueError(f"Changed in-memory record at {name}:{atom.line}")
                previous = atom.line
                if copies[0].atoms is rows or (
                    uid == "BLOB"
                    and atom.key[1] == "BLOB"
                    and project._resources.get(atom.key[2]) is atom
                ):
                    yield atom
    if documents != project.documents.keys():
        raise ValueError("Changed in-memory document inventory")


def _records(project, side, unresolved):
    records = {}
    pcb = project.board().pcb.uuid
    components = {}
    properties = defaultdict(dict)
    for atom in _saved_atoms(project):
        uid = atom.uuid
        key = atom.key
        if key in records:
            unresolved.append(
                {
                    "side": side,
                    "reason": "Ambiguous record identity",
                    "subject": atom.location(),
                }
            )
            records[key] = None
        else:
            records[key] = atom
        if uid != pcb:
            continue
        if key[1] == "COMPONENT":
            components[key[2]] = atom.body
        elif key[1] == "ATTR":
            fields = properties[atom.body["parentId"]]
            fields[atom.body["key"]] = atom.body.get("value")
    refs = defaultdict(list)
    parts = {}
    for owner, body in components.items():
        ref = properties[owner].get("Designator")
        uid = body.get("attrs", {}).get("Unique ID") or properties[owner].get(
            "Unique ID"
        )
        parts[owner] = {"ref": ref, "component": uid or owner}
        refs[ref].append((owner, uid))
    for ref, owners in refs.items():
        if not ref or len(owners) > 1:
            unresolved.append(
                {"side": side, "reason": "Ambiguous designator", "ref": ref}
            )
    return records, parts, refs


def _body(atom, parts, pcb, records):
    if atom is None:
        return None
    uid, kind, local = atom.key
    body = atom.body.copy()
    if uid == pcb:
        if kind == "DOCHEAD":
            for field in _REVISION:
                body.pop(field, None)
        owner = local if kind == "COMPONENT" else body.get("parentId")
        if kind == "PAD_NET":
            owner = decode(local)[1]
        if owner in parts:
            body = parts[owner] | body
        if kind == "NET":
            body.setdefault("net", decode(local)[1])
        if kind == "POURED" and local and local.startswith("["):
            match decode(local):
                case ["POURED", str(parent)]:
                    if zone := records.get((pcb, "POUR", parent)):
                        for field in ("layerId", "netName"):
                            if field in zone.body:
                                body.setdefault(field, zone.body[field])
    header = {
        k: v
        for k, v in atom.header.items()
        if k not in ("type", "id", "ticket", "firstTicket")
    }
    if header:
        body["_header"] = header
    return body


def _record_changes(left, right, delta):
    unresolved = delta["unresolved"]
    a, old, refs = _records(left, "before", unresolved)
    b, new, others = _records(right, "after", unresolved)
    for ref in sorted(refs.keys() & others.keys(), key=str):
        if set(refs[ref]) != set(others[ref]):
            unresolved.append(
                {
                    "ref": ref,
                    "reason": "Designator reused by another component. Confirm correspondence.",
                }
            )

    pcb = left.board().pcb.uuid
    for key in sorted(a.keys() | b.keys(), key=lambda k: (k[0], k[1], k[2] or "")):
        if (key in a and a[key] is None) or (key in b and b[key] is None):
            continue
        x, y = a.get(key), b.get(key)
        uid, kind, local = key
        subject = {"document": uid, "type": kind, "id": local}
        doc = (left if x else right).documents[uid][0].kind
        if doc == "INSTANCE":
            subject["instance"] = uid
        if x and y and _same_value(x.body, y.body) and _same_value(x.header, y.header):
            continue
        if kind == "PAD_NET":
            _, owner, pin, pad = decode(local)
            subject.update(component=owner, pin=pin, pad=pad)
        category = _kind(doc, kind, (y or x).body)
        if x and y and _kind(doc, kind, x.body) != category:
            category = "unknown"
        _change(delta, category, subject, _body(x, old, pcb, a), _body(y, new, pcb, b))

    projects = left, right
    for key in _fields(left.manifest_data, right.manifest_data):
        subject = {"document": pcb, "type": "MANIFEST", "id": key}
        values = [
            {"value": p.manifest_data[key]} if key in p.manifest_data else None
            for p in projects
        ]
        _change(delta, "unknown", subject, *values)
    for name in _fields(left.files, right.files):
        if (
            name in left.streams
            or name in right.streams
            or name in (left.manifest.name, right.manifest.name)
        ):
            continue
        subject = {"document": pcb, "type": "FILE", "id": name}
        _change(
            delta,
            "unknown",
            subject,
            *[{"sha256": p.files[name]} if name in p.files else None for p in projects],
        )


def _endpoints(graph, partitions):
    result = {}
    for group in _connections(graph):
        members = tuple(
            (instance, component, pin)
            for component, _, pin, instance, _, _ in group["pins"]
        )
        if members not in partitions:
            partitions[members] = [
                {"instance": instance, "component": component, "pin": pin}
                for instance, component, pin in members
            ]
        peers = partitions[members]
        for component, ref, pin, instance, nc, pads in group["pins"]:
            key = instance, component, pin
            if key in result:
                raise ValueError(f"Ambiguous terminal {key}")
            result[key] = {
                "instance": instance,
                "component": component,
                "pin": pin,
                "ref": ref,
                "nc": nc,
                "names": group["names"],
                "peers": peers,
                "pads": [{"pad": pad, "net": net} for pad, net in pads],
            }
    return result


def _terminals(project, proof, side, delta, partitions):
    if proof:
        status = proof["summary"].get("status")
        if status not in ("passed", "warnings", "failed"):
            raise ValueError("Unknown native check status")
        delta[side].update(native_check_sha256=proof["sha256"], native_status=status)
        if status not in ("passed", "warnings"):
            delta["unresolved"].append(
                {"side": side, "reason": "Native check failed", "status": status}
            )
    if not project.board().sheets:
        return {}
    try:
        graph = Schematic(project).graph()
        for item in graph["diagnostics"]:
            delta["unresolved"].append(
                {"side": side, "reason": item["code"], "diagnostic": item}
            )
        endpoints = _endpoints(graph, partitions)
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        delta["unresolved"].append(
            {"side": side, "reason": f"Unresolved schematic graph: {exc}"}
        )
        return None
    if proof:
        try:
            _native(project, graph, proof["report"], {}, int(side == "after"))
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            delta["unresolved"].append(
                {"side": side, "reason": f"Unreconciled native check: {exc}"}
            )
    return endpoints


def _require_same_target(left, right):
    old, new = left.board(), right.board()
    if (
        old.uuid != new.uuid
        or old.pcb.uuid != new.pcb.uuid
        or any(
            p.get(key) != q.get(key)
            for p, q in (
                (left.manifest_data, right.manifest_data),
                (left.profile, right.profile),
            )
            for key in ("uuid", "project_uuid", "projectId")
        )
    ):
        raise ValueError("Unrelated project, Board or PCB")


def compare_revision(before, after, native_checks):
    projects = left, right = _saved(before), _saved(after)
    _require_same_target(left, right)
    delta = {
        "before": _identity(left),
        "after": _identity(right),
        "changes": [],
        "unresolved": [],
    }
    proofs = (None, None)
    if native_checks is not None:
        if not isinstance(native_checks, (list, tuple)) or len(native_checks) != 2:
            raise ValueError("Expected a pair of native-check paths")
        native_checks = tuple(Path(path) for path in native_checks)
        proofs = tuple(
            read_check(path, project)
            for path, project in zip(native_checks, projects, strict=True)
        )
    _record_changes(left, right, delta)
    partitions = {}
    a, b = (
        _terminals(project, proof, side, delta, partitions)
        for project, proof, side in zip(
            projects, proofs, ("before", "after"), strict=True
        )
    )
    if a is not None and b is not None:
        for key in sorted(a.keys() | b.keys()):
            instance, component, pin = key
            subject = {
                "document": instance.rsplit("_$", 1)[-1],
                "type": "TERMINAL",
                "id": pin,
                "instance": instance,
                "component": component,
                "pin": pin,
            }
            _change(delta, "endpoint", subject, a.get(key), b.get(key))
    try:
        boards = PCB(left), PCB(right)
    except (KeyError, ValueError) as exc:
        evidence = {
            "baseline": left.digest,
            "final": right.digest,
            "board": left.board().uuid,
            "pcb": left.board().pcb.uuid,
        }
        delta["rules"] = assessment(evidence, [], [], unresolved=[{"reason": str(exc)}])
    else:
        tables = [p["report"].get("ruleSet") for p in proofs if p]
        rules = boards[0].compare_rules(
            boards[1],
            baseline=left.digest,
            final=right.digest,
            native_checks=native_checks
            if tables and all(t is not None for t in tables)
            else (),
        )
        native = rules["evidence"].pop("native", None)
        if native is not None and not _same_value(tables, native):
            raise ValueError("Native rules changed during comparison")
        if tables and native is None and any(t is not None for t in tables):
            delta["unresolved"].append(
                {"reason": "Missing native rules for one revision"}
            )
        delta["rules"] = rules
    for field in ("requested", "evaluated"):
        delta["rules"].pop(field)
    before.assert_current()
    after.assert_current()
    return deepcopy(delta)
