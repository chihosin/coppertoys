"""Resolve circuit v2 assignments against library geometry without opening Pro."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from itertools import combinations
from typing import TYPE_CHECKING

from ._assessment import digest
from .circuit import _NET, _invalid, _parsed_spec
from .eprj3 import decode
from .schematic import attributes, value
from .schematic_graph import _xy

if TYPE_CHECKING:
    from .schematic import Schematic


_SIDES = ("right", "top", "left", "bottom")
_DELTAS = ((35, 0), (0, 35), (-35, 0), (0, -35))


def _text(s):
    return isinstance(s, str) and bool(s.strip()) and s.strip() == s


def _assignment(where, row, fields):
    if not isinstance(row, dict) or row.get("state") not in (
        "connected",
        "nc",
        "mechanical",
        "unverified",
    ):
        raise _invalid(f"{where} needs an explicit terminal state.")
    required = {"state", "source"} | fields
    if row["state"] == "connected":
        required.add("net")
        if not _text(row.get("net")) or not _NET.fullmatch(row["net"]):
            raise _invalid(f"{where} needs an uppercase net name.")
    if "role" in row:
        required.add("role")
        if row["role"] != "exposed" or row["state"] == "mechanical":
            raise _invalid(f"{where} has an invalid exposed pad assignment.")
    if set(row) != required or not _text(row.get("source")):
        raise _invalid(f"{where} needs exactly {sorted(required)} with a source.")


def _validate_assignments(part):
    ref, pins = part["ref"], part["pins"]
    rotation = part.get("rotation", 0)
    if type(rotation) is not int or rotation not in (0, 90, 180, 270):
        raise _invalid(f"{ref} needs rotation 0, 90, 180 or 270.")
    for key in ("group", "value"):
        if key in part and not _text(part[key]):
            raise _invalid(f"{ref} needs a nonempty {key}.")
    pad_only = part.get("pad_only", {})
    if not isinstance(pad_only, dict):
        raise _invalid(f"{ref} needs a pad_only table keyed by pad ID.")
    owners = set()
    for number, pin in pins.items():
        where = f"{ref}.{number}"
        _assignment(where, pin, {"name", "pad_ids"})
        ids = pin["pad_ids"]
        if (
            not _text(number)
            or not isinstance(pin["name"], str)
            or not isinstance(ids, list)
            or not ids
            or not all(map(_text, ids))
        ):
            raise _invalid(f"{where} needs a number, name and physical pad IDs.")
        for pad in ids:
            if pad in owners or pad in pad_only:
                raise _invalid(f"{where} repeats physical pad {pad}.")
            owners.add(pad)
    by_number = {}
    for pad, row in pad_only.items():
        where = f"{ref} pad {pad}"
        _assignment(where, row, {"number"})
        n = row["number"]
        if not _text(pad) or (not _text(n) and n != "") or n in pins:
            raise _invalid(f"{where} needs a separate pad number or an empty string.")
        if n == "" and row["state"] == "connected":
            raise _invalid(f"{where} cannot assign a net to an unnumbered pad.")
        assignment = row["state"], row.get("net")
        if n and by_number.setdefault(n, assignment) != assignment:
            raise _invalid(f"{where} conflicts with another pad numbered {n}.")

    shorts = part.get("shorts", [])
    if not isinstance(shorts, list):
        raise _invalid(f"{ref} needs a list of internal shorts.")
    grouped = set()
    for short in shorts:
        if (
            not isinstance(short, dict)
            or set(short) != {"source", "pins"}
            or not _text(short["source"])
        ):
            raise _invalid(f"{ref} needs pins and a source for each internal short.")
        pole = short["pins"]
        if (
            not isinstance(pole, list)
            or len(pole) < 2
            or not all(_text(n) and n in pins for n in pole)
            or len(set(pole)) != len(pole)
            or grouped.intersection(pole)
        ):
            raise _invalid(
                f"{ref} has invalid or repeated internal short pins {pole!r}."
            )
        grouped.update(pole)
        assignments = {
            n: pins[n].get("net") for n in pole if pins[n]["state"] != "unverified"
        }
        if (
            any(pins[n]["state"] == "mechanical" for n in pole)
            or len(set(assignments.values())) > 1
        ):
            raise _invalid(
                f"{ref} internal short conflicts at {assignments} ({short['source']})."
            )


def _index(ref, library, kind, key):
    rows = library.get(kind)
    if not isinstance(rows, list) or not rows:
        raise _invalid(f"{ref} needs inspected {kind}.")
    index = {}
    for row in rows:
        if not isinstance(row, dict) or not _text(row.get(key)) or row[key] in index:
            raise _invalid(f"{ref} has missing or duplicate {key} in {kind}.")
        index[row[key]] = row
    return index


def _resolve_part(part, library):
    ref = part["ref"]
    if not isinstance(library, dict) or any(
        library.get(k) != part[k] for k in ("lcsc", "device", "symbol", "footprint")
    ):
        raise _invalid(f"{ref} does not match the inspected library identity.")
    symbols = _index(ref, library, "pins", "pinNumber")
    _index(ref, library, "pins", "pinId")
    pads = _index(ref, library, "pads", "padId")
    if set(symbols) != set(part["pins"]):
        raise _invalid(
            f"{ref} symbol pin mismatch {sorted(symbols.keys() ^ part['pins'].keys())}."
        )
    turns = part.setdefault("rotation", 0) // 90
    cx, cy = part["anchor"]

    def point(x, y):
        if not all(type(v) in (int, float) and abs(v) <= 2**31 - 1 for v in (x, y)):
            raise _invalid(f"{ref} has invalid symbol coordinates.")
        for _ in range(turns):
            x, y = -y, x
        return cx + x, cy + y

    bounds = library.get("bounds")
    part["bounds"] = None
    if bounds is not None:
        if not isinstance(bounds, list) or len(bounds) != 4:
            raise _invalid(f"{ref} needs four local symbol bounds.")
        a, b = point(*bounds[:2]), point(*bounds[2:])
        if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
            raise _invalid(f"{ref} has inverted or empty symbol bounds.")
        part["bounds"] = [
            min(a[0], b[0]),
            min(a[1], b[1]),
            max(a[0], b[0]),
            max(a[1], b[1]),
        ]

    def claim(pad, number):
        if pads.pop(pad, {}).get("padNumber") != number:
            raise _invalid(f"{ref} pad {pad} missing or not numbered {number!r}.")

    for number, pin in part["pins"].items():
        symbol = symbols[number]
        if symbol.get("pinName") != pin["name"] or symbol.get("side") not in _SIDES:
            raise _invalid(f"{ref}.{number} symbol pin name or side mismatch.")
        for pad in pin["pad_ids"]:
            claim(pad, number)
        pin["x"], pin["y"] = point(symbol.get("x"), symbol.get("y"))
        pin["side"] = _SIDES[(_SIDES.index(symbol["side"]) + turns) % 4]
        pin["pin_id"] = symbol["pinId"]
        pin.setdefault("net", None)
    for pad, row in part.setdefault("pad_only", {}).items():
        claim(pad, row["number"])
        row.setdefault("net", None)
    if pads:
        raise _invalid(f"{ref} has unassigned physical pads {sorted(pads)}.")


def resolve_terminals(spec: dict, libraries: dict) -> dict:
    """Check a v2 design against one selected inspect_library match per reference.

    Coordinates are in 0.01 inch units, Y up. Only connected pins get named stubs.
    Verification covers supplied assignments and geometry, never native readback.
    """
    _parsed_spec(spec, allow_preview=True)
    if spec["schema_version"] != 2:
        raise _invalid("Terminal previews need schema_version 2.")
    components = [deepcopy(part) for part in spec["components"]]
    if not isinstance(libraries, dict) or set(libraries) != {
        p["ref"] for p in components
    }:
        raise _invalid("Supply one library match per reference.")
    diagnostics, wires, segments = [], [], []
    poles = defaultdict(set)
    for part in components:
        ref = part["ref"]
        _resolve_part(part, libraries[ref])
        common = {n: s["pins"][0] for s in part.get("shorts", []) for n in s["pins"]}
        for pad, row in part["pad_only"].items():
            if row["state"] == "unverified":
                diagnostics.append(
                    {
                        "code": "UNVERIFIED_PAD",
                        "ref": ref,
                        "pad": pad,
                        "source": row["source"],
                    }
                )
            if row["net"]:
                poles[row["net"]].add((ref, row["number"]))
        for number, pin in part["pins"].items():
            x, y, net = pin["x"], pin["y"], pin["net"]
            dx, dy = _DELTAS[_SIDES.index(pin["side"])] if net else (0, 0)
            line = [x, y, x + dx, y + dy]
            segments.append(
                (
                    f"{ref}.{number}",
                    min(x, x + dx),
                    min(y, y + dy),
                    max(x, x + dx),
                    max(y, y + dy),
                )
            )
            if net:
                poles[net].add((ref, common.get(number, number)))
                wires.append({"ref": ref, "number": number, "net": net, "line": line})
            elif pin["state"] == "unverified":
                diagnostics.append(
                    {
                        "code": "UNVERIFIED_PIN",
                        "ref": ref,
                        "pin": number,
                        "source": pin["source"],
                    }
                )
    symbol_nets = {wire["net"] for wire in wires}
    for net, ends in poles.items():
        if net not in symbol_nets:
            diagnostics.append(
                {"code": "NO_SYMBOL_NET", "net": net, "terminals": sorted(ends)}
            )
        if len(ends) < 2:
            diagnostics.append(
                {"code": "SINGLE_POLE", "net": net, "terminals": sorted(ends)}
            )
    for (a, x0, y0, x1, y1), (b, u0, v0, u1, v1) in combinations(segments, 2):
        if x0 <= u1 and u0 <= x1 and y0 <= v1 and v0 <= y1:
            diagnostics.append({"code": "STUB_COLLISION", "pins": [a, b]})
    plan = {
        "status": "unverified" if diagnostics else "verified",
        "native_verified": False,
        "components": components,
        "wires": wires,
        "diagnostics": diagnostics,
    }
    return plan | {"binding_sha256": digest(plan)}


def _audit_pads(schematic, parts, ids, issues):
    pcb = schematic.board.pcb
    attrs = attributes(pcb)
    nets = {}
    for row in pcb.of("PAD_NET"):
        kind, owner, n, local = decode(row.key[2])
        key = owner, n, local
        if kind != "PAD_NET" or key in nets:
            raise ValueError(f"Ambiguous pad identity at {row.location()}")
        nets[key] = row
    missing = set(parts)
    observations = []
    for owner in pcb.of("COMPONENT"):
        key = owner.key[2]
        fields = attrs[key]
        ref = value(fields, "Designator")
        attr_uid = value(fields, "Unique ID")
        uid = owner.body.get("attrs", {}).get("Unique ID", attr_uid)
        if (
            ref not in missing
            or not uid
            or ids.get(ref) != uid
            or ("Unique ID" in fields and attr_uid != uid)
        ):
            issues.append(
                {"code": "PCB_OWNER_MISMATCH", "ref": ref, "source": owner.location()}
            )
            continue
        missing.remove(ref)
        part = parts[ref]
        expected = {
            (n, pad): pin["net"] or ""
            for n, pin in part["pins"].items()
            for pad in pin["pad_ids"]
        }
        expected.update(
            {(p["number"], pad): p["net"] or "" for pad, p in part["pad_only"].items()}
        )
        binding = schematic.project.binding(fields, "Footprint")
        definition = schematic.project.documents.get(binding)
        if not definition or definition[0].kind != "FOOTPRINT":
            issues.append(
                {"code": "MISSING_FOOTPRINT", "ref": ref, "source": owner.location()}
            )
            continue
        for pad in definition[0].of("PAD"):
            n, local = pad.body["num"], pad.key[2]
            row = nets.pop((key, n, local), None)
            actual = row.body.get("padNet") if row else None
            evidence = {
                "ref": ref,
                "component": uid,
                "number": n,
                "pad": local,
                "net": actual,
                "definition": pad.location(),
                "source": row.location() if row else None,
            }
            observations.append(evidence)
            wanted = expected.pop((n, local), None)
            if wanted is None or actual != wanted:
                issues.append({"code": "PAD_MISMATCH", "expected": wanted, **evidence})
        for n, local in sorted(expected):
            issues.append(
                {
                    "code": "MISSING_PAD",
                    "ref": ref,
                    "number": n,
                    "pad": local,
                    "source": owner.location(),
                }
            )
    for ref in sorted(missing):
        issues.append({"code": "MISSING_COMPONENT", "ref": ref})
    for row in nets.values():
        issues.append({"code": "UNMATCHED_PAD_NET", "source": row.location()})
    return observations


def audit_terminals(plan: dict, schematic: Schematic) -> dict:
    """Compare one complete terminal plan with saved pin groups and physical pads.

    This strict comparison requires unique references and exact named groups.
    Device sourcing, native ERC and copper connectivity need independent checks.
    """
    if digest({k: v for k, v in plan.items() if k != "binding_sha256"}) != plan.get(
        "binding_sha256"
    ):
        raise ValueError("Changed terminal plan")
    graph = schematic.graph(include_pcb=False)
    issues = [*plan["diagnostics"], *graph["diagnostics"]]
    parts = {p["ref"]: p for p in plan["components"]}
    expected = {
        (ref, n): pin for ref, p in parts.items() for n, pin in p["pins"].items()
    }
    ids = {}
    refs = {}
    named = set()
    placed = set()
    for group in graph["groups"]:
        for name in group["names"]:
            if name in named:
                issues.append(
                    {"code": "SPLIT_NET", "net": name, "labels": group["labels"]}
                )
            named.add(name)
        for observed in group["pins"]:
            ref, n, uid = observed["ref"], observed["pin"], observed["component"]
            pin = expected.pop((ref, n), None)
            if (
                not pin
                or ids.setdefault(ref, uid) != uid
                or refs.setdefault(uid, ref) != ref
            ):
                issues.append({"code": "UNEXPECTED_PIN", "observed": observed})
                continue
            owner = observed["owner"]
            occurrence = observed["instance"], owner["id"]
            if occurrence not in placed:
                placed.add(occurrence)
                sheet = schematic.pages[observed["instance"]]
                component = sheet.components[owner["id"]]
                body = component.record.body
                body_uid = body.get("attrs", {}).get("Unique ID", component.uid)
                if (
                    not sheet.overlay
                    and value(component.attrs, "Unique ID", body_uid) != body_uid
                ):
                    issues.append(
                        {
                            "code": "SCHEMATIC_OWNER_MISMATCH",
                            "ref": ref,
                            "source": owner,
                        }
                    )
                if (
                    body.get("isMirror")
                    or body["rotation"] != parts[ref]["rotation"]
                    or list(_xy(body)) != parts[ref]["anchor"]
                ):
                    issues.append(
                        {"code": "PLACEMENT_MISMATCH", "ref": ref, "source": owner}
                    )
            names = [pin["net"]] if pin["net"] else []
            if (
                pin["name"] != observed["name"]
                or pin["pin_id"] != observed["source"]["id"]
                or [round(pin["x"], 8), round(pin["y"], 8)] != observed["point"]
                or group["names"] != names
                or observed["nc"] != (pin["state"] in ("nc", "mechanical"))
            ):
                issues.append(
                    {
                        "code": "PIN_MISMATCH",
                        "expected": pin,
                        "observed": observed,
                        "names": group["names"],
                    }
                )
    for (ref, n), pin in sorted(expected.items()):
        issues.append(
            {"code": "MISSING_PIN", "ref": ref, "pin": n, "source": pin["source"]}
        )
    pads = []
    if len(schematic.board.pcbs) == 1:
        pads = _audit_pads(schematic, parts, ids, issues)
    else:
        issues.append({"code": "PCB_UNRESOLVED"})
    return {
        "status": "unverified" if issues else "verified",
        "native_verified": False,
        "baseline": graph["baseline"],
        "board": graph["board"],
        "binding_sha256": plan["binding_sha256"],
        "pcb": schematic.board.pcb.uuid if len(schematic.board.pcbs) == 1 else None,
        "groups": graph["groups"],
        "pads": pads,
        "diagnostics": issues,
    }
