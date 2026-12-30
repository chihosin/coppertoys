"""Explicit local design profile workflows."""

import json
from pathlib import Path


def register(commands):
    group = commands.add_parser(
        "profile",
        help="Plan PCB rules, create starters and review local design profiles.",
        allow_abbrev=False,
    )
    actions = group.add_subparsers(dest="operation", required=True)
    for name, description in {
        "init": "Create a schematic starter with optional PCB targets without replacing files.",
        "plan": "Review PCB targets before placement. No project changes.",
        "placement": "Review unrouted component positions before routing. No project changes.",
        "lint": "Resolve one DESIGN.md and its local references.",
        "export": "Capture a board on a new HALF_OFFLINE copy. Preview by default.",
        "diff": "Compare a board bundle or DESIGN.md with a board copy.",
        "check": "Audit saved sheets or measured PCB candidates.",
    }.items():
        cmd = actions.add_parser(
            name, help=description, description=description, allow_abbrev=False
        )
        cmd.add_argument("--json", action="store_true", help="Print compact JSON.")
        if name in ("plan", "check"):
            cmd.add_argument(
                "--explain",
                action="store_true",
                help="Show PCB rule sources, comparisons and missing evidence.",
            )
        if name in ("init", "plan"):
            cmd.add_argument(
                "--layers",
                type=int,
                choices=(2, 4),
                help="Choose starter layers for an unspecified stack.",
            )
            cmd.add_argument(
                "--priority",
                choices=("compact", "debug"),
                help="Choose starter placement preferences.",
            )
        if name == "init":
            cmd.add_argument(
                "--pcb",
                action="store_true",
                help="Include PCB targets. Implied by --layers or --priority.",
            )
            cmd.add_argument(
                "--language", help="Preferred schematic language tag. Defaults to en."
            )
            cmd.add_argument("directory", type=Path, nargs="?", default=Path("."))
            continue
        if name in ("plan", "placement"):
            cmd.add_argument(
                "--profile", type=Path, help="Override automatic DESIGN.md selection."
            )
            cmd.add_argument(
                "--out",
                type=Path,
                help="Save a new editable profile outside the project.",
            )
            cmd.add_argument(
                "--approve",
                metavar="REVIEW_ID",
                help="Record a user decision in --out. Grants no native write permission.",
            )
            if name == "placement":
                cmd.add_argument(
                    "--facts",
                    type=Path,
                    required=True,
                    help="Unrouted placement facts.",
                )
                cmd.add_argument(
                    "--delegate",
                    metavar="REVIEW_ID",
                    help="Record explicit user delegation for this placement in --out.",
                )
            else:
                cmd.add_argument(
                    "--native",
                    action="store_true",
                    help="Read Pro defaults on a fresh HALF_OFFLINE copy.",
                )
        elif name != "export":
            cmd.add_argument("profile", type=Path)
        if name != "lint":
            cmd.add_argument(
                "--path", required=True, type=Path, help="Closed .eprj3 manifest."
            )
        if name in ("export", "diff", "plan"):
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

    explanation = {"explain": True} if getattr(args, "explain", False) else {}
    if args.operation == "init":
        path = profiles.init_profile(
            args.directory,
            language=args.language,
            pcb=args.pcb,
            layers=args.layers,
            priority=args.priority,
        )
        return {"status": "created", "output": str(path)}
    if args.operation == "placement":
        return profiles.review_placement(
            args.path,
            args.facts,
            profile=args.profile,
            approved=args.approve,
            delegated=args.delegate,
            destination=args.out,
        )
    if args.operation == "plan":
        from coppertoys import Client

        if not args.native and (args.client or args.work_dir):
            raise ValueError("--client and --work-dir require --native")
        return profiles.plan_pcb(
            args.path,
            profile=args.profile,
            layers=args.layers,
            priority=args.priority,
            native=args.native,
            client=Client(args.client) if args.native else None,
            workspace=args.work_dir,
            destination=args.out,
            approved=args.approve,
            **explanation,
        )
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
            if args.explain:
                raise ValueError("--explain requires PCB scope")
            if args.facts:
                raise ValueError("--facts requires pcb")
            return profiles.check_sheets(
                args.profile, args.path, roles=args.roles, preview=args.preview
            )
        if args.roles or args.preview or not args.facts:
            raise ValueError("PCB check requires --facts and no sheet options")
        return profiles.check_intent(args.profile, args.path, args.facts, **explanation)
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


def _comparison(row, rules=()):
    if "origin" in row:
        source = f"{row['scope']} {row['origin']} via {row['source']}"
        if row.get("partial"):
            source += " (partial readback)"
        current = row["current"] if row["current"] is not None else "unknown"
        values = f"target {row['target']}, {row['readback']} {current}"
    else:
        source = f"{row['kind']} {row['rule_source']}"
        if rule := row.get("rule"):
            source += f" {rule}"
        if row["route"] is not None:
            source += f" route {row['route']}"
            if row["context"] is None:
                source += " context unknown"
            else:
                context = rules[row["context"]]
                source += f" {context['scope']['net']} layer {context['layer']}"
                if pair := row.get("pair"):
                    declared = context["pairs"][pair]
                    source += f" pair {pair} {'/'.join(declared['nets'])}"
                    source += f" rule {declared['rule'].get('rule', 'unknown')}"
                elif peer := context["scope"]["peer"]:
                    source += f" peer {peer}"
                if regions := context["scope"]["regions"]:
                    source += f" regions {regions}"
        observed = row["observed"] if row["observed"] is not None else "unknown"
        values = f"{row['source']} {observed}"
        if "target" in row:
            values += f", target {row['target']}"
    for key in ("minimum", "maximum"):
        if key in row:
            values += f", {key} {row[key]}"
    if row.get("unit"):
        values += f" {row['unit']}"
    detail = row["relation"]
    if row.get("missing"):
        detail += f" ({row['missing']})"
    if row.get("count", 1) > 1:
        detail += f" ({row['count']} observations)"
    return f"{row['field']}  {source}  {values}  {detail}"


def _summary(report):
    yield f"Profile {report['status']}"
    for name in ("digest", "review_id", "output", "nativeFidelity"):
        if name in report:
            yield f"  {name}  {report[name]}"
    if report.get("operation") == "placement":
        if report["decision_id"]:
            yield f"  Recorded decision  {report['decision_id']}"
        yield "  Fixed  " + ", ".join(report["fixedRefs"])
        for ref, limit in report["adjustableMm"].items():
            yield f"  Adjustable  {ref}  {limit} mm from reviewed position"
        if report["requiresPlacementReview"]:
            yield "  No matching placement record. Reuse applicable acceptance or delegation."
            yield "  For an undecided new or changed placement, show it unrouted and wait for the user."
        yield "  Placement only. No engineering checks or native write permission."
    if report.get("operation") == "plan":
        docs = report["proposed"]
        s = docs["stackup"]
        r = docs["rules"]["defaults"]
        p = docs["pcb"]["layoutPreferences"]
        yield f"  {report['readback']}  {report['current']['layers']} layers  {report['profile'] or 'CopperToys starter'}"
        yield f"  {s['manufacturer']}  {s['service']}  {s['material']}  {s['thicknessMm']} mm  {len(s['copperOz'])} layers  {s['copperOz']} oz  {s['solderMask']}  {s['finish']}"
        yield "  " + " / ".join(docs["pcb"]["layerRolesTopToBottom"])
        yield f"  {p['priority']}  power via {p['powerDistribution']}"
        if "assemblySides" in p:
            yield f"  Preferred assembly sides  {p['assemblySides']}"
        if p.get("passivePackages"):
            yield "  Preferred passive packages  " + ", ".join(p["passivePackages"])
        yield f"  Signal min/preferred {r['track_min_mil']}/{r['track_mil']} mil  gaps track/pour {r['track_clearance_mil']}/{r['pour_clearance_mil']} mil"
        yield f"  Via OD/drill min {r['via_min_outer_mil']}/{r['via_min_drill_mil']} preferred {r['via_outer_mil']}/{r['via_drill_mil']} mil  ring min {docs['rules']['minimumAnnularRingMil']} mil"
        for pad in ("smd", "pth"):
            yield f"  {pad.upper()} {r[pad + '_connection']}  thermal gap/spoke {r[pad + '_gap_mil']}/{r[pad + '_spoke_mil']} mil"
        for kind, nets in report["hints"].items():
            yield f"  Review {kind}  {', '.join(nets)}"
        for name, spec in docs["pcb"].get("specialNets", {}).items():
            yield f"  Exception {name}  {spec}"
        yield "  Design intent only. No native changes or fabrication approval."
        yield "  Rule confirmation does not decide placement. Compare positions with ctc profile placement if useful."
        for row in report.get("comparison", ()):
            yield "  " + _comparison(row)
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
        for row in candidate.get("comparison", ()):
            yield "    " + _comparison(row, report["rules"])
    if "ranking" in report:
        yield "  Ranking  " + (
            " > ".join(report["ranking"]) or "No eligible candidates"
        )
    for key in (
        "issues",
        "unsupported",
        "blocked",
        "warnings",
        "nativeConflicts",
        "pending",
        "conflicts",
    ):
        for reason in report.get(key, []):
            yield f"  {key}  {reason}"
    if "reason" in report:
        yield f"  {report['reason']}"
    if "diagnostics" in report:
        yield "  " + "  ".join(f"{k}={v}" for k, v in report["diagnostics"].items())


def dispatch(args):
    from coppertoys import EasyEDAError

    try:
        report = _run(args)
        code = {
            "created": 0,
            "confirmed": 0,
            "delegated": 0,
            "pending": 4,
            "proposed": 0,
            "conflict": 3,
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
        if context := getattr(error, "desktop_context", None):
            report["diagnostics"] = context
        code = 2
    except (ImportError, OSError, EasyEDAError) as error:
        report = {
            "status": "failed",
            "code": getattr(error, "code", type(error).__name__),
            "reason": str(error),
        }
        if context := getattr(error, "desktop_context", None):
            report["diagnostics"] = context
        code = 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    else:
        for line in _summary(report):
            print("".join(c if c.isprintable() else repr(c)[1:-1] for c in line))
    return code
