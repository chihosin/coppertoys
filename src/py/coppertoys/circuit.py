"""Build a single-sheet circuit in a dedicated local EasyEDA folder project."""

from __future__ import annotations

import json
import re
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ._desktop import EasyEDAError, _cleanup, _stage, string_value

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .client import Client


_ID = re.compile(r"[0-9a-fA-F]{16,64}")
_LCSC = re.compile(r"C[0-9]+")
_REF = re.compile(r"[A-Z]+[0-9]+")
_NET = re.compile(r"[A-Z_][A-Z0-9_]*")
_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}")
_TARGET = {"project", "board", "schematic", "page", "pcb"}
_SCRIPT = "circuit.js"


def _invalid(message: str) -> EasyEDAError:
    return EasyEDAError("INVALID_CIRCUIT_SPEC", message)


def _parsed_spec(spec: Any, *, allow_preview: bool = False) -> dict[str, Any]:
    preview = (
        allow_preview and isinstance(spec, dict) and spec.get("schema_version") == 2
    )
    if (
        not isinstance(spec, dict)
        or type(spec.get("schema_version")) is not int
        or (spec["schema_version"] != 1 and not preview)
        or set(spec) != {"schema_version", "components"}
        or not isinstance(spec["components"], list)
        or not spec["components"]
    ):
        versions = "1 or 2" if allow_preview else "1"
        raise _invalid(
            f"Expected schema_version {versions} and a nonempty components array."
        )

    optional = {"property_overrides"}
    if preview:
        optional.update({"rotation", "group", "value", "shorts", "pad_only"})
    refs: set[str] = set()
    nets: Counter[str] = Counter()
    for component in spec["components"]:
        if not isinstance(component, dict) or set(component) - optional != {
            "ref",
            "lcsc",
            "device",
            "symbol",
            "footprint",
            "anchor",
            "pins",
        }:
            raise _invalid(
                "Each component needs ref, lcsc, device, symbol, footprint, anchor and pins."
            )
        ref = component["ref"]
        if not isinstance(ref, str) or not _REF.fullmatch(ref) or ref in refs:
            raise _invalid(f"Invalid or repeated reference {ref!r}.")
        overrides = component.get("property_overrides", {})
        if not isinstance(overrides, dict) or any(
            not isinstance(key, str)
            or not key.strip()
            or key
            in {
                "Device",
                "Designator",
                "Symbol",
                "Footprint",
                "Supplier Part",
                "Convert to PCB",
                "Name",
            }
            or not isinstance(value, str)
            or not value.strip()
            for key, value in overrides.items()
        ):
            raise _invalid(f"{ref} needs explicit nonempty property overrides.")
        refs.add(ref)
        for key, pattern in (
            ("lcsc", _LCSC),
            ("device", _ID),
            ("symbol", _ID),
            ("footprint", _ID),
        ):
            value = component[key]
            if not isinstance(value, str) or not pattern.fullmatch(value):
                raise _invalid(f"{ref} has an invalid {key}.")
        anchor = component["anchor"]
        if (
            not isinstance(anchor, list)
            or len(anchor) != 2
            or any(type(axis) is not int or abs(axis) > 2**31 - 1 for axis in anchor)
        ):
            raise _invalid(
                f"{ref} needs a two-integer schematic anchor in native units."
            )
        pins = component["pins"]
        if not isinstance(pins, dict) or not pins:
            raise _invalid(f"{ref} needs a nonempty pin connection table.")
        if preview:
            from .terminals import _validate_assignments

            _validate_assignments(component)
            continue
        for number, pin in pins.items():
            if (
                not isinstance(number, str)
                or not number
                or not isinstance(pin, dict)
                or set(pin) != {"net", "name"}
                or not isinstance(pin.get("name"), str)
                or not isinstance(pin.get("net"), str)
                or not _NET.fullmatch(pin["net"])
            ):
                raise _invalid(
                    f"{ref}.{number} needs a pin name and an uppercase net name."
                )
            nets[pin["net"]] += 1

    single_pins = sorted(net for net, count in nets.items() if count == 1)
    if single_pins:
        raise _invalid(
            f"Every net needs at least two pins. Single-pin nets: {', '.join(single_pins)}."
        )
    return spec


def read_spec(path: str | Path, *, allow_preview: bool = False) -> dict[str, Any]:
    """Load a circuit, optionally accepting read-only v2 terminal assignments."""

    def unique_fields(fields: list[tuple[str, Any]]) -> dict[str, Any]:
        record: dict[str, Any] = {}
        for key, value in fields:
            if key in record:
                raise _invalid(f"Repeated JSON field {key!r}.")
            record[key] = value
        return record

    try:
        spec = json.loads(
            Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_fields
        )
    except (ValueError, UnicodeError) as error:
        raise _invalid(f"Invalid JSON in {path}. {error}") from error
    return _parsed_spec(spec, allow_preview=allow_preview)


@_stage("invoke")
def _invoke(client: Client, session: str, **arguments: Any) -> dict[str, Any]:
    options = (
        {"timeout": 150}
        if arguments["operation"] in ("build", "check", "verify")
        else {}
    )
    value = client._invoke(session, _SCRIPT, arguments, **options)
    if value.get("status") == "failed":
        return value
    if value.get("status") not in {
        "inspected",
        "created",
        "target",
        "applied",
        "already_matched",
        "verified",
    }:
        raise EasyEDAError("INVALID_RESPONSE", "Unexpected circuit bridge status.")
    return value


def inspect_library(client: Client, session: str, lcsc: str) -> dict[str, Any]:
    """Return exact LCSC matches with device properties, 3D bindings, pins and pads."""
    if not isinstance(lcsc, str) or not _LCSC.fullmatch(lcsc):
        raise EasyEDAError(
            "INVALID_LCSC", "Expected an LCSC part number such as C2286."
        )
    return _invoke(client, session, operation="library", lcsc=lcsc)


def _require_exclusive(client: Client, path: Path, owned: str | None = None) -> None:
    for session, record in client._sessions().items():
        current = record.get("path")
        if (
            session != owned
            and current
            and record.get("status") != "closed"
            and Path(current).resolve() == path
        ):
            raise EasyEDAError(
                "PROJECT_ALREADY_OPEN",
                f"Close the existing session for {path} before building.",
            )


@contextmanager
def _closed_project(
    client: Client, path: Path, *, require_half_offline: bool = False
) -> Iterator[str]:
    with _stage("preflight"):
        if client._desktop.require_connection(allow_disconnected=True)["connected"]:
            _require_exclusive(client, path)
    if require_half_offline:
        session = client._open_project(
            path, require_half_offline=True, headless=True, allow_start=True
        )["session"]
    else:
        session = client.open_project(path)["session"]
    failure = None
    try:
        with _stage("identity"):
            if not require_half_offline and client._owned_project_path(session) != path:
                raise EasyEDAError(
                    "TARGET_MISMATCH", f"The writer did not open {path}."
                )
            _require_exclusive(client, path, owned=session)
        yield session
    except BaseException as error:
        failure = error
        raise
    finally:
        with _cleanup(failure):
            client.close_project(session)


def create_circuit_project(
    client: Client,
    name: str,
    *,
    directory: Path | str | None = None,
    design_profile: Path | str | None = None,
    sheet_name: str = "P1",
    language: str | None = None,
    revision: str | None = None,
    company: str | None = None,
    date: str | None = None,
    drawn_by: str | None = None,
    checked_by: str | None = None,
    approved_by: str | None = None,
    document_number: str | None = None,
    comments: list[str] | None = None,
    topic: str = "",
    sections: list[tuple[str, str] | tuple[str, str, str]] | None = None,
) -> dict[str, Any]:
    """Create a styled blank folder, then identify and reopen it in local Pro."""
    from .easyeda_project import EasyEDAProject
    from .eprj3 import Project, digest, inventory
    from .transaction import publish_copy

    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise EasyEDAError(
            "INVALID_PROJECT_NAME",
            "Use a unique project name with letters, digits and hyphens.",
        )
    try:
        draft = EasyEDAProject.create(
            name,
            Path(directory) / name if directory is not None else None,
            design_profile=design_profile,
            language=language,
        )
        desktop = client._desktop if client is not None else None
        editor = (
            f"{desktop.product} {'.'.join(map(str, desktop.version_number))}"
            if desktop
            else None
        )
        sheet = draft.add_schematic(
            sheet_name=sheet_name,
            topic=topic,
            sections=sections,
            revision=revision,
            company=company,
            date=date,
            drawn_by=drawn_by,
            checked_by=checked_by,
            approved_by=approved_by,
            document_number=document_number,
            editor=editor,
            comments=comments,
        )
    except (ImportError, TypeError, ValueError) as exc:
        raise EasyEDAError("INVALID_PROFILE", str(exc)) from exc
    board = draft.source.board()
    identity = {
        "board": board.title,
        "schematic": draft.source.profile["sheets"][sheet.uuid]["schematic_uuid"],
        "page": sheet.uuid,
    }
    # Let Pro provision its own PCB on a fresh copy. Never rewrite a saved sheet
    # or transplant the SDK's offline board defaults into a native workflow.
    with tempfile.TemporaryDirectory(prefix="coppertoys-circuit-") as work:
        scratch = draft.write_project(Path(work) / name).project_file
        with _closed_project(client, scratch, require_half_offline=True) as session:
            info = client.inspect_project(session)
            if digest(inventory(scratch.parent)) != draft.digest:
                raise EasyEDAError("TARGET_MISMATCH", "The staged schematic changed.")
            created = _invoke(
                client,
                session,
                operation="create",
                boardId=board.uuid,
                target=dict(identity, project=info["project"]["uuid"]),
                needRoot=directory is None,
            )
        if created["status"] == "failed":
            return created
        if directory is None:
            roots = created.get("roots")
            if (
                not isinstance(roots, list)
                or not roots
                or not all(
                    isinstance(root, str) and Path(root).is_absolute() for root in roots
                )
            ):
                raise EasyEDAError("INVALID_RESPONSE", "Missing local project folders.")
            if any((Path(root) / name).exists() for root in roots):
                raise EasyEDAError(
                    "PROJECT_ALREADY_EXISTS", f"Choose an unused name for {name}."
                )
            directory = roots[0]
        root = Path(directory).resolve(strict=True)
        if any(any(parent.glob("*.eprj3")) for parent in (root, *root.parents)):
            raise EasyEDAError(
                "INVALID_PROJECT_PATH", "Choose a workspace outside a project."
            )
        identity["pcb"] = string_value(created.get("pcb"), "new PCB UUID")
        try:
            candidate = Project.read(scratch)
            if candidate.board(board.uuid).pcb.uuid != identity["pcb"] or any(
                candidate.files.get(k) != v
                for k, v in draft.source.files.items()
                if k != scratch.name
            ):
                raise EasyEDAError(
                    "TARGET_MISMATCH", "Unexpected new PCB or changed schematic."
                )
            path = publish_copy(
                scratch, root / name, candidate.digest, {}, Project.read
            )
        except (ValueError, KeyError) as exc:
            raise EasyEDAError("PROJECT_CREATE_FAILED", str(exc)) from exc

    # Pro binds the local project UUID to its final path.
    target = None
    for operation in ("initialise", "target"):
        with _closed_project(client, path, require_half_offline=True) as session:
            info = client.inspect_project(session)
            expected = dict(identity, project=info["project"]["uuid"])
            if (
                (target and target != expected)
                or len(info["boards"]) != 1
                or info["boards"][0].get("uuid") != board.uuid
            ):
                raise EasyEDAError(
                    "TARGET_MISMATCH", f"Unexpected project or Board at {path}."
                )
            target = expected
            result = _invoke(
                client,
                session,
                operation=operation,
                project=target["project"],
                target=target,
                autoBoard=True,
            )
        if result["status"] == "failed":
            return {**result, "path": path.as_posix()}
        if (
            result["target"] != target
            or digest(inventory(path.parent)) != candidate.digest
        ):
            raise EasyEDAError(
                "TARGET_MISMATCH", f"Unexpected project readback at {path}."
            )
    return {**result, "path": path.as_posix()}


def _circuit_path(path: str | Path, target: dict[str, str]) -> Path:
    if set(target) != _TARGET or any(
        not isinstance(v, str) or not v for v in target.values()
    ):
        raise EasyEDAError(
            "INVALID_TARGET",
            "Pass the project, Board, schematic, page and PCB identities.",
        )
    path = Path(path).expanduser().resolve()
    if path.suffix.lower() != ".eprj3" or not path.is_file():
        raise EasyEDAError(
            "INVALID_PROJECT_PATH",
            "Expected a local .eprj3 manifest.",
        )
    return path


def check_circuit(
    client: Client, path: str | Path, *, target: dict[str, str], spec: dict[str, Any]
) -> dict[str, Any]:
    """Reopen a saved board and compare schematic pins and physical pads to the task."""
    spec = _parsed_spec(spec)
    path = _circuit_path(path, target)
    with _closed_project(client, path) as session:
        return _invoke(client, session, operation="check", target=target, spec=spec) | {
            "path": path.as_posix(),
            "reopened": True,
        }


def _component_style(roles, layout=None):
    from .profiles.layout import validate_labels

    labels = None
    keys = ["reference", "value"]
    if layout is not None:
        labels = layout.get("labels") if isinstance(layout, dict) else None
        try:
            validate_labels(labels)
        except ValueError as exc:
            raise EasyEDAError("INVALID_PROFILE", str(exc)) from exc
        if labels["net"]["enabled"]:
            keys.append("net")
    result = {}
    for key in keys:
        item = roles.get(key) if isinstance(roles, dict) else None
        if not (
            isinstance(item, dict)
            and type(item.get("fontWeight")) is bool
            and type(item.get("fontSize")) is int
            and 1 <= item["fontSize"] <= 255
            and re.fullmatch("#[0-9a-fA-F]{6}", str(item.get("color")))
        ):
            raise EasyEDAError("INVALID_PROFILE", f"Invalid schematic role {key}")
        result[key] = {k: item[k] for k in ("color", "fontSize", "fontWeight")}
        if labels:
            position = labels[key]
            if position["align"] != "native":
                # Pro serializes column-major alignment codes 1..9 as LEFT_TOP..RIGHT_BOTTOM.
                x, y = position["align"].split("_")
                result[key]["alignMode"] = (
                    1
                    + 3 * ("LEFT", "CENTER", "RIGHT").index(x)
                    + ("TOP", "MIDDLE", "BOTTOM").index(y)
                )
            for axis in ("x", "y"):
                if amount := position[f"d{axis}Mm"]:
                    result[key]["d" + axis] = amount / 0.254
    return result


def build_circuit(
    client: Client, path: str | Path, *, target: dict[str, str], spec: dict[str, Any]
) -> dict[str, Any]:
    """Write only a blank target or finish an exact schematic on a blank PCB."""
    spec = _parsed_spec(spec)
    path = _circuit_path(path, target)

    from .eprj3 import SDK_METADATA_KEY, Project, digest, inventory

    try:
        baseline = Project.read(path)
    except (TypeError, ValueError) as exc:
        raise EasyEDAError("INVALID_PROJECT", str(exc)) from exc
    metadata = baseline.manifest_data.get(SDK_METADATA_KEY, {})
    style = metadata.get("schematicStyle") if isinstance(metadata, dict) else None
    if style is not None:
        style = _component_style(style, metadata.get("schematicLayout"))
    with _closed_project(client, path, require_half_offline=True) as session:
        if digest(inventory(path.parent)) != baseline.digest:
            raise EasyEDAError(
                "TARGET_MISMATCH", "The project changed before placement."
            )
        applied = _invoke(
            client, session, operation="build", target=target, spec=spec, style=style
        )
    if applied["status"] == "failed":
        return applied

    result = {**applied, "path": path.as_posix(), "writer_session": session}
    try:
        with _closed_project(client, path, require_half_offline=True) as reopened:
            verification = _invoke(
                client,
                reopened,
                operation="verify",
                style=style if applied["writes"]["components"] else None,
                target=target,
                spec=spec,
            )
    except (EasyEDAError, OSError) as error:
        return {
            **result,
            "status": "verification_failed",
            "verification": {
                "code": getattr(error, "code", "FILESYSTEM_ERROR"),
                "message": str(error),
            },
        }
    result["verification"] = {**verification, "session": reopened}
    if (
        verification["status"] != "verified"
        or verification["observed"] != applied["observed"]
    ):
        result["status"] = "verification_failed"
    return result
