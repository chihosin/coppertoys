# Compare a local step with a longer reroute

Start with a selected `quality.routing_jogs(board)["findings"]` row on a digest-checked board. Get the spacing rule and protected nets from the project. Pass the ordered line IDs of the step and any locked line IDs. The copper model does not retain editor lock flags.

```python
from coppertoys.route_alternatives import review_route_alternatives

def compare(board, step, spacing_mm, neighborhood_mm, keepouts, feed, ground, locked):
    options = {
        "minimum_mm": spacing_mm,
        "parallel_range_mm": neighborhood_mm,
        "track_keepouts": keepouts,
        "protected_nets": {feed: "preferred"},
        "reference_nets": [ground],
        "locked_ids": locked,
    }
    for expand in (False, True):
        report = review_route_alternatives(
            board, step["primitive_ids"], expand=expand, **options
        )
        if report["status"] == "unresolved":
            print(report["unresolved"])
            continue
        print(report["primitive_ids"], report["anchors"], report["unverified"])
        print(report["decision"], report["reason"], report["alternatives"])
        for path in report["candidates"]:
            print(path["name"], path["length_mm"], path["clearance_mm"])
            print(path["limiting_feature"], path["drill_contacts"])
            print(path["projections"], path["rejections"], path["warnings"])
            print(path["blockers"], path["tradeoffs"], path["appearance"])
```

- With `expand=False`, hold the selected endpoints fixed. The default walk follows the same equal-width, single-layer runs as `routing_jogs`. Check both anchors before proposing an edit. A free end remains `open`. Resolve ambiguous junctions, width changes, sampled arcs, and contacts inside an unsplit line before broadening the scope.
- Compare the original, the direct segment, and both orders of axial and diagonal travel. An aligned direct segment needs no bend. Check `axial_or_45` separately from spacing. To compare a manual reroute, pass `paths={"detour": [start, *bends, end]}` in board millimetres. Use the exact `point_mm` coordinates of the two anchors in order.
- Inspect the closest foreign fixed copper and the nearest drill separately. `drill_contacts` lists zero-based vertices in each hole. Dynamic pours require refill. A supplied board without pour classification treats every zone as fixed.
- Check `in_window` on each original line. `centerline_intersects` tests the line against projected protected copper. A positive `overlap_mm2` with a clear centerline locates an edge or end cap overlap. Set avoidance to `required` only for an explicit project constraint. Any projected contact then rejects that candidate. A `preferred` contact adds a warning.
- Read `references` on each crossing for coverage of the projected centerline intersection and copper overlap on intervening layers. This local evidence cannot establish coupling, return performance, or impedance.

Pass a reusable list of prohibited track polygons on the reviewed layer. Use an empty list only after checking that none apply. For all ordinary windows in a design, use `routing_style={"detours": {"minimumMm": spacing_mm, "parallelRangeMm": neighborhood_mm}}` in a Python routing review. This also reads locks, track and copper prohibitions, fixed fills and declared pair membership. The standalone function needs explicit project constraints. Check pair membership and special styles separately.

Read `blockers` before considering bend savings. A legal heading can still make a sharp turn at a retained neighbor. Clearance is an edge gap. `clearance_margin_mm` subtracts the supplied minimum and uses zero gap for overlaps. Check the actual per-net rules as well. `contact_patches` reports extra same-net overlap beyond normal joints. Old incidental overlap must lie within copper already shared at an endpoint. Inspect `preserved_contacts`, `lost_contacts` and `new_contacts`. A displaced patch on one object can appear in both change lists. A copper-only spur away from the joint needs independent resolution.

Repeated pin numbers use the local pad ID to identify the physical land. Resolve ambiguous pad or via IDs before comparing paths. For nearly parallel tracks, the limiting gap uses the closest point within their shared interval.

Read `appearance.ends` for pad departure and the first exposed heading outside a pad or via. `parallel` groups projected lengths and gap ranges by neighboring net and line. `opposing_gaps` compares the nearest edges on both sides over their common run, weighted by length. A missing measurement means no comparable run. These are visual cues. A change in an already uniform gap can matter even if clearance increases.

Compare `simplify` candidates at equal length and check any `shorter_paths` separately for tuning. `retain` applies only to the tested options. For `review` or `unresolved`, resolve missing constraints or contacts before proceeding. Keep raw jog findings, aesthetic tradeoffs and required rejections separate.

For `CopperBoard.plan_geometry(design)`, supply `plan_layers=design.layers` to describe the intended order. A plan screens pad, trace, via, and drill envelopes only. It lacks fixed fills, pours, and physical reference coverage. On a physical board, use the bound stackup and post-drill conductors for projection.

Keep the original and rejected comparisons. A shorter path or an empty rejection list does not qualify a change. Check keepouts, same-net connectivity, and project rules. Verify any authorized edit after refill and independent reopen on a fresh HALF_OFFLINE copy.
