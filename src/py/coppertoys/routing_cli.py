"""Read-only PCB review and local Freerouting jobs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .client import Client, EasyEDAError
from .routing import check_pcb_dangling, route_apply, route_log, route_pcb, route_status


def add_pcb_commands(
    commands: argparse._SubParsersAction,
) -> argparse._SubParsersAction:
    pcb = commands.add_parser("pcb", help="Inspect a PCB or route a fresh local copy.")
    actions = pcb.add_subparsers(dest="action", required=True)
    review = actions.add_parser(
        "review",
        help="Screen saved routing, actual copper, pad connections and native legends.",
    )
    review.add_argument(
        "--path", type=Path, required=True, help="Saved .eprj3 manifest."
    )
    review.add_argument("--board", help="Board UUID. Required for multiple boards.")
    review.add_argument(
        "--summary",
        action="store_true",
        help="Show counts and representative examples with pointers into the full review.",
    )
    review.add_argument(
        "--sites",
        action="store_true",
        help="With --summary, group routing and copper observations by exact site.",
    )
    review.add_argument(
        "--only",
        action="append",
        choices=("routing", "copper", "power", "silk"),
        help="Repeat to select checks. Default: all.",
    )
    review.add_argument(
        "--profile", type=Path, help="Project DESIGN.md with PCB intent."
    )
    review.add_argument(
        "--labels",
        type=Path,
        help="Expected native board text as a JSON list of {layer, text}.",
    )
    source = review.add_mutually_exclusive_group()
    source.add_argument(
        "--check",
        type=Path,
        help="Matching native-check/2 or raw native.examine JSON for actual fills and rules.",
    )
    source.add_argument(
        "--plan",
        action="store_true",
        help="Screen a draft with no physical copper claims.",
    )
    dangling = actions.add_parser(
        "check-dangling", help="Read the entire PCB and report tracks with open ends."
    )
    dangling.add_argument("--session", required=True)
    dangling.add_argument(
        "--project", required=True, help="Project UUID from project inspect."
    )
    dangling.add_argument(
        "--board", required=True, help="Board name from project inspect."
    )
    dangling.add_argument("--pcb", required=True, help="PCB UUID from project inspect.")

    route = actions.add_parser(
        "route", help="Run Freerouting and verify the saved project copy."
    )
    route.add_argument("--engine", choices=["freerouting"], required=True)
    route.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Closed local .eprj2 or .eprj3 project.",
    )
    route.add_argument(
        "--board", required=True, help="Board name in the local project."
    )
    route.add_argument(
        "--pcb", required=True, help="PCB UUID shown by project inspect."
    )
    route.add_argument(
        "--net",
        action="append",
        required=True,
        help="Authorized open net. Repeat for several nets.",
    )
    route.add_argument(
        "--preview",
        action="store_true",
        help="Route and verify an independent candidate.",
    )
    route.add_argument(
        "--out",
        type=Path,
        required=True,
        help="New directory for the job and project copy.",
    )
    route.add_argument(
        "--freerouting", type=Path, help="Local Freerouting CLI executable."
    )
    route.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Freerouting time limit in seconds.",
    )

    status = actions.add_parser("route-status", help="Read a persisted routing job.")
    status.add_argument(
        "--out", type=Path, required=True, help="Routing job directory."
    )
    log = actions.add_parser("route-log", help="Read the Freerouting log of a job.")
    log.add_argument("--out", type=Path, required=True, help="Routing job directory.")

    apply = actions.add_parser(
        "route-apply",
        help="Publish a verified routing candidate without solving again.",
    )
    apply.add_argument(
        "--candidate", type=Path, required=True, help="Verified routing job directory."
    )
    apply.add_argument(
        "--out", type=Path, required=True, help="Separate delivery directory."
    )
    return actions


def dispatch_pcb(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if args.action == "review":
        if args.sites and not args.summary:
            raise EasyEDAError("INVALID_MODE", "--sites requires --summary")
        try:
            from .review import review_project, summarize_review

            def load(path):
                if path is None:
                    return None
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                if data is None:
                    raise ValueError("Expected non-null review input")
                return data

            result = review_project(
                args.path,
                args.board,
                checks=args.only,
                plan=args.plan,
                evidence=load(args.check),
                labels=load(args.labels),
                profile=args.profile,
            )
            if args.summary:
                result = summarize_review(result, sites=args.sites)
            return result, {"failed": 3, "incomplete": 2}.get(result["status"], 0)
        except ImportError as exc:
            raise EasyEDAError(
                "MISSING_DEPENDENCY", "Install coppertoys[profile] for PCB review"
            ) from exc
        except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
            raise EasyEDAError(
                getattr(exc, "code", "INVALID_PROJECT"), str(exc)
            ) from exc
    if args.action == "check-dangling":
        result = check_pcb_dangling(
            Client(args.client),
            session=args.session,
            project=args.project,
            board=args.board,
            pcb=args.pcb,
        )
        return result, 3 if result["issue_count"] or result[
            "status"
        ] != "complete" else 0
    if args.action == "route-status":
        return route_status(args.out), 0
    if args.action == "route-log":
        return {"log": route_log(args.out)}, 0
    if args.action == "route-apply":
        return route_apply(candidate=args.candidate, out=args.out), 0
    with Client(args.client).task() as client:
        result = route_pcb(
            client,
            source=args.source,
            board=args.board,
            pcb=args.pcb,
            net=args.net,
            out=args.out,
            freerouting=args.freerouting,
            timeout=args.timeout,
        )
        return result, 0
