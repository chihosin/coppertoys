# Prepare an unrouted placement

For a question about an existing candidate, go directly to [placement review](placement-review.md). For design work, identify the board, fitted variant, outline, constraints on both faces and the changes in scope. Reuse [agreed rules](layout-rules.md). Resolve material gaps before choosing positions or reserving channels. Keep the original and any accepted positions outside the permitted movement unchanged.

## Design for an assembled product

Start with how the board fits, connects and gets used. A development board should be readable with headers fitted and operable with cables attached. A shield needs the host connectors, standoff heights and nearby obstructions. A repair may need just one accessible replacement. Derive constraints from the product in front of you.

For an unfamiliar form factor, a new product with open usability choices or a rejected design, compare relevant finished products when that can change a decision. Reuse supplied examples or look for public references by generic product features when permitted. Keep private inputs local and respect offline or blind-trial limits. Explain what you learned, where the comparison differs and how it influenced the layout. Photos suggest arrangements. Use drawings for dimensions and the actual netlist for pin assignments.

| When this matters | What to resolve before showing the board |
| --- | --- |
| Ports, mounting, antennas, switches or probes | Check mating directions, occupied space, cable exits, tools and access with other parts installed. Distinguish hard anchors from preferences. |
| Headers, indicators, brand or status text | Reserve visible space early. Check the pin order and viewing side with the real package orientation. |
| Sensitive nets or switching loads | Follow [the actual nets](pcb-design.md#follow-actual-nets) and device-specific layouts. Compare feasible placement of the entire functional group, including protection, bypass, feedback and return paths as applicable. |
| A tight channel | Estimate [escape and return space](quality.md#compare-routing-space-before-selecting-placement) geometrically from pads and effective rules. Revisit affected reservations after process or stack changes. |

Choose the search method and number of options for the decision. Keep project coordinates, scoring, alternatives and exceptions in project scripts. Reject hard conflicts first. Compare gains and regressions in the same units. Treat missing mechanical or electrical evidence as open.

## Local placement example

With `coppertoys[design]`, start each candidate from the same `coppertoys.design.Design` baseline. Keep locks and keepouts. If incident copper prevents a move, identify the affected objects and scope before any [trace removal](native-design.md#3-remove-traces-move-and-reconnect). During a routing hold, use an unrouted baseline or a detached view to avoid edits and fill invalidation. Use detached placement facts if a physical edit would disturb existing copper.

The synthetic six-part example moves only E. `pose_grid` takes offsets in mm and absolute counterclockwise angles. `optimize_placement` tests a bounded grid against same-side courtyards, edges, keepouts and optional `reserved` regions. It minimizes weighted pad distance and configured movement cost. Input order breaks ties. Keep electrical clearance separate from courtyard spacing.

```python
from coppertoys import planning as plan

def place(source):
    choices = plan.pose_grid(source, "E", dx=[0, 0.5], dy=[0], angles=[0, 90])
    return plan.optimize_placement(
        source, {"E": choices}, movable={"E"}, links=[("E.1", "F.1", 1)],
        courtyard_layer=76, spacing=0.1, edge=0.25, max_combinations=20,
    )

def fitted_poses(design, fitted, *, omitted=()):
    fitted, omitted = set(fitted), set(omitted)
    if fitted & omitted or (fitted | omitted) != design.parts.keys():
        raise ValueError("Reconcile the fitted and omitted references with the board")
    return {
        ref: [*design.pose(ref), "bottom" if design.footprint_pose(ref).bottom else "top"]
        for ref in sorted(fitted)
    }
```

Inspect `original_score`, `score`, `evaluated` and `feasible` where useful. `placed = place(source)` leaves the source intact. `placed.poses` covers just the search subset. Use `fitted_poses(placed.design, fitted, omitted=dnp)` with an independently reconciled inventory for the preview and [placement facts](layout-rules.md#record-the-reviewed-positions). The example uses component anchors in the document frame, X right and Y down. Express outline and overlays in the same frame. Account separately for mechanical items without footprints and for pads left by omitted parts.

Deliver the [unrouted placement for review](placement-review.md) for placement-only work or an open decision. For routing already in scope, continue within prior acceptance or explicit delegation.
