"""Keep a human-readable snapshot beside the editable PCB targets."""

import re

_START = "<!-- CopperToys PCB review begin -->"
_END = "<!-- CopperToys PCB review end -->"


def _cell(value):
    # Names from schematic records must never introduce Markdown links or directives.
    return re.sub(r"[^\w .,+/()–-]", lambda m: f"&#{ord(m[0])};", str(value))


def with_brief(text, report):
    """Refresh only the delimited snapshot in the new copy."""
    if _START in text or _END in text:
        if (
            text.count(_START) != 1
            or text.count(_END) != 1
            or text.index(_START) > text.index(_END)
        ):
            raise ValueError("Ambiguous PCB review markers")
        before, tail = text.split(_START)
        _, after = tail.split(_END)
    else:
        before, after = text.rstrip() + "\n\n", "\n"
    docs = report["proposed"]
    s = docs["stackup"]
    prefs = docs["pcb"]["layoutPreferences"]
    rules = docs["rules"]["defaults"]
    lines = [
        _START,
        "### PCB review snapshot",
        "",
        (
            f"**{report['status'].capitalize()}** · {report['readback']} review `{report['review_id'][:12]}`. "
            "Refresh with `ctc profile plan` after edits. This snapshot records design intent only."
        ),
        "For a new or materially changed layout, review the unrouted placement separately unless the user has delegated it. Rule confirmation alone never approves a placement.",
        "",
        (
            f"{_cell(s['manufacturer'])} · {_cell(s['service'])} · {len(s['copperOz'])} layers · "
            f"{s['thicknessMm']} mm · {_cell(s['finish'])} · {_cell(s['solderMask'])} · {prefs['priority']} · power via {prefs['powerDistribution']}."
        ),
        (
            f"Ordinary signals {rules['track_mil']} mil. Via OD/drill {rules['via_outer_mil']}/{rules['via_drill_mil']} mil. "
            f"Minimum radial ring {docs['rules']['minimumAnnularRingMil']} mil."
        ),
        "",
    ]
    for reason in report["conflicts"] + report["nativeConflicts"]:
        lines.append(f"- **Conflict**  {_cell(reason)}")
    if report["changes"]:
        lines.extend(
            [
                "",
                "| Changed field | Current | Target | Unit |",
                "| --- | --- | --- | --- |",
            ]
        )
        for change in report["changes"]:
            field = (
                change["field"]
                .removeprefix("defaults.")
                .removesuffix("_mil")
                .replace("_", " ")
            )
            values = (field, change["before"], change["after"], change["unit"] or "")
            lines.append("| " + " | ".join(map(_cell, values)) + " |")
    if report["hints"]:
        lines.extend(["", "Net names to review before assigning special rules", ""])
        lines.extend(
            f"- {kind} · {_cell(', '.join(names))}"
            for kind, names in report["hints"].items()
        )
    if report["pending"]:
        lines.extend(["", "Open checks", ""])
        lines.extend("- " + _cell(v) for v in report["pending"])
    return before + "\n".join([*lines, "", _END]) + after
