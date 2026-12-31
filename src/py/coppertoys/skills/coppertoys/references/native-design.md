# Native PCB design, reopening and manufacturing verification

Use this workflow on a local `HALF_OFFLINE` single-board folder copy. Placement and routing examples assume two layers. Use the requested scope and relevant [design evidence](pcb-design.md). Use an external router only when explicitly selected. For blind trials, agree on inputs, scoring and freeze conditions before starting. Open completed controls only after freezing results.

Choose [placement](placement.md) for component positions or [routing](planning.md) for authorized copper work. Derive each option from the same starting point and retain reference, primitive and net lists before and after edits.

## 1. Fix the baseline and edit scope

Before planning a placement, [confirm the rule profile and verify any import](layout-rules.md). After import, set `MANIFEST` to the verified copy and record its new digest. Apply the same rules to every candidate in the comparison.

Before routing a new or materially changed placement, [obtain placement acceptance](placement-review.md) or follow the user's explicit delegation. Recheck placement against the reviewed limits after moving a part.

Use one Pro installation to verify version, session, Board, PCB and every schematic sheet. Keep the original directory unchanged with its digest. Read the manifest on a closed copy and query the specified net. Add `--board "$BOARD_UUID"` for multiboard queries. Write examples require exactly one board and one PCB.

```sh
coppertoys native-index --path "$MANIFEST"
coppertoys native-index --path "$MANIFEST" --net "$NET"
```

For converted projects, the reader uses an embedded Device default only when the instance omits its Symbol or Footprint. It preserves the original records. If the index reports broken pad references, inspect `native.preview_pad_references(Path(MANIFEST))` from `coppertoys` offline. On a fresh local copy, pass `client=task` inside `with client.task() as task` to compare the current pad IDs and nets with Pro. The preview never changes a record. Review every conflicting net and every unmatched local ID. A shared pin number alone cannot establish a replacement.

After reviewing the exact IDs, use `conversion.repair_pad_references(client, manifest, destination, expected_digest=sha, remove_ids=ids)` from `coppertoys` to prepare a new folder. Supply all approved `source.id` values from the preview. Only obsolete same-net mappings and absent owners qualify. Pro must confirm the current bindings on a private copy and return the same components, pads and electrical netlist after removal. Conflicts, extended records or missing evidence block publication. Never auto-select every ID from an unreviewed preview.

Check schematic graph diagnostics before comparing terminal groups. A pin and a flag at the same point without a wire can trigger `OVERLAPPIN`. Preserve a saved zero-length connection at that point. Compare the resulting group against the native netlists on all root pages.

If Pro migrates a string config to settings, review the changed files and inspect a new copy of the reviewed result with a new digest. An incomplete check can include native DRC, ERC, connection differences and geometry gaps in `error.diagnostics`. Keep manufacturing blocked until a new check passes. For a recognized legacy UNIVERSAL stream with optional CONFIG header and META default sheet, `conversion.migrate_config(client, manifest, destination, expected_digest=sha)` creates a new settings copy. Verify a new native check against its own digest after either operation. Neither helper grants manufacturing approval.

Multilayer through stitching vias require a complete ordered stack with dielectric thicknesses. Blind and unknown spans remain unsupported. Check the plated drill table and every inner film. Single-net solid fills support disjoint and nested closed contours. A plane region requires one exterior containing its clearances. Teardrop contours must contact their referenced copper on the same layer and net. For positive copper STRINGs, install the design and films extras. Native checks use Pro's text-only Gerber and per-string bounds. Missing, negative or ambiguous artwork blocks verification. Offline stroke previews cannot authorize copper text.

Record `sha256` from the first index as `DIGEST`. Confirm that the net's `settings.retLine` is true before previewing the change to hide ratsnest lines.

```sh
coppertoys native-display --path "$MANIFEST" --digest "$DIGEST" --net "$NET" --expected on
```

Append `--apply "$NEW_DIR"` only with authorization and a correct diff. Choose a nonexistent directory outside the project. Investigate mismatched old values, record identities, source digest or format and replan. After reopening, verify visibility, terminal groups and copper. Display changes cannot repair disconnected nets.

- Verify outline, layer order, assembly and mating clearances, holes, slots, keepouts, fixed and movable components and existing copper. Check part numbers, footprints, physical pads sharing pin numbers, NC, DNP and net groups per component.
- Record the baseline on a dedicated copy with `native.examine`. Baseline unconnected nets are allowed. Separate existing issues from new ones and hard constraints from optimization metrics. Write checks and counterexamples first. Record conflicts between factory capabilities and rules as blockers. Never relax rules to pass.
- Keep component groups, topology, layer transitions, obstacles, branch construction, parameter search and scoring in project scripts. Shapely is suitable. Retain inputs, script versions, parameters, units, assumptions, random seeds and tool versions.

### Compare two saved revisions

Use one Board and one PCB per folder. Their UUIDs must match across revisions.
Run [compare_revisions.py](https://github.com/chihosin/coppertoys/blob/main/examples/compare_revisions.py) from a checkout.
Omit `--native-checks` for a saved-only comparison.

```sh
python examples/compare_revisions.py "$OLD_MANIFEST" "$NEW_MANIFEST" --native-checks "$OLD_CHECK" "$NEW_CHECK"
```

`before.compare_revision(after, native_checks=(old_check, new_check))` reads each full
`native-check/2` receipt against its own folder digest. Inspect `before` and `after`
for the digest, target IDs, PCB revision metadata, sheet IDs and any native status.
An empty sheet list means PCB-only coverage.

Read `changes` for the subject, changed fields and both saved values.
A null side marks an addition or removal. Coordinates retain native units.
Terminal rows identify the sheet occurrence, component and pin. Their `peers`
include the terminal itself. Check `names` and `pads` separately.
Review `unresolved` before drawing conclusions about a reused reference or an unknown record.
Request explicit correspondence for ambiguous identities. Check `rules` for pinned scope changes,
coverage and unresolved selectors. Use `PCB.compare_rules` for the full per-net report.

For a [change review](https://github.com/chihosin/coppertoys/blob/main/docs/sdk/pcb-inspection.md#review-the-impact-of-a-revision), add `--impact` to the example. Use `inspection.change_impact(delta, requirements=old_bindings, delivery=old_summary)` to identify affected work. Pass pairs for a variant, profile or process comparison. Check `impacts` for direct dependencies and broader risks, then compare `recheck` with the current evidence. Historical receipts remain tied to the prior revision. A changed layout still needs a decision within the designer's delegated scope.

Use `design.diff(other)` for unsaved previews on a shared baseline.
A revision comparison never authorizes edits or validates an earlier receipt against the new project.

## 2. Place components by pad

`Design` uses the document origin, mm, Y down and counterclockwise angles. Native records typically use mils and Y up. Normalized placement snapshots use the canvas origin. Supply the PCB path, reference, physical pin number, target center, angle and movable reference set.

```python
from coppertoys.design import Design
from coppertoys.native import read_documents

def place_from_anchor(pcb, ref, pin, target_mm, angle, movable):
    design = Design(read_documents(pcb))
    pose = design.pose_for_pad(ref, pin, target_mm, angle)
    design.place({ref: pose}, movable=movable)
    return design, design.pad(ref, pin).center
```

Sketch critical loops from actual pins. Cover approved relative positions, orientations and branch shapes first. Estimate space using real pads and available layers. A routing hold excludes trial routes. Check opposite-side components, vias and traces cutting reference planes. Record placements, offsets, nearest distances and failure coordinates each round. Measure footprint origins, pad centers and physical boundaries separately. Verify orientation against mechanical data, both board views and silkscreen. Confirm all users before editing shared footprints.

## 3. Remove traces, move and reconnect

Create a fresh directory from the same seed each round. For global adjustments, prefer the unrouted revision. For local edits, follow this sequence.

1. Find relevant traces and holes with `attached(ref)`. Verify native IDs and nets. Remove only authorized primitives using `remove_routes(ids, allowed_nets=...)`. Existing copper stays in place when components move.
2. Adjust with `relocate(ref, pose, movable=...)` or `flip(ref, movable=...)`. Flipping mirrors along the footprint's local X axis and preserves anchor and angle. Verify text, layers, pads and assembly orientation.
3. Add traces with `trace(net, layer, width, points)` using `REF.PIN` or mm coordinates as endpoints. Bare coordinates lack terminal net protection. Add copper arcs with `arc(net, layer, width, start, end, angle)`. Record primitive IDs and recheck old and new positions. Direct `trace` calls accept arbitrary geometry. Check all same-net junctions after each batch and after trace simplification.
4. Manage regions with `remove_areas`, `prohibit` and `pour`. Model routing reservations separately from physical keepouts. Leave reference copper space available for pours. Check pads, traces, vias and outline with `CopperBoard.plan_geometry(design)` before repouring. Verify actual coverage on readback.
5. Verify terminals, NC, extra net attributes, differential polarity and groups in `electrical.electrical`. Supply expected sheets, DNP and positive and negative nets. Determine regions by geometric intersection before supplying `resolve_rule`. If priorities or inter-net rules remain unresolved, keep raw rules and units and withhold a pass.

## 4. Save and reopen independently

In this example `project` is the `Project` read before planning and `plan` is the modified `Design`. Supply paths to `Path`. Use separate fresh directories for candidates and evidence outside the source project. Check each preview `changes` group against authorization. This example allows only listed moves and primitive permissions declared by design methods.

```python
import json
from coppertoys.candidate import save_candidate
from coppertoys.copper import CopperBoard, reopen_delta
from coppertoys import Project
from coppertoys.native import check_refill_identity, examine, check_project, read_check, read_documents
from coppertoys.pcb import verify_refill
from coppertoys.design import Design

from coppertoys.quality import routing_profile

def check_angles(board):
    return routing_profile(board.traces, shorter_than=0)["acute_junctions"]

def evaluate(client, project, dest, plan, movable, evidence):
    planned_angles = check_angles(CopperBoard.plan_geometry(plan))
    manifest = save_candidate(client, project.manifest, dest, plan, movable=movable,
                              expected_digest=project.digest)
    before = Project.read(manifest)
    saved = examine(client, manifest, repour=True, expected_digest=before.digest)
    evidence.mkdir(parents=True, exist_ok=False)
    (evidence / "saved.json").write_text(json.dumps(saved))
    check_refill_identity(before, saved)
    check = evidence / "reopened.json"
    summary, status = check_project(client, manifest, check)
    final = Project.read(manifest)
    reopened = read_check(check, final)
    verify_refill(before, final, saved, reopened["report"])
    pcb, = (dest / "pcb").glob("*.epcb2")
    design = Design(read_documents(pcb))
    board = CopperBoard.from_report(design, reopened)
    (evidence / "angles.json").write_text(json.dumps(
        {"plan": planned_angles, "reopened": check_angles(board)}))
    return status, summary, reopen_delta(design, saved, reopened), board
```

Use the original planning `project.digest`. For additional permissions, verify the objects and explicitly pass `footprint_refs`, `process_ids`, `network_ids` or `primitive_ids`. These cover shared footprint users, process settings and layers, nets, and manually edited segments, regions or silkscreen respectively. Record keys include type and native ID. Stop writes on unknown differences.

`check_project` returns a summary and exit code and writes the full receipt to `check`. Read `report` from the full receipt only. `read_check` validates its digest and project binding and can load failed records for diagnosis. Export only after all checks pass.

For a fresh check, use `coppertoys native-check --path "$MANIFEST" --out "$CHECK" --explain` to add `breakdown` to stdout. The receipt stays unchanged. For an existing receipt, call `coppertoys.inspection.explain_check(check, final)` with the matching saved `Project`. Replay opens no session and uses the recorded copper audit.

Report DRC, each sheet's ERC, connection differences and copper failures separately. Zero DRC violations without rule groups leaves DRC incomplete. Include `geometry.missing` even when `geometry.failures` lists a defect. A DRC pass can coexist with traces inside drills. Check films separately.

Review the status, summary and angle findings. Apply any project limit to the relevant geometry and explain intentional exceptions. Compare project identity, components, netlist, rules, stackup, DRC and symmetric differences for each copper region across both readings. Check shorts, opens, islands, dangling ends and copper around holes. Identify the source of every ERC warning. Preserve failed candidates and retry only with a fresh copy.

## 5. Check end-to-end paths and returns

This example requires copper layers 1 and 2 only. Supply endpoints as reference and pin number tuples. `via_mm` is equivalent length per via, `reserve_mm` is additional reserved width and `select` selects opposite-side obstacles to check.

```python
from coppertoys.measurements import trace_path
from coppertoys.geometry import path_traces, reference_coverage, envelope, features, conflicts

def inspect_path(board, start, end, via_mm, reference, reserve_mm, select):
    route = trace_path(board, start, end, via_length=via_mm)
    if route is None:
        raise ValueError("No explicit conductor path could be traced")
    segments = path_traces(board, route)
    coverage = reference_coverage(board, segments, reference)
    obstacles = [item for item in features(board) if select(item)]
    hits = {layer: conflicts(obstacles, region, 3 - layer)
            for layer, region in envelope(segments, margin=reserve_mm).items()}
    return route, coverage, hits
```

- Record actual endpoints, shared nodes, pad access, planar segments and via equivalents separately. Measure individual pairs on multiterminal nets even with total length available. Find parallel segments with `parallel_sections` and merge overlapping intervals per layer. Equal geometric length cannot establish equal delay.
- `reference_coverage` projects full trace widths and end caps onto actual reference copper. Locate gap polygons and document deliberate exemptions and reasons. Use `features`, `conflicts` and `measurements.metal` to check keepout corners, hole perimeters, necks, islands and voids. Evaluate short in-pad segments, branches and bends separately with `track_details`. Projection cannot establish impedance, return current, temperature rise or RF performance.
- For multilayer through-hole boards, check layer order, dielectrics and barrels with `CopperBoard.from_project(project, board_uuid, evidence=receipt)` first. Supply an explicit `reference_layers` mapping to `reference_coverage`. Avoid two-layer formulas. Conflicting layer order requires independent readback. This workflow excludes blind and buried vias, implicit negative planes and multiboard writes.
- If all candidates miss one requirement, inspect fixed items, generation scope and scoring first. Adjust the earliest influential parameter and recheck other nets. Compare before and after views at identical scales, coordinates and layers. Reject hard constraint failures regardless of total score.

## 6. Verify native artwork and independent output separately

Follow the [verification procedure](operations.md#verify-on-a-copy) to run `native-check` and `native-films` on the selected repoured revision. Use `native-check/2` for inspection records and `native-films/2` for artwork records. Inspection status may be `passed` or `warnings`. The latter requires per-sheet review. Recapture evidence after any input change.

On `SCHEMATIC_CONSISTENCY_TIMEOUT` or `SCHEMATIC_CONSISTENCY_UNAVAILABLE`, stop before export. Record the page and wait data from `error.diagnostics` or `EasyEDAError.diagnostics`. Neither case establishes a netlist difference. Inspect `report.consistency` in a fresh receipt for each page's successful wait.

For a PCB-only mounting hole, pass `native-check --path "$MANIFEST" --out "$CHECK" --mechanical H1` or `check_project(client, manifest, check, mechanical=["H1"])`. Repeat the flag for each designator. The physical pads and PCB netlist must have no pin numbers or nets. The receipt records the declarations for repeat checks. Native copper and DRC checks still cover these parts. Declare assembly exclusions separately during film review.

### Pair a PCB mounting hole with the schematic

Pro can still report `Import Changes` when the SDK finds no electrical differences. Inspect the differences in Pro. If a PCB-only mounting hole is missing from the schematic, use its existing device, footprint, designator and Unique ID on both sides. The project must contain a single-part symbol with zero pins and a matching device with `Convert to PCB = yes` and `Add into BOM = no`. All footprint pads must be unnumbered, unconnected, non-plated holes.

Set DIGEST to the index's top-level `sha256` and PAGE to a UUID from `boards[].sheets`. Choose a free symbol anchor on a top-level page without an instance overlay. Coordinates use schematic units of 0.01 inch, Y up. Repeat `--hole REF X Y` for each hole. The command preserves each saved PCB `Channel ID` so Pro can match holes in any input order. Resolve duplicate channel IDs before pairing. Review the preview before applying to a new directory outside the project.

```sh
coppertoys native-index --path "$MANIFEST"
coppertoys native-pair-holes --path "$MANIFEST" --digest "$DIGEST" --sheet "$PAGE" --hole H1 320 580
coppertoys native-pair-holes --path "$MANIFEST" --digest "$DIGEST" --sheet "$PAGE" --hole H1 320 580 --apply "$OUT"
```

Preview runs offline. Apply requires the design extra and HALF_OFFLINE Pro. It changes only the selected schematic file in `project/`, copying missing library definitions from the project. It runs a full native check before publishing the copy and `check.json` together. A failed design check returns exit 3 and keeps the report for diagnosis. If the check passes but Pro reads back a different part binding, the command stops without publishing the copy. Inspect label clearance and resolve any remaining import differences before export. Run subsequent `native-check` commands without `--mechanical H1` for the paired hole. Keep `--mechanical H1` for assembly review.

```python
from coppertoys import Project
from coppertoys.delivery import review

def display_preview(manifest, digest, name):
    source = Project.read(manifest)
    edit = source.edit(expected_digest=digest)
    edit.set(source.board().pcb.net(name), "retLine", expected=True, value=False)
    return edit.preview()

def inspect_delivery(manifest, proof, films, dnp, mechanical):
    result = review(manifest, proof, films, dnp=dnp, mechanical=mechanical)
    return result["drills"], result["layers"], result["assembly"]
```

`delivery.verify_bundle` verifies bindings between project, inspection and export. Then inspect manufacturing contents as follows.

1. Compare traces, pads, vias, mask and silkscreen per layer with `artwork.film_geometry`. Use `drill_geometry` for drill diameter, center, slot length and plating class. `CopperBoard.from_report` links solid pours to native `fineness`. Expand outer boundaries by half the line width and shrink internal holes accordingly.
2. Review `copper_missing_mm2` and `copper_extra_mm2` per layer. Calculations include unnumbered pads. Copper registration tolerance is 0.003 mm. Check holes separately. Overlay aligned geometry with `delivery.overlay(before, after)`. Gray indicates shared areas, red removals and blue additions.
3. Merge actual paste apertures first. Use `aperture_map(image, targets)` to check missing and shared openings and area differences. Clipping pad by pad can hide bridges. Verify automatic and manual outline overlap, actual width of zero-width paths, split windows and intended paste reduction. Check silkscreen encroachment on openings.
4. Verify BOM, placement center, origin, side, rotation, part number and exclusions per reference. JLC placement tables use mm. Offline centers use the bounding box of physical pad centers. Compare asymmetric footprints and arbitrary angles against native placement tables.

Standard two-layer projects can use verified native artwork directly without an external job. Supply complete assembly plan JSON to `PLAN`, match `VARIANT` to the plan's `name` and choose a fresh `PRODUCTION` directory outside the project. Decide machine placement, manual installation or omission per reference. Resolve missing parts, exemptions and warnings first.

```sh
ctc export --path "$MANIFEST" --against "$CHECK" --films "$FILMS" \
	--plan "$PLAN" --variant "$VARIANT" --out "$PRODUCTION"
ctc export --path "$MANIFEST" --against "$CHECK" --films "$FILMS" \
	--plan "$PLAN" --variant "$VARIANT" --out "$PRODUCTION" --verify
```

For Pro IPC-2581C, capture with `ctc native-fab` and request `--ipc2581c`. Use fresh directories for each capture method. Multilayer readback is diagnostic only and cannot authorize a two-layer production package.

For offline generation, use a fresh directory and specify drill options explicitly. Recompute and check outputs against the native films and independently parsed geometry. Record independent IPC-2581B and Pro Rev C separately. Keep diagnostic output out of production.

```sh
ctc fab --path "$MANIFEST" --board "$BOARD_UUID" --gerbers --drill --out "$PY_FAB"
ctc fab --path "$MANIFEST" --board "$BOARD_UUID" --gerbers --drill --out "$PY_FAB" --verify
```

Retain raw readings, scripts, parameters, images and metrics. Rerun from clean inputs and verify design identity, rules, geometry and outputs. Classify results as passed, warning, unverified or blocked. Freeze initial results before opening agreed controls.

## Starting with unplaced components or controlled trace removal

Read the project from a fresh HALF_OFFLINE copy. Use `native.validate_sources(client, project)` to collect Pro's format reports by relative path, including unchanged pages and configuration. Preserve host warnings. On a format failure, inspect `EasyEDAError.diagnostics` for the path and raw result. Stop writing and record the type, ID and field for each missing value. Never guess missing values.

`native.examine(repour=True)` validates all streams before opening the copy. Pass `expected_digest=project.digest` to bind the operation to the reviewed input. Check the saved target and every rebuilt layer with `native.check_refill_identity(project, saved)` before reopening.

Pads parked outside the outline may have no copper after clipping. In this case `check_project` refuses to issue a passing record. Read native DRC and ERC with `native.examine(client, manifest, expected_digest=project.digest)` for the baseline. Repour and reopen independently after placement.

```python
from shapely import Point
from coppertoys.geometry import FeatureIndex
from coppertoys.route_checks import check_plan_spacing

def inspect_plan(design, xy_mm, layer, clearance_mm):
    index = FeatureIndex.from_design(design)
    nearby = index.query(Point(*xy_mm), layer, clearance=clearance_mm)
    return nearby, check_plan_spacing(design, clearance_mm)
```

Here design is a board-level Design. Queries preserve input order and include exact contact. Rebuild the index after edits. Holes and mask openings return separately. Check design.keepouts(), via_keepouts() and the outline separately. Planning clearance compares different-net copper envelopes before drilling, clipping and pouring. On real boards use FeatureIndex.from_board(board) to search envelopes including pours and route_checks.check_spacing(board, minimum_mm) to check actual copper after drilling. An unresolved result without comparable objects cannot pass.

## Distinguish changes before and after saving

Before editing a copy, retain the original `Project.read` result and the full
`EasyEDADesign.preview()` after planning the route. For a custom generator,
project its intended additions in memory through the public PCB edit methods.
After saving, read the closed copy and compare its copper lines and through vias.

```python
from coppertoys import Project, route_checks

def saved_route_delta(before, saved_manifest, intent, check_path=None):
    return route_checks.compare_saved_routes(
        before, Project.read(saved_manifest), preview=intent, reopened=check_path,
    )
```

The optional `check_path` points to a full `native-check/2` receipt. Supply
`saved_session` and `reopened_session` to verify distinct recorded sessions.
Without the receipt, connectivity stays unknown. Read `reopen` for native DRC
and disconnected nets independently of the geometry `status`.

Inspect `nets` and `examples` for missing and extra geometry in native mil.
Reversed endpoints and new IDs can match. Duplicates count separately.
A split can fail exact geometry while retaining connectivity. Stop on
`unsupported`, a stale baseline, or a mismatched receipt. Never retry a write
based on this report.

Set `input_grid_mil` only when the generator rounds new route coordinates and
dimensions to a documented grid before submission. Inspect `raw` for counts
before conversion. Half-grid ties, collapsed shapes, and collisions between
distinct inputs prevent a match. Existing and saved records retain full precision.

Use `candidate.changes(base, trial)` before saving. Pro updates the PCB document header on save. Load the original and reopened boards as fresh Design objects and call `candidate.compare_saved(base, reopened_design)`. revision separates changes in client, version and updateTime present on both sides. changes retains primitive, placement, rule and footprint differences. Changes to locked objects or other unauthorized records still raise errors. This comparison grants no write permission and excludes pour caches, schematics and the project manifest. Use `pcb.verify_refill` separately for file protection across repours.

Check outlines with the full trace width. Endpoint-only checks can miss straight segments crossing a notch. The input below is a board-level Design and distances use mm.

```python
from coppertoys.copper import CopperBoard
from coppertoys.geometry import edge_conflicts, plan_features

def route_edges(plan, clearance_mm):
    edge = CopperBoard.plan_geometry(plan).edge
    routes = (f for f in plan_features(plan) if f.kind in {"track", "via"})
    return edge_conflicts(routes, edge, clearance=clearance_mm)
```

Results include violation position xy, off-board area outside_mm2 and edge distance distance_mm. Specify factory or project edge clearance explicitly. Internal cutouts participate in the calculation. Check non-plated holes, keepouts, components and actual manufacturing layers separately.

For unplated mounting and connector holes, call
`geometry.npth_conflicts(design, minimum_mm)` with the applicable drill-to-copper
clearance in mm. Use `ref` and `local_id` to distinguish unnumbered holes.
The check covers planned pads, vias and tracks, including contact. Check drilled
pairs, plated holes, actual pours and native DRC separately.

Before routing, use the verified baseline check's `receipt["report"]["ruleSet"]`.
Call `electrical.route_sizes(rules, net)` for track width, via diameter and drill
diameter in mm. Use `electrical.spacing_table(rules, net)["mm"]` for individual
object pairs such as Track and Hole. Missing cells are unresolved. Do not copy
raw board rule fields as diameters. Run `route_checks.plan_size_conflicts(plan, rules)`
before writing. Check spacing and annular rings separately. For independent
reopening, pass `pcb.verify_refill(before, final, saved, receipt["report"])`
with the original pre-repour Project and the raw saved report.

Call geometry.courtyard(plan, ref, layer_id) with the actual project courtyard layer number. Use FeatureIndex for same-side contact and clearance and edge_conflicts for board edges. The interface covers a single closed POLY. Obtain separate mechanical evidence for other footprints. Compare overhanging fixed connectors against originals and retain unresolved mating and 3D constraints.

If power path_details lacks an explicit path, inspect copper and endpoints first. Only for confirmed connectivity inside one pad, estimate separately with measurements.path_through_pad(board, start, end, through=intermediate). Report each segment and the in-pad bridging distance separately. Keep the original unresolved finding. Never use this estimate for differential acceptance.
