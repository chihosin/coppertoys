"""Compare saved Pro library definitions against native library inspection."""

from collections import Counter
from math import isfinite

from .library import Library, _model
from .schematic import attributes, value


def _number(n):
    if type(n) not in (int, float):
        raise ValueError("Expected a numeric pad measurement")
    # Remove floating point noise from unit conversion, without applying a fab tolerance.
    if not isfinite(n):
        raise ValueError("Non-finite pad measurement")
    return round(n, 6)


def _pad(number, shape, x, y, width, height):
    return {
        "number": number,
        "shape": shape,
        "x": _number(x),
        "y": _number(y),
        "width": _number(width),
        "height": _number(height),
    }


def _embedded(project, device, result):
    library = Library(project)
    health = library.health()
    assets = {item["uuid"]: item for item in health["assets"]}

    def document(uid, kind):
        if uid not in assets or assets[uid]["kind"] != kind:
            raise ValueError(f"Expected an embedded {kind} with UUID {uid}")
        return library.docs[uid]

    doc = document(device, "DEVICE")
    (meta,) = doc.of("META")
    props = meta.body["attributes"]
    symbol = document(props["Symbol"], "SYMBOL")
    footprint = document(props["Footprint"], "FOOTPRINT")
    selected = {"device": device, "symbol": symbol.uuid, "footprint": footprint.uuid}
    result["assets"] = {key: assets[uid] for key, uid in selected.items()}
    for issue in health["issues"]:
        if issue["uuid"] in selected.values():
            target = (
                "conflicts"
                if issue["code"]
                in ("INSTANCE_OVERRIDE", "DUPLICATE_RECORD", "WRONG_BINDING")
                else "incomplete"
            )
            result[target].append(issue["code"])
    fields = attributes(symbol)
    symbol_pins = symbol.of("PIN")
    if len({p.body.get("partId") for p in symbol_pins}) > 1:
        result["incomplete"].append("multi_unit_symbol")
    pins = []
    for pin in symbol_pins:
        attrs = fields.get(pin.key[2], {})
        pins.append(
            {"number": value(attrs, "Pin Number"), "name": value(attrs, "Pin Name")}
        )
    pads = []
    for atom in footprint.of("PAD"):
        p = atom.body
        land = p["defaultPad"]
        if (
            p["layerId"] != 1
            or p.get("padAngle", 0)
            or p.get("specialPad")
            or (p.get("hole") or {}).get("width")
            or land.get("radius")
        ):
            result["incomplete"].append("embedded_pad_geometry")
        pads.append(
            _pad(
                p.get("num"),
                land["padType"],
                p["centerX"],
                p["centerY"],
                land["width"],
                land["height"],
            )
        )
    result["embedded_model"] = next(
        m for m in health["models"] if m["device"] == device
    )
    return {
        "lcsc": props.get("Supplier Part"),
        "variant": props.get("Manufacturer Part"),
        "pins": pins,
        "pads": pads,
    }


def _pro(evidence, embedded, result):
    if not isinstance(evidence, dict) or evidence.get("status") != "inspected":
        result["incomplete"].append("failed_pro_inspection")
        return None
    if evidence.get("lcsc") != embedded["lcsc"]:
        result["conflicts"].append("pro_inspection")
        return None
    matches = evidence.get("matches")
    if not isinstance(matches, list) or len(matches) != 1:
        result["incomplete"].append("ambiguous_pro_device")
        return None
    row = matches[0]
    for kind, asset in result["assets"].items():
        uid, _, library = asset["identity"].partition("|")
        native_library = row.get(kind + "_library", row.get("library"))
        if not library and uid == asset["uuid"]:
            result["incomplete"].append("missing_" + kind + "_source")
        elif row[kind] != uid or (library and library != native_library):
            result["conflicts"].append("pro_" + kind + "_identity")
        if not native_library:
            result["incomplete"].append("missing_pro_" + kind + "_library")
    if (
        row["footprintGeometry"]["uuid"] != row["footprint"]
        or row["footprintGeometry"]["pads"] != row["pads"]
    ):
        result["conflicts"].append("pro_footprint_geometry")
    props = row["properties"]
    if props.get("Supplier Part") != row["lcsc"]:
        result["conflicts"].append("pro_supplier_identity")
    model = row.get("model_3d")
    if isinstance(model, dict) and any(
        (props.get(key) or None) != model.get(field)
        for key, field in (
            ("3D Model", "uuid"),
            ("3D Model Title", "title"),
            ("3D Model Transform", "transform"),
        )
    ):
        result["conflicts"].append("pro_model_binding")
    pins = [{"number": p["pinNumber"], "name": p["pinName"]} for p in row["pins"]]
    pads = []
    for p in row["pads"]:
        if p["layerIds"] != [1] or p["rotation"] or p["type"] != "NORMAL":
            result["incomplete"].append("pro_pad_geometry")
        pads.append(
            _pad(p["padNumber"], p["shape"], p["x"], p["y"], p["width"], p["height"])
        )
    return {
        "lcsc": row["lcsc"],
        "variant": props.get("Manufacturer Part"),
        "pins": pins,
        "pads": pads,
        "model_3d": model,
        "symbol_library": row.get("symbol_library", row["library"]),
        "footprint_library": row.get("footprint_library", row["library"]),
        **{key: row[key] for key in ("device", "library", "symbol", "footprint")},
    }


def _mapping(data, source, missing):
    for key in ("pins", "pads"):
        rows = data[key]
        numbers = [p["number"] for p in rows]
        if (
            not rows
            or not all(isinstance(n, str) and n.strip() for n in numbers)
            or len(set(numbers)) != len(rows)
        ):
            missing.append(f"{source}_ambiguous_{key}")
        rows.sort(key=lambda p: str(p["number"]))
    if not all(isinstance(p["name"], str) and p["name"] for p in data["pins"]):
        missing.append(source + "_pin_names")
    if any(
        p["shape"] not in ("RECT", "ELLIPSE", "OVAL")
        or min(p["width"], p["height"]) <= 0
        for p in data["pads"]
    ):
        missing.append(source + "_pad_geometry")
    if Counter(p["number"] for p in data["pins"]) != Counter(
        p["number"] for p in data["pads"]
    ):
        missing.append(source + "_pin_pad_mapping")


def _compare_model(embedded, native, result):
    """Compare native binding and transform evidence without asserting physical fit."""
    if not isinstance(native, dict):
        result["incomplete"].append("missing_pro_model_binding")
        return
    native_model = _model(
        result["pro"]["device"],
        {
            "3D Model": native.get("uuid"),
            "3D Model Title": native.get("title"),
            "3D Model Transform": native.get("transform"),
        },
        {},
    )
    result["pro_model"] = native_model
    if not native_model["model"] or not embedded["model"]:
        result["incomplete"].append("missing_model_binding")
    elif embedded["status"] == "library_reference":
        if embedded["model"] != native_model["model"]:
            result["conflicts"].append("model_binding")
    elif embedded["model"] != native_model["model"]:
        result["incomplete"].append("unverified_model_binding")
    if embedded.get("values") is None or native_model.get("values") is None:
        result["incomplete"].append("missing_or_invalid_model_transform")
    elif embedded["values"] != native_model["values"]:
        result["conflicts"].append("model_transform")
    if native_model["title"] and embedded["title"] != native_model["title"]:
        result["conflicts"].append("model_title")


def compare_device(project, device, evidence):
    """Review one embedded DEVICE using saved SDK lib inspect output."""
    result = {"conflicts": [], "incomplete": [], "pad_units": "mil"}
    embedded = result["embedded"] = _embedded(project, device, result)
    _mapping(embedded, "embedded", result["incomplete"])
    for key in ("lcsc", "variant"):
        if not embedded[key]:
            result["incomplete"].append("embedded_" + key)
    inspected = result["pro"] = _pro(evidence, embedded, result)
    if inspected is not None:
        _mapping(inspected, "pro", result["incomplete"])
        for key in ("lcsc", "variant", "pins", "pads"):
            if not inspected[key]:
                result["incomplete"].append("pro_" + key)
            elif embedded[key] and inspected[key] != embedded[key]:
                result["conflicts"].append("embedded_" + key)
        _compare_model(result["embedded_model"], inspected["model_3d"], result)
    result["conflicts"] = sorted(set(result["conflicts"]))
    result["incomplete"] = sorted(set(result["incomplete"]))
    result.update(
        status="conflict"
        if result["conflicts"]
        else "incomplete"
        if result["incomplete"]
        else "matched",
        use="review_only",
        project_sha256=project.digest,
    )
    return result
