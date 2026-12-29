"""CLI registration for the library and small-circuit workflow."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .circuit import (
    build_circuit,
    check_circuit,
    create_circuit_project,
    inspect_library,
    read_spec,
)

if TYPE_CHECKING:
    import argparse

    from .client import Client


def register(commands: argparse._SubParsersAction) -> None:
    library = commands.add_parser("lib", help="look up a native library part")
    lib_commands = library.add_subparsers(dest="action", required=True)
    inspect = lib_commands.add_parser(
        "inspect", help="read device properties, 3D binding, pins and pads by LCSC ID"
    )
    inspect.add_argument("--session", required=True)
    inspect.add_argument("--lcsc", required=True)

    circuit = commands.add_parser(
        "circuit", help="build a single-sheet circuit in a local project"
    )
    circuit_commands = circuit.add_subparsers(dest="action", required=True)
    create = circuit_commands.add_parser(
        "create", help="create a dedicated blank .eprj3 project"
    )
    create.add_argument("--name", required=True)
    create.add_argument(
        "--dir", help="Workspace for the new project folder and its DESIGN.md."
    )
    create.add_argument("--rev", "--revision")
    create.add_argument("--date")
    create.add_argument("--company")
    create.add_argument("--comment", action="append")
    create.add_argument("--drawn-by", help="Drafter credited in the footer.")
    create.add_argument("--checked-by", help="Recorded reviewer, if supplied.")
    create.add_argument("--approved-by", help="Recorded approver, if supplied.")
    create.add_argument("--document-number", help="Project drawing number.")
    create.add_argument(
        "--language",
        help="Language tag for generated schematic captions. Defaults to the profile language.",
    )
    create.add_argument("--sheet-name", help="Sheet title and page name.")
    create.add_argument(
        "--topic", help="Short technical topic in the center of the header."
    )
    create.add_argument(
        "--section",
        action="append",
        nargs=2,
        metavar=("TITLE", "DETAIL"),
        help="Add a numbered function and detail. The default layout accepts four sections.",
    )
    create.add_argument(
        "--profile", help="Explicit schematic DESIGN.md for this project."
    )
    build = circuit_commands.add_parser(
        "build", help="write, sync and independently reopen the circuit"
    )
    check = circuit_commands.add_parser(
        "check", help="reopen and verify schematic pins and routed PCB pad nets"
    )
    for action in (build, check):
        for field in ("path", "project", "board", "schematic", "page", "pcb", "spec"):
            action.add_argument(f"--{field}", required=True)


def dispatch(client: Client, args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if args.command == "lib":
        result = inspect_library(client, args.session, args.lcsc)
    elif args.action == "create":
        result = create_circuit_project(
            client,
            args.name,
            directory=args.dir,
            design_profile=args.profile,
            language=args.language,
            sheet_name=args.sheet_name or "P1",
            topic=args.topic or "",
            sections=args.section,
            revision=args.rev,
            company=args.company,
            date=args.date,
            drawn_by=args.drawn_by,
            checked_by=args.checked_by,
            approved_by=args.approved_by,
            document_number=args.document_number,
            comments=args.comment,
        )
    else:
        target = {
            "project": args.project,
            "board": args.board,
            "schematic": args.schematic,
            "page": args.page,
            "pcb": args.pcb,
        }
        operation = check_circuit if args.action == "check" else build_circuit
        result = operation(client, args.path, target=target, spec=read_spec(args.spec))
    return result, 3 if result["status"] in {"failed", "verification_failed"} else 0
