"""Compare a selected process with design targets and board readback."""

from __future__ import annotations

from copy import deepcopy
from math import isclose
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

from .._assessment import assessment, digest
from ..assembly import apply_variant, read_assembly
from ..electrical import route_sizes, spacing_table
from ..eprj3 import Project, decode, inventory
from ..native import read_check
from ..pcb import PCB
from ..pcb_rules import _resolve_scopes, _rule_inputs
from ..stackup import MIL, Stackup, copper_ids
from .document import load_profile
from .pcb import TARGETS
from .review import stack_measurements


class _Comparison(TypedDict):
    check: str
    layer: int | None
    units: str | None
    desired: object
    saved: object
    native: object
    supplier: object
    source: str
    status: Literal["measured", "failed", "unresolved", "review"]
    reason: NotRequired[str]
    net: NotRequired[str]
    rule: NotRequired[dict]
    saved_source: NotRequired[dict]
    native_rule: NotRequired[str]


def _row(
    check,
    process,
    *,
    desired=None,
    supplier=None,
    saved=None,
    native=None,
    layer=None,
    units=None,
) -> _Comparison:
    return {
        "check": check,
        "layer": layer,
        "units": units,
        "desired": desired,
        "saved": saved,
        "native": native,
        "supplier": supplier,
        "source": process["source"],
        "status": "measured",
    }


def _stack_rows(target, process, layers, saved, native):
    for key, field in (
        ("manufacturer", "vendor"),
        ("service", "service"),
        ("material", "material"),
        ("finish", "finish"),
        ("solderMask", "mask"),
        ("thicknessMm", "thicknessMm"),
        ("controlledImpedance", "controlledImpedance"),
        ("stackId", "stackId"),
    ):
        desired, supplier = target.get(key), process.get(field)
        row = _row(
            key,
            process,
            desired=desired,
            supplier=supplier,
            units="mm" if key == "thicknessMm" else None,
        )
        if desired is None or supplier is None:
            row.update(status="unresolved", reason="missing target or supplier option")
        elif key == "service" and (
            desired != supplier
            or desired == "coupon-preferred"
            or target.get("manufacturer") != process["vendor"]
        ):
            row.update(status="unresolved", reason="no verified service mapping")
        elif desired != supplier or (type(desired) is bool) != (type(supplier) is bool):
            row.update(status="failed", reason="supplier option differs from target")
        yield row

    weights = target.get("copperOz", [])
    count = _row(
        "layers",
        process,
        desired=len(weights) or None,
        supplier=len(layers),
        saved=len(saved.layers) if saved else None,
        native=len(native.layers) if native else None,
    )
    if weights and len(weights) != len(layers):
        count.update(status="failed", reason="target layer count differs from process")
    elif not weights or not saved or not native:
        count.update(
            status="unresolved", reason="missing target or physical stack readback"
        )
    yield count
    order = native or saved
    if not order:
        unknown = _row(
            "copperOz",
            process,
            units="oz",
            desired=weights or None,
            supplier={k: v["oz"] for k, v in layers.items()},
        )
        unknown.update(status="unresolved", reason="missing physical layer order")
        yield unknown
        return
    for i, layer in enumerate(order.layers):
        desired = weights[i] if len(weights) == len(layers) else None
        weight = _row(
            "copperOz",
            process,
            layer=layer,
            units="oz",
            desired=desired,
            supplier=layers[layer]["oz"],
        )
        if desired is None:
            weight.update(
                status="unresolved", reason="unknown target layer correspondence"
            )
        elif desired != weight["supplier"]:
            weight.update(status="failed", reason="copper weight differs at this layer")
        yield weight
        thickness = _row(
            "copperMm",
            process,
            layer=layer,
            units="mm",
            saved=saved.copper_mm[i] if saved else None,
            native=native.copper_mm[i] if native else None,
        )
        thickness.update(
            status="unresolved", reason="no documented conversion from nominal weight"
        )
        yield thickness
    physical = _row(
        "stackThicknessMm",
        process,
        units="mm",
        saved=stack_measurements(saved)["stackThicknessMm"] if saved else None,
        native=stack_measurements(native)["stackThicknessMm"] if native else None,
        desired=target.get("thicknessMm"),
    )
    physical.update(
        status="unresolved", reason="finished thickness needs process tolerances"
    )
    yield physical
    if len(weights) != len(order.layers):
        return
    for i, gap in enumerate(target.get("dielectrics", [])):
        dielectric = _row(
            "dielectricMm",
            process,
            layer=order.layers[i],
            units="mm",
            desired=gap["thicknessMm"],
            saved=saved.dielectric_mm[i] if saved else None,
            native=native.dielectric_mm[i] if native else None,
        )
        if not isclose(gap["thicknessMm"], order.dielectric_mm[i], abs_tol=1e-9):
            dielectric.update(
                status="failed",
                reason="dielectric below this layer differs from target",
            )
        else:
            dielectric.update(
                status="unresolved", reason="missing supplier dielectric specification"
            )
        yield dielectric


_PAIRS = {
    ("track", "track"): ("track_clearance_mil", "Track", "Track"),
    ("track", "via"): ("track_clearance_mil", "Track", "Via"),
    ("pour", "track"): ("pour_clearance_mil", "Copper/Plane Zone", "Track"),
    ("pour", "via"): ("pour_clearance_mil", "Copper/Plane Zone", "Via"),
    ("pour", "pour"): ("pour_clearance_mil", "Copper/Plane Zone", "Copper/Plane Zone"),
}


def _native_limit(row, native, pair):
    net = row["net"]
    unrelated = "Safe Spacing" if row["check"] == "width" else "Track"
    if native.get("region") and all(
        region.keys() - {"name", "type"} == {unrelated} for region in native["region"]
    ):
        native = dict(native, region=[])
    if row["check"] == "width":
        width = route_sizes(native, net)["width_mm"]
        row.update(native=width["min"], native_rule=width["rule"])
    else:
        table = spacing_table(native, net)
        left, right = pair
        row.update(native=table["mm"][left][right], native_rule=table["rule"])


def _saved_limit(row, entry, rules, native, pair):
    from ..layout_rules import _single

    if not entry or entry["priority_status"] == "unresolved":
        raise ValueError("missing or ambiguous saved rule")
    row["saved_source"] = entry["source"]
    context = rules[entry["rule"]].body["ruleContext"]
    if row["check"] == "width":
        _single(context["track"])
        row["saved"] = entry["limits_mm"]["width"][0]["min"]
    if "native_rule" not in row:
        return
    if entry["rule"] != row["native_rule"]:
        raise ValueError("saved and native selectors differ")
    if row["check"] == "gap":
        (saved,) = context["safeSpacing"]
        if context["isForAll"] != "ALL" or not saved["isOpen"] or saved["layerId"] != 1:
            raise ValueError("unverified saved spacing layers")
        labels = native["configuration"]["config"]["Spacing"]["Safe Spacing"][
            entry["rule"]
        ]["row"]
        col, index = sorted(labels.index(label) for label in pair)
        matrix = entry["limits_mm"]["spacing"][0]["table"]
        if len(matrix) != len(labels):
            raise ValueError("unverified spacing table correspondence")
        row["saved"] = matrix[index][col]


def _compare_limit(row):
    rule = row["rule"]
    error = rule.get("uncertainty", 0)
    minima = [v for v in (row["desired"], row["saved"], row["native"]) if v is not None]
    if minima and min(minima) < rule["minimum"] - error - 1e-10:
        row.update(status="failed", reason="minimum below process limit")
    elif row["status"] == "unresolved":
        return row
    elif (
        row["saved"] is not None
        and row["native"] is not None
        and not isclose(row["saved"], row["native"], rel_tol=0, abs_tol=1e-8)
    ):
        row.update(status="failed", reason="saved and native limits differ")
    elif row["desired"] is None:
        row.update(status="unresolved", reason="missing design minimum")
    elif error and min(minima) < rule["minimum"] + error:
        row.update(status="unresolved", reason="threshold within uncertainty")
    return row


def _rule_rows(target, process, inputs, native, requests):
    nets = sorted(inputs.settings.keys() - {""})
    selectors = {net: list(inputs.nets.get(net, ())) for net in nets}
    for (net, _), entries in inputs.pairs.items():
        if net in selectors:
            selectors[net].extend(entries)
    regional = set()
    for atom, scope in inputs.shared:
        if isinstance(scope, list) and scope[:1] == ["REGION"]:
            kinds = set()
            for field in ("ruleKeyValue", "copperValue", "innerPlaneValue"):
                kinds.update(atom.body.get(field) or {})
            regional.update(kinds or {"TRACK", "SAFE"})
    effective = {}
    for net in nets:
        effective[net], _ = _resolve_scopes(
            inputs.rules,
            inputs.shared + selectors[net],
            inputs.settings,
            inputs.classes,
            net,
            None,
            (),
        )
    for request in requests:
        rule = request["rule"]
        row = _row(
            request["check"],
            process,
            layer=rule["layer"],
            units=request["units"],
            supplier=rule["minimum"],
        )
        row["rule"] = rule
        pair = tuple(sorted(rule.get("pair", ()))) if "reason" not in request else ()
        if (
            rule["check"] == "gap"
            and rule.get("relation") == "different"
            and pair in _PAIRS
        ):
            field, *labels = _PAIRS[pair]
            kind = "SAFE"
        elif (
            rule["check"] == "width"
            and pair == ("track", "track")
            and rule.get("relation") == "same"
        ):
            field, labels, kind = "track_min_mil", [], "TRACK"
        else:
            reason = "no matching design rule scope"
            if rule["check"] == "finished" and "compensation_mm" not in rule:
                reason = "unknown plating compensation for finished holes"
            row.update(
                status="unresolved",
                reason=request.get("reason", reason),
            )
            yield row
            continue
        if field in target:
            row["desired"] = target[field] * MIL
        if not nets or kind in regional:
            row.update(
                status="unresolved",
                reason="missing nets or unresolved region selectors",
            )
            yield _compare_limit(row)
            continue
        for net in nets:
            result = row.copy()
            result["net"] = net
            try:
                _native_limit(result, native, labels)
            except (KeyError, TypeError, IndexError, ValueError, AttributeError) as exc:
                result.update(
                    status="unresolved", reason=f"unverified native rule: {exc}"
                )
            try:
                _saved_limit(
                    result, effective[net].get(kind), inputs.rules[kind], native, labels
                )
            except (KeyError, TypeError, IndexError, ValueError, AttributeError) as exc:
                result.update(
                    status="unresolved", reason=f"unverified rule correspondence: {exc}"
                )
            yield _compare_limit(result)


def compare_process(profile_path, manifest, *, check, process, variant):
    """Compare supplied process limits without opening Pro or measuring geometry."""
    from ..dfm import _process_layers, _process_rules

    process, variant = deepcopy(process), deepcopy(variant)
    project = Project.read(manifest)
    profile = load_profile(profile_path)
    data = profile.data
    targets = {
        key: doc
        for key, doc in data["files"].items()
        if key in TARGETS and doc.get("format") == TARGETS[key]
    }
    proof = read_check(Path(check), project)
    report = proof["report"]
    parts = apply_variant(read_assembly(project), variant)
    pcb = PCB(project)
    records = [(a.header, a.body) for a in pcb.doc.atoms]
    layer_ids = copper_ids(records)
    layers = _process_layers(process, layer_ids)
    saved = Stackup.read(records) if pcb.doc.of("LAYER_PHYS") else None
    native = Stackup.read(records, report["stackup"]) if report.get("stackup") else None
    evidence = {
        "project_sha256": project.digest,
        "board": pcb.board.uuid,
        "pcb": pcb.doc.uuid,
        "check_sha256": proof["sha256"],
        "native_status": proof["summary"].get("status"),
        "design_profile_sha256": profile.digest,
        "targets": data["sources"],
        "variant_sha256": digest(variant),
        "variant": variant["name"],
        "fit": {part.ref: part.fit for part in parts},
        "profile_sha256": digest(process),
        "profile": process["id"],
        "layers": (native or saved).layers if native or saved else None,
        **{key: process[key] for key in ("vendor", "service", "revision", "source")},
    }
    rows = list(_stack_rows(targets.get("stackup", {}), process, layers, saved, native))
    if {"smt", "manual"} <= set(evidence["fit"].values()):
        assembly = _row("assembly", process, desired=evidence["fit"])
        assembly.update(
            status="review", reason="verify mixed manual and SMT installation"
        )
        rows.append(assembly)
    requests = _process_rules(process, layer_ids)
    rows.extend(
        _rule_rows(
            targets.get("rules", {}).get("defaults", {}),
            process,
            _rule_inputs(pcb),
            report.get("ruleSet", {}),
            requests,
        )
    )
    requested = [
        {"check": r["check"], "layer": r["layer"], "net": r.get("net")} for r in rows
    ]
    profile.verify()
    if (
        inventory(project.manifest.parent) != project.files
        or decode(Path(check).read_bytes()) != proof
    ):
        raise ValueError("Changed process comparison inputs")
    return assessment(evidence, requested, rows, excluded=process.get("exceptions", ()))
