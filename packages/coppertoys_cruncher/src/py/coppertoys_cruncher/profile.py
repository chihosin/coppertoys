"""Explicit local design profile workflows."""

import json
from pathlib import Path


def register(commands):
    group = commands.add_parser(
        "profile",
        help="Create a schematic starter or review a local design profile.",
        allow_abbrev=False,
    )
    actions = group.add_subparsers(dest="operation", required=True)
    for name, description in {
        "init": "Create DESIGN.md, easyeda/schematic.json and easyeda/schematic-layout.json without replacing files.",
        "lint": "Resolve one DESIGN.md and its local references.",
        "export": "Capture a board on a new HALF_OFFLINE copy. Preview by default.",
        "diff": "Compare a board bundle or DESIGN.md with a board copy.",
        "check": "Audit saved sheets or measured PCB candidates.",
    }.items():
        cmd = actions.add_parser(
            name, help=description, description=description, allow_abbrev=False
        )
        cmd.add_argument("--json", action="store_true", help="Print compact JSON.")
        if name == "init":
            cmd.add_argument(
                "--language", help="Preferred schematic language tag. Defaults to en."
            )
            cmd.add_argument("directory", type=Path, nargs="?", default=Path("."))
            continue
        if name != "export":
            cmd.add_argument("profile", type=Path)
        if name != "lint":
            cmd.add_argument(
                "--path", required=True, type=Path, help="Closed .eprj3 manifest."
            )
        if name in ("export", "diff"):
            cmd.add_argument("--client", type=Path)
            cmd.add_argument("--work-dir", type=Path)
        if name == "export":
            output = cmd.add_mutually_exclusive_group()
            output.add_argument("--out", type=Path, help="New portable directory.")
            output.add_argument(
                "--local",
                type=Path,
                help="New private snapshot directory. Contains project data.",
            )
        if name == "check":
            cmd.add_argument("--scope", choices=("schematic", "pcb"), required=True)
            cmd.add_argument("--preview", type=Path)
            cmd.add_argument("--facts", type=Path)
            cmd.add_argument("--roles", type=Path)


def _run(args):
    from coppertoys import profiles

    if args.operation == "init":
        path = profiles.init_profile(args.directory, language=args.language)
        return {"status": "created", "output": str(path)}
    if args.operation == "lint":
        profile = profiles.load_profile(args.profile)
        data = profile.data
        return dict(
            status="valid",
            digest=profile.digest,
            **{
                k: data[k]
                for k in ("hashes", "tokens", "locations", "sources", "warnings")
            },
        )
    if args.operation == "check":
        if args.scope == "schematic":
            if args.facts:
                raise ValueError("--facts requires pcb")
            return profiles.check_sheets(
                args.profile, args.path, roles=args.roles, preview=args.preview
            )
        if args.roles or args.preview or not args.facts:
            raise ValueError("PCB check requires --facts and no sheet options")
        return profiles.check_intent(args.profile, args.path, args.facts)
    from coppertoys import Client

    options = {"client": Client(args.client), "workspace": args.work_dir}
    if args.operation == "diff":
        return profiles.review_profile(args.profile, args.path, **options)
    export = profiles.export_profile(args.path, **options)
    report = export.preview()
    if args.out or args.local:
        export.publish(args.out or args.local, local=bool(args.local))
        report["output"] = str(args.out or args.local)
    return report


def _summary(report):
    yield f"Profile {report['status']}"
    for name in ("digest", "review_id", "output", "nativeFidelity"):
        if name in report:
            yield f"  {name}  {report[name]}"
    for key, group in report.get("tokens", {}).items():
        if isinstance(group, dict):
            yield f"  {key}  {len(group)}"
    for role, source in report.get("sources", {}).items():
        lines = ", ".join(map(str, source["lines"]))
        yield f"  {role}  {source['file']} {lines}".rstrip()
    scopes = report.get("capabilities", report.get("scopes", {}))
    for key, value in scopes.items():
        yield f"  {key}  {value['status']}"
    for group, names in report.get("definitions", {}).items():
        yield f"  {group}  {', '.join(names)}"
    for role, doc in report.get("files", {}).items():
        if doc["omitted"]:
            yield f"  Omitted from {role}  {', '.join(doc['omitted'])}"
    for change in report.get("changes", []):
        unit = change["unit"] or ""
        yield f"  {change['field']}  {change['before']} -> {change['after']} {unit}".rstrip()
    for group, rows in report.get("protected", {}).items():
        count = sum(map(len, rows.values())) if isinstance(rows, dict) else len(rows)
        yield f"  Protected {group}  {count}"
    for page in report.get("pages", []):
        yield f"  Sheet {page['document']}  {len(page['items'])} items"
        for item in page["items"]:
            if item["action"] != "match":
                yield f"    {item['source']['id']}  {item['role'] or 'unassigned'}  {item['action']}  {', '.join(item['risks'])}".rstrip()
        for finding in page["findings"]:
            yield f"    {finding['issue']}"
    for name, candidate in report.get("candidates", {}).items():
        yield f"  Candidate {name}"
        for key in ("failures", "missing", "preferences"):
            for explanation in candidate[key]:
                yield f"    {key}  {explanation}"
    if "ranking" in report:
        yield "  Ranking  " + (
            " > ".join(report["ranking"]) or "No eligible candidates"
        )
    for key in ("issues", "unsupported", "blocked", "warnings"):
        for reason in report.get(key, []):
            yield f"  {key}  {reason}"
    if "reason" in report:
        yield f"  {report['reason']}"


def dispatch(args):
    from coppertoys import EasyEDAError

    try:
        report = _run(args)
        code = {
            "created": 0,
            "valid": 0,
            "compliant": 0,
            "complete": 0,
            "different": 3,
            "incomplete": 4,
        }[report["status"]]
    except (
        KeyError,
        TypeError,
        ValueError,
        IndexError,
        AttributeError,
        RecursionError,
        OverflowError,
    ) as error:
        report = {"status": "invalid", "reason": str(error)}
        code = 2
    except (ImportError, OSError, EasyEDAError) as error:
        report = {
            "status": "failed",
            "code": getattr(error, "code", type(error).__name__),
            "reason": str(error),
        }
        code = 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    else:
        for line in _summary(report):
            print("".join(c if c.isprintable() else repr(c)[1:-1] for c in line))
    return code
