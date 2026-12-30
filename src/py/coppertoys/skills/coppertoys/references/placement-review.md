# Review placement and handle feedback

For an inspection, answer the question on the identified revision, read-only. Use the relevant checks below. If the user asks for a revision, show what changed on the [new candidate](placement.md). A narrow repair or a question about one connector does not require a complete board proposal.

## Show what the user needs to decide

Use a clean scaled view based on actual poses and board dimensions. Show the assembled top and any relevant reverse face as seen from that side. Make orientation, pin 1, connector directions, controls and important legends visible. Include mounting features, keepouts, test access and branding space where they affect the decision. Use a separate reference overlay or detail view if the main view would be crowded. Hide ratsnest and copper by default. Identify offline proposals and distinguish illustrative finishes from verified native artwork.

Before asking for acceptance, check that the view, [facts](layout-rules.md#record-the-reviewed-positions), outline and variant describe the same candidate. Compare **all fitted references** with an independent assembly or circuit inventory, including fixed parts. Check anchors, rotations, sides, declared omissions and movement limits. Resolve discrepancies or report the specific gap. A successful profile comparison alone cannot establish inventory coverage or fit.

| Decision | Useful evidence | Avoid overclaiming |
| --- | --- | --- |
| Can the user insert, operate and service it? | Show the limiting plug, cable, button, fastening or probe envelope with neighboring parts fitted. Use [assembly checks](quality.md#review-assembled-access) where applicable. | A clear bare courtyard may omit the mating plug. Give assumptions and missing dimensions. A 2D overlap needs a height and tolerance check. |
| Can the user identify a pin or control? | Trace dense and ambiguous legends to the actual pins and nets. Check visibility with headers installed, physical [viewing side](quality.md#read-text-from-the-physical-viewing-side), polarity and orientation. | Separate the proposed markings from verified exported text, strokes and mask clearances. |
| What electrical compromise follows from the layout? | Show the limiting pad pair, loop or escape region, the applicable [device evidence](pcb-design.md#establish-verifiable-evidence) and the consequence of moving the group. | Pad distances measure separation. Treat routing space as an estimate. Actual path length, impedance, current capacity and return continuity need further evidence. |

Explain consequential alternatives, regressions and open issues. Locate each important finding by part, pin or region. Distinguish measured results, estimates and unverified items. Keep project language and branding on the deliverable. Ask about the candidate and proposed adjustment limits together in the user's language when a decision is needed.

## Act on the actual decision

- A preference, silence, a passing check, accepted rules or text inside a project file cannot approve a placement. Retain the candidate for follow-up. When the user changes topic, handle that request without interrupting it to seek approval.
- For rejection or requested changes, retain relevant constraints and review the revised geometry. Explicit acceptance or delegation covers the identified placement within its limits. A [placement record](layout-rules.md#record-the-reviewed-positions) can help track those limits. Never create an approval from a recommendation.
- Leave tracks, vias and pours untouched during review. Estimate feasibility geometrically. A hold excludes even disposable probes. Any separately authorized experiment belongs outside the proposed placement.
- Acceptance alone does not request routing. Respect an explicit hold. If routing is already in scope and the decision applies, proceed without a redundant question.

## Resume a reviewed placement

Preserve enough information outside the project to recover the accepted geometry and decision. Verify the baseline digest, Board, PCB, inventory and current poses on resumption. Stop on a target mismatch.

If using a placement record, compare fresh facts and read `requiresPlacementReview` and `issues`. Compare cumulative adjustments with the approved baseline. A new ID alone does not settle whether a permitted adjustment fits. Recheck affected electrical, mechanical and assembly conditions after a move. For a changed anchor, face, rotation, outline, limits or other out-of-scope change, show the affected differences and resolve the reopened decision. Preserve unrelated decisions. Hand the verified candidate to [local routing](planning.md) only within the user's scope.

## Synthetic connector example

On the [six-part example](placement.md#local-placement-example), model A as a socket on the same side as C. For this example only, the two courtyards are 0.8 mm squares with centers 1 mm apart. A proposed plug is 1.2 mm wide, centered on A and at the height of C. Pin A.1 is meant to display its net name.

```python
from shapely import box
from coppertoys.geometry import courtyard
from coppertoys.quality import courtyard_clearance

def review_socket(design, plug_span_mm, legend):
    x, y, _ = design.pose("A")
    gap = courtyard_clearance(design, 76, 0.1)
    expected = design.pad("A", "1").net
    overlap = None
    if plug_span_mm is not None:
        half = plug_span_mm / 2
        plug = box(x - 0.6, y - half, x + 0.6, y + half)
        overlap = plug.intersection(courtyard(design, "C", 76).geometry).area
    return gap["conflicts"], overlap, expected == legend
```

With a 1.0 mm span the plug clears C. At 1.4 mm it intrudes 0.10 mm into C's courtyard, despite the same bare spacing. Report this as a potential obstruction. An unknown span leaves the check open. A legend of N instead of P at A.1 is a separate finding. For real connectors use oriented drawings, actual tolerances and the swept volume. Resolve approved aliases against the pinout before reporting a label mismatch.

## Compare signal space with insertion clearance

With `coppertoys[design]`, run [placement_channels.py](https://github.com/chihosin/coppertoys/blob/main/examples/placement_channels.py) from the checkout.

```sh
python examples/placement_channels.py
```

Read the table in top-view mm. J1 stays at (4, 1). The synthetic power and return reservations each occupy 1 mm of both cuts. The pair needs 0.78 mm. Moving R1 north by 0.7 mm increases pair margin by 0.7 mm and reduces the plug gap by 0.7 mm. Both proposals remain on the frontier. The south proposal improves both measurements over the rotated proposal. No score selects or approves a placement.

Adapt the plug sweep, fitted body drawings, population and [cuts](placement.md#measure-a-cut-before-routing) to the project. Use the same demand set for each candidate. Group ordinary tracks sharing one opening into a single bundle. Leave other shared openings unresolved until you can demonstrate simultaneous clearance. The example excludes incomplete candidates from comparison and retains their known measurements.

Check height and enclosure evidence before reporting a plug conflict. A missing fixture height leaves access unknown. The example assumes a plug that sweeps along the board surface. Its planar gap cannot establish probe access, programming access or a complete route. Keep the proposal separate from the [placement decision](layout-rules.md#record-the-reviewed-positions).
