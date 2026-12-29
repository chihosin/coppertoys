# Route a reviewed PCB candidate locally

Use `coppertoys[design]` and a `coppertoys.design.Design` in board mm with native numeric layer IDs. For an existing accepted layout, stay within the requested change. For new or materially changed placements, [verify the decision and recover the candidate](placement-review.md#resume-a-reviewed-placement) before routing. Continue from that geometry without repeating the placement search. A hold excludes trial routes, vias and pours.

## Constraints and sequence

Check the effective rules, critical paths, exceptions, locks, keepouts and return space. Derive comparable routes from the same reviewed baseline. Limit removals to authorized objects and nets. Budget search nodes and layer transitions. If a route fails, report the cause and try an alternative within scope. Return to [placement review](placement-review.md) if geometry must change beyond agreed limits.

1. Route constrained paths such as differential pairs and RF first, then compute reference layer reservations. Order escape segments in the direction of travel. For a centerline along positive X, the first trace lies on the smaller Y side. Trunk and supplied escape segments share a width. Draw narrow escapes separately and explain why. Abandon branches with failed offsets, crossings, obstacle collisions or excessive specified local skew.
2. `return_corridors` projects all selected segments, branches and end caps at full width plus margin onto explicit reference layers. Recompute after every route change. Merge the resulting layer-indexed polygon snapshot with project keepouts as needed and pass it to `reserved`. Check ground vias and return continuity separately at transitions.
3. `route` runs eight-direction A* between pads and connects the final segment exactly to off-grid endpoints. Per layer, it tries one or two horizontal, vertical or 45° segments, accepting simplification only when obstacle checks pass and combined length and bend cost does not increase. The grid starts at the first pad. Express bend and transition costs as equivalent lengths. Ordinary through-via search requires both `via=ViaSpec(outer_diameter, drill_diameter)` and `max_vias>0`. Check entire segments and all crossed layers. Avoid reservations and foreign copper. Search and simplification reject new acute joins with existing traces on the same net and layer, including joins between grid points. Update candidates after each trace and review duplicates, reversals and short segments. Preserve original VIA rules because the host may drop this flag.
4. `stitch_return` searches eight rays from a reference pad for available via positions and generates short connections. `power_pour` merges trunks and branches of differing widths and clips against board shape, pour exclusions and reservations. Use native pour order, smaller numbers first. Reject split boundaries, holes and loss of same-net anchors. Verify actual clearance, area and connectivity after native repouring.

## Runnable recipe

Pass the reviewed `placed.design` from the [six-part placement example](placement.md#local-placement-example) to `route_reviewed`. This in-memory example assumes routing is authorized and the input is unrouted. Below, A and B belong to P, C and D to N, E and F to G. All use pin 1 and top pads. Choose functions, layer order and parameters according to real topology. Never apply example rules directly to production boards.

```python
from coppertoys import planning as plan
from coppertoys.copper import CopperBoard
from coppertoys.quality import pad_notches, routing_profile

def route_reviewed(design):
    pair = plan.differential_route(
        design, ("P", "N"), [(3, 4.5), (9, 4.5)],
        layer=1, width=0.2, gap=0.8, clearance=0.1, edge=0.15,
        leads=(["A.1"], ["C.1"]), tails=(["B.1"], ["D.1"]), max_skew=0.2,
    )
    keep = plan.return_corridors(
        pair.design, ["P", "N"], reference_layers={1: 2}, margin=0.25,
    )
    branch = plan.route(
        pair.design, "E.1", "F.1", layers=(1, 2), width=0.2, step=0.25,
        clearance=0.1, edge=0.15, bend_cost=0.2, via_cost=2,
        via=plan.ViaSpec(0.5, 0.25), max_vias=1, max_nodes=5000, reserved=keep,
    )
    stitch = plan.stitch_return(
        branch.design, "E.1", reference="G", layer=1,
        via=plan.ViaSpec(0.5, 0.25), width=0.2, clearance=0.1, edge=0.15,
        step=0.1, steps=12, reserved=keep,
    )
    geometry = CopperBoard.plan_geometry(stitch.design)
    for hit in pad_notches(geometry)["preview"]:
        print("Review pad entry before pouring", hit)
    if hits := routing_profile(geometry.traces, shorter_than=0)["acute_junctions"]:
        raise ValueError(f"Review acute junctions before pouring: {hits}")
    return plan.power_pour(
        stitch.design, "G", 1, [(1.2, ["E.1", "F.1"])],
        name="feed", order=1, fineness=0.1, edge=0.25, reserved=keep,
    )
```

## Save and evaluate

Screen all junctions including branches on unsplit segments before pouring and on reopened copper. Compare exposed pad notches with actual artwork even when DRC passes. Check `candidate.changes`, `route_checks.check_plan_spacing`, `route_checks.plan_size_conflicts` and `Design.via_keepouts()`. Reservations constrain only new geometry accepting that parameter. Recheck existing copper, thermal reliefs, return detours and native keepouts. Candidate pour `boundary_mm2` measures only the boundary. Differential `skew_mm` measures only the current generated section. Remeasure complete endpoints for final review.

Follow [saving and independent reopening](native-design.md) to obtain copper and artwork evidence for the same project. Apply identical thresholds to every candidate per [acceptance checks](quality.md). Record failures and evidence gaps. Local search alone cannot establish global optimality, correct impedance, current capacity or production readiness.
