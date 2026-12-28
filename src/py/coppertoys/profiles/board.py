"""Separate lossless local capture from a deterministic review bundle."""

from __future__ import annotations

import json
import tempfile
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path

from ..eprj3 import digest, inventory
from ..stackup import Stackup
from ..transaction import publish_directory
from .capture import RULES, Capture, capture_board

# Free-form names and open records stay in the local snapshot.
_GROUPS = {
    "Spacing": {"Safe Spacing", "Other Spacing", "Creepage Distance"},
    "Physics": {
        "Track",
        "Net Length Range",
        "Net Length Tolerance",
        "Differential Pair",
        "Blind/Buried Via",
        "Via Size",
        "Height",
    },
    "Plane": {"Plane Zone", "Copper Zone"},
    "Expansion": {"Solder Mask Expansion", "Paste Mask Expansion"},
    "Copper Analysis": {
        "Acute Angle",
        "Hole Falls on Pad",
        "Bare Track Ends",
        "Pad Hole Ring",
        "Track Neckdown",
        "Short Circuit Prompt",
        "Minimum Copper Width",
    },
    "Drill Hole Analysis": {"No Connected Vias", "Hole Size", "NPTH to Copper"},
    "Silkscreen Analysis": {
        "Silkscreen to Pad",
        "Silkscreen to Hole",
        "Silkscreen Line Width",
    },
    "Solder Mask Analysis": {
        "Solder Mask Bridge",
        "SMask Opening Copper",
        "Pad Negative Opening",
    },
}
_NAMES = {
    "safe",
    "zone",
    "track",
    "via",
    "t",
    "v",
    "copperThickness1oz",
    "copperThickness2oz",
    "Plane_innerPlane",
    "Copper_copperRegion",
    "otherClearance",
    "creepage",
    "netLength",
    "netLengthTolerance",
    "differentialPair",
    "blindVia",
    "viaSize",
    "height",
    "innerPlane",
    "copperRegion",
    "solderMaskExpansion",
    "pasteMaskExpansion",
}
_FIELDS = {
    "editName",
    "unit",
    "isSetDefault",
    "form",
    "row",
    "column",
    "status",
    "tables",
    "content",
    "data",
    "connectMode",
    "creepageDistance",
    "defaultValue",
    "device2device",
    "diffPairSpacingTables",
    "differentailPairLenTolerMax",
    "hole2Hole",
    "ignoreLayer",
    "lineAngle",
    "lineClearance",
    "lineWidth",
    "maxHeight",
    "maxValue",
    "minValue",
    "multiLayerPadModel",
    "netLengthMax",
    "netLengthMin",
    "netLengthTolerance",
    "padBottomlayerExpansion",
    "padToplayerExpansion",
    "singleLayerPadModel",
    "strokeWidthTables",
    "table",
    "testPointBottomlayerExpansion",
    "testPointToplayerExpansion",
    "thru2Smd",
    "toleranceUnit",
    "trackConnectMode",
    "trackConnectModel",
    "viaBottomlayerExpansion",
    "viaInnerdiameterDefault",
    "viaInnerdiameterMax",
    "viaInnerdiameterMin",
    "viaOuterdiameterDefault",
    "viaOuterdiameterMax",
    "viaOuterdiameterMin",
    "viaToplayerExpansion",
}
_VALUES = _NAMES | {
    "mil",
    "mm",
    "Board Outline",
    "Copper/Plane Zone",
    "Fill Region/Teardrop",
    "Hole",
    "SMD Pad",
    "SMD Test Point",
    "Slot Region",
    "TH Pad",
    "TH Test Point",
    "Text/Image",
    "Track",
    "Line",
    "Via",
}
_LAYER = {
    "layerId",
    "layerType",
    "kind",
    "material",
    "thickness",
    "permittivity",
    "lossTangent",
    "isKeepIsland",
    "zIndex",
}


def _known(value):
    if isinstance(value, dict):
        return all(
            (k in _FIELDS or k.isdecimal() and len(k) <= 3) and _known(v)
            for k, v in value.items()
        )
    if isinstance(value, list):
        return all(_known(v) for v in value)
    return not isinstance(value, str) or value in _VALUES


def _configuration(value, omitted):
    result = {}
    if value.keys() - {"config", "name"}:
        omitted.append("unknown configuration fields")
    omitted.append("configuration.name")
    for group, types in value["config"].items():
        if group not in _GROUPS or not isinstance(types, dict):
            omitted.append("unknown rule group")
            continue
        result[group] = {}
        for kind, defs in types.items():
            if kind in _GROUPS[group] and defs == []:
                result[group][kind] = []
                continue
            if kind not in _GROUPS[group] or not isinstance(defs, dict):
                omitted.append("unknown rule type")
                continue
            accepted = result[group][kind] = {}
            for name, definition in defs.items():
                if name not in _NAMES:
                    omitted.append(f"{kind}: target-bound definition")
                elif not isinstance(definition, dict) or not _known(definition):
                    omitted.append(f"{kind}: unknown definition fields")
                else:
                    accepted[name] = deepcopy(definition)
    return {"config": result}


def _observed(value, omitted):
    if value.keys() - {"layers", "unit", "totalThickness"}:
        omitted.append("unknown stack fields")
    result = {
        k: v
        for k, v in value.items()
        if (k == "unit" and v == "mil")
        or (k == "totalThickness" and type(v) in (int, float))
    }
    result["layers"] = []
    for layer in value["layers"]:
        if "layerName" in layer:
            omitted.append("layerName")
        if layer.keys() - _LAYER - {"layerName"}:
            omitted.append("unknown layer fields")
        entry = {}
        for k, v in layer.items():
            if k not in _LAYER:
                continue
            if (
                isinstance(v, (dict, list))
                or isinstance(v, str)
                and v
                not in {
                    "",
                    "FR4",
                    "FR-4",
                    "Copper",
                    "copper",
                    "dielectric",
                    "other",
                    "TOP",
                    "SIGNAL",
                    "PLANE",
                    "BOTTOM",
                    "SUBSTRATE",
                    "TOP_SILK",
                    "BOT_SILK",
                    "TOP_PASTE_MASK",
                    "BOT_PASTE_MASK",
                    "TOP_SOLDER_MASK",
                    "BOT_SOLDER_MASK",
                }
            ):
                omitted.append("unknown " + k)
            else:
                entry[k] = v
        if (
            layer.get("kind") not in ("copper", "dielectric")
            and not {"kind", "layerType"} <= entry.keys()
        ):
            continue
        result["layers"].append(entry)
    return result


def validate_board_file(role, data):
    if "format" in data:
        keys = RULES if role == "rules" else ("stackup", "physical")
        if (
            data.get("format") != f"easyeda.{role}.v1"
            or data.get("access") != "review"
            or not isinstance(data.get("payload"), dict)
        ):
            raise ValueError(f"Invalid {role} wrapper")
        coverage = data.get("coverage")
        if (
            not isinstance(coverage, dict)
            or set(coverage) != set(keys)
            or set(data["payload"]) - set(keys)
        ):
            raise ValueError(f"Invalid {role} coverage")
        for key, status in coverage.items():
            if status not in (
                "ok",
                "empty",
                "unsupported",
                "malformed",
                "timeout",
                "error",
                "oversized",
                "local",
                "conflict",
            ) or (status == "ok") != (key in data["payload"]):
                raise ValueError(f"Inconsistent {key} coverage")
        if not isinstance(data.get("omitted"), list) or not all(
            isinstance(v, str) for v in data["omitted"]
        ):
            raise ValueError("Invalid omission list")
        payload = data["payload"]
    elif role == "rules":
        if not set(RULES) <= data.keys():
            raise ValueError("Incomplete draft rule snapshot")
        payload = data
    else:
        payload = {"stackup": data}
    for k, v in payload.items():
        if k in ("region", "net"):
            if not isinstance(v, list) or not all(isinstance(r, dict) for r in v):
                raise ValueError(f"Invalid {k} rows")
        elif not isinstance(v, dict):
            raise ValueError(f"Expected object for {k}")
        elif k == "configuration":
            if not isinstance(v.get("config"), dict) or not v["config"]:
                raise ValueError("Missing rule definitions")
        elif k == "net_by_net" and not all(
            isinstance(rows, list) and all(isinstance(r, dict) for r in rows)
            for rows in v.values()
        ):
            raise ValueError("Invalid pair rows")
        elif k == "stackup":
            try:
                Stackup.read(None, v)
            except (KeyError, TypeError, AttributeError) as exc:
                raise ValueError("Malformed observed stack") from exc
        elif k == "physical" and not (
            type(v.get("layerCount")) is int
            and isinstance(v.get("name"), str)
            and isinstance(v.get("list"), list)
            and v["list"]
            and all(isinstance(r, dict) for r in v["list"])
        ):
            raise ValueError("Expected a physical configuration")


def _bundle(capture, role, keys):
    payload, coverage, omitted = {}, {}, []
    for k in keys:
        status = capture.scopes[k]["status"]
        coverage[k] = status
        if status != "ok":
            continue
        value = capture.value(k)
        if k == "configuration":
            portable = _configuration(value, omitted)
            if not portable["config"] or any(
                v.startswith("configuration:") for v in capture.issues
            ):
                coverage[k] = "conflict"
            else:
                payload[k] = portable
        elif k == "stackup":
            if any(s.startswith("stackup:") for s in capture.issues):
                coverage[k] = "conflict"
            else:
                payload[k] = _observed(value, omitted)
        elif k == "net" and capture.unmatched_nets:
            coverage[k] = "conflict"
            omitted.append("unreconciled net assignments")
        elif k == "physical" or (any(value.values()) if k == "net_by_net" else value):
            coverage[k] = "local"
            omitted.append(k)
        else:
            if k == "net_by_net":
                allowed = set().union(*_GROUPS.values())
                payload[k] = {key: [] for key in value if key in allowed}
                if value.keys() - allowed:
                    omitted.append("unknown pair fields")
            else:
                payload[k] = []
    result = {
        "format": f"easyeda.{role}.v1",
        "access": "review",
        "coverage": coverage,
        "omitted": sorted(omitted),
        "payload": payload,
    }
    validate_board_file(role, result)
    return result


@dataclass(frozen=True)
class BoardExport:
    capture: Capture

    def portable(self):
        return {
            "rules": _bundle(self.capture, "rules", RULES),
            "stackup": _bundle(self.capture, "stackup", ("stackup", "physical")),
        }

    def preview(self):
        portable = self.portable()
        config = portable["rules"]["payload"].get("configuration", {}).get("config", {})
        names = {
            f"{g}/{k}": sorted(d)
            for g, types in config.items()
            for k, d in types.items()
            if d
        }
        return {
            "status": "incomplete"
            if self.capture.issues
            or any(
                set(item["coverage"].values()) != {"ok"} or item["omitted"]
                for item in portable.values()
            )
            else "complete",
            "definitions": names,
            "selectors": "Local only",
            "issues": self.capture.issues,
            "target": self.capture.target,
            "scopes": {
                k: {field: v for field, v in row.items() if field != "value"}
                for k, row in self.capture.scopes.items()
            },
            "files": {
                k: {field: v for field, v in data.items() if field != "payload"}
                for k, data in portable.items()
            },
        }

    def publish(self, destination, *, local=False):
        """Write either the portable bundle or the private snapshot to a new directory."""
        target = self.capture.target
        root = Path(target["path"]).parent
        if local and any(
            (parent / name).is_file()
            for parent in Path(destination).resolve().parents
            for name in ("DESIGN.md", "rules.json", "stackup.json")
        ):
            raise ValueError("Keep private snapshots outside the shareable profile")
        files = {"snapshot": asdict(self.capture)} if local else self.portable()
        publish_files(
            destination,
            {
                k + ".json": json.dumps(
                    v, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2
                )
                + "\n"
                for k, v in files.items()
            },
            root,
            target["digest"],
        )


def publish_files(destination, files, root, baseline, *, profile=None):
    path = Path(destination)
    dest = path.resolve()
    if (
        dest.is_relative_to(root)
        or path.is_symlink()
        or path.parent.is_symlink()
        or dest.exists()
        or (
            profile
            and dest.is_relative_to(
                profile.path if profile.path.is_dir() else profile.path.parent
            )
        )
    ):
        raise ValueError("Choose a new output outside the input trees")
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp) / "output"
        stage.mkdir(mode=0o700)
        for name, value in files.items():
            (stage / name).write_text(value, encoding="utf-8", newline="\n")
        if profile:
            profile.verify()
        if path.resolve() != dest or digest(inventory(root)) != baseline:
            raise ValueError("Input or destination changed")
        publish_directory(stage, dest)


def export_profile(manifest, *, client=None, workspace=None):
    """Preview transfer and omissions before publishing any files."""
    return BoardExport(capture_board(manifest, client=client, workspace=workspace))
