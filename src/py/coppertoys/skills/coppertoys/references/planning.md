# Route a reviewed PCB candidate locally

Use `coppertoys[design]` and a `coppertoys.design.Design` in board mm with native numeric layer IDs. For an existing accepted layout, stay within the requested change. For new or materially changed placements, [verify the decision and recover the candidate](placement-review.md#resume-a-reviewed-placement) before routing. Continue from that geometry without repeating the placement search. A hold excludes trial routes, vias and pours.

## Choose tools for the geometry

Compare routes from the accepted baseline. Protect the actual return path, clearances, locks and relevant [circuit constraints](pcb-design.md). If geometry needs to move outside the approved scope, return to [placement review](placement-review.md).

| Need | Optional SDK tools |
| --- | --- |
| Coupled paths | `differential_route` and `return_corridors` for explicit path and reference reservations. Refresh reservations when geometry changes. |
| Signal escapes | `route` supports grid search, bend cost and via budgets. Choose `routing_style="orthogonal-45"` for regular single-ended runs through off-grid endpoints. Use `Design.trace` and `Design.via` for chosen paths. |
| Ground and power | `stitch_return`, `power_pour` and `Design.pour`. Measure what actually connects after refill. |
| Evaluate a candidate | [Review and compare actual geometry](quality.md#inspect-a-candidate-or-a-delivered-board). Electrical needs can justify a geometric exception. |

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
