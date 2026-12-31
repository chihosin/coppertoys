# Review one task

Start with the decision the user needs. A saved-project lookup can end with
the matched objects, their source locations and any ambiguity. For a change,
choose a claim below and try to disprove it. Use only the relevant rows.

| Task | Evidence to collect | Counterexample to test |
| --- | --- | --- |
| New schematic | Derive expected pin groups, supplies and NC pins from the circuit intent and part documents. Follow each sheet occurrence to its pins. | A reused sheet has the same local label on two independent channels. Check for an unintended merge. |
| Redraw | Compare original and saved parts, pin groups, sheet paths and PCB links. Inspect a rendered page for crossings and readable labels. | An unchanged net name hides a moved junction or swapped pin. Compare member sets. |
| Remove a route step | Locate both turns, adjoining segments, pad exit and closest obstacle. Compare the local alternative against the same rule and tuning target. | Removing the step shortens a tuned trace or breaks clearance. Keep it and record why. |
| Reroute a corridor | Include neighboring nets, vias, reference transitions and pour attachments in the before/after comparison. Refill and check connectivity. | The selected net improves while a neighbor loses its return path. Report both changes. |
| Check a linked interface | Follow each lane through populated series parts and switches to the far pad. Record polarity, branch lengths and missing spans for the selected variant. | Two individually connected nets meet at a DNP link. Stop the end-to-end claim there. |
| Review power | Record load and duty, supply and return paths, the narrowest copper and via constraints. Cite the stack and source of the limit. | A wide pour feeds a narrow thermal spoke. A width estimate alone cannot establish temperature rise. |
| Review delivery | Match the saved project, independent reopen, native receipt, films, drills and fitted assembly variant for the requested outputs. | A clean reopen accompanies older drills or a different fit list. Compare actual holes and fitted references against the selected revision. |

## Keep the evidence reproducible

Choose expected objects **before** reading findings. Give each check an ID,
a source and section, operating conditions, units and bounds or a specific
visual question. Keep the original report and a locator such as a JSON pointer,
sheet occurrence and pin, or layer and coordinates. Identify each project
directory by its full digest. Also record Board, PCB where applicable, tool
version, source digest and assembly variant digest.

Keep candidate, saved, independently reopened and fabricated evidence separate.
For a film review use the actual export digest and layer. A reviewer records
their name, judgment, reason and exact scope separately. Keep failures visible
when someone grants an exception. Report omissions, exclusions and conflicting
sources explicitly. Recheck after a change to any input. See [quality](quality.md)
for site pointers and [production](production.md) for export checks.

## Reconcile numeric checks when useful

The checkout example `examples/task_review.py` measures one saved feed. Adapt
its selectors and drawing limit to the project. Run
`python examples/task_review.py "$MANIFEST" "$DRAWING" "$BOARD"`.
For a script using `quality.measure_requirements`, capture task, stage, version
and source digest in the report's evidence at collection time. Preserve the
SDK's project, board and variant fields. Never relabel an old report.

```python
from coppertoys.task_review import review_items

# Rebuild identity from the current inputs. Use the original requests plus units.
result = review_items(identity, expected, report)
for row in result["evaluated"]:
    print(row["id"], row["status"], row["report_locator"], row["record_sha256"])
```

Use one scoped assessment per call. Each request has a unique `id`, named
`roles` with string selectors, `source`, `units` and a `limit` with `metric` and
inclusive `minimum` or `maximum`. The helper checks bounds exactly. Set
`variant_sha256` to `None` only when no variant applies. Pin other inputs such
as `check_sha256` in both identities when relevant.

To replay actual judgments, pass `judgments=` with records containing `id`,
`record_sha256`, `reviewer`, `decision` and `reason`. Use `accept`, `reject`
or `exception`. Keep the original record hash. It binds the complete report,
scope and identity. Resolved endpoints in a measurement must agree with its bound request. A missing row stays unresolved. A mismatch raises
`ValueError`. Retrieve the matching evidence or report the gap.
`measured` describes a finding only. The helper cannot authenticate a reviewer,
verify external files or establish that the chosen scope covers the whole board.
