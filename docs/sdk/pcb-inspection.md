# PCB inspection recipes

## Review a board during design

Use `coppertoys[profile]` for the read-only screen. [Run the example](../../examples/review_board.py) in a new output directory. The screen does not launch Pro, edit the project or grant production approval.

```python
from coppertoys import EasyEDAPcb, Project, quality
from coppertoys.copper import CopperBoard
from coppertoys.review import review_project, summarize_review

def inspect_candidate(manifest, board_id, evidence, labels):
    p = Project.read(manifest)
    report = review_project(p, board_id, evidence=evidence, labels=labels)
    brief = summarize_review(report, examples_per_check=1)
    board = CopperBoard.from_project(p, board_id, evidence=evidence)
    group = brief["groups"].get("copper_notches", {})
    for hit in group.get("examples", []):
        yield hit, quality.review_svg(
            board, layer=hit["layer"], xy=hit["xy"], net=hit["net"]
        )
```

`EasyEDAPcb.review()` exposes the same screen. Use `checks=["routing", "silk"]` to narrow the scope. Use `plan=True` for unfilled drafts or `review_plan(design)` for a Design candidate. Plans do not predict actual fill. Saved checks use linked caches. Native checks require a matching native-check/2 receipt or raw `native.examine` result. The label inventory is always drawn from board records. A raw readback can corroborate string identity, position and rule records but does not bind an entire project revision. Use a digest-bound receipt for delivery. Keep Gerber, return paths, assembly and DRC evidence separate.

```sh
coppertoys pcb review --path "$MANIFEST" --only routing --plan
coppertoys pcb review --path "$MANIFEST" --only routing --only copper --summary
coppertoys pcb review --path "$MANIFEST" --board "$BOARD" --profile "$PROFILE" --check "$CHECK" --labels "$LABELS"
```

The CLI reports JSON. Exit 0 covers measured and advisory results, 1 invalid inputs, 2 incomplete evidence and 3 physical connectivity failures or unmet label requirements. Inspect all lists even when a failure takes priority. `--only` is repeatable. A full screen enables the following sections.

| Scope | Interpretation |
| --- | --- |
| routing | Centerline junctions, pad notches, small steps along open runs, off-center and oblique land crossings. `pad_side_contacts` also highlights a trace running along a same-net land when the axis stays outside but the stroke overlaps. It excludes end caps and defaults to one trace width of overlap along a single segment. Adjust `min_run_widths` for closer inspection. Check actual branches, clearance, length tuning and intentional escapes. |
| copper | `connectivity` reports the existing post-drill audit, including opens, shorts, isolated fills, point contacts and traces lost to drilling. `copper_notches` measures empty wedges on post-drill contours with a local probe. Features below probe scale can be missed. Single-object observations are grouped under `intrinsic`. Registered film geometry is an optional independent input via `layer` and `image`. `track_coverage` compares full pre-drill strokes to same-net zones, including fixed fills. Frozen overlap cannot prove safe deletion. |
| power | `pour_connections` screens plated through lands within one thermal gap plus a matching allowance of a same-net fill on that layer. Uses native rules and saved PAD overrides. Only native POURs enter the attachment test. Fixed fills and planes still contribute to connectivity and copper area. For supplied boards, `CopperBoard.dynamic_pours` can identify eligible (layer, primitive ID) pairs. Omitting it treats all supplied zones as pours. Region-dependent controls need separate selection. An isolated pour may coexist with a conducting track. A single wide crossing may be a partial direct feed or a thermal spoke. Inspect unresolved attachments in context. This screen cannot establish current capacity or cover distant or missing pours. |
| silk | Supply a JSON list of expected board strings such as `[{"layer":3,"text":"EN"}]`. Matching uses exact text, layer and multiplicity. Visible attributes, vector graphics and footprint artwork cannot substitute for a board string. Check position, legibility, pin mapping and film orientation separately. With no expectations, editability coverage remains unknown. |

Pass the project's DESIGN.md or use the standard sibling discovery order. For scoped review, `pcb.json` can contain just the format and routing or silkscreen preferences. The starter `pcb.json` defines `silkscreen.editableText` and four boolean `routingPreferences`. Setting a routing preference to false removes the corresponding advisory from the summary while retaining measurements. `avoidAcuteCopperCorners` covers junctions, pad notches and copper notches. Project settings override defaults for saved and pending reviews. The screen applies starter preferences to omitted fields. For compatibility, `check_intent` scores only requirements declared in the profile. Declare `editableText` explicitly when using that separate candidate comparison. An explicit false for editable text permits outlined labels. The optional label list describes only the strings in scope. Use an empty list for a design known to require none. A project script supplying `check_intent` facts should report `silkscreen.editableText` from its verified inventory.

### Locate a representative finding

Use `--summary` for counts and one example per populated family. Omit the flag to get the full report. In Python, keep the full report and call `summarize_review(report)` to avoid repeating the checks. The summary creates no files. It keeps the original scope, evidence, identity, policy and outcomes.

1. Read `failures`, `advisory` and `missing` together. Check `requirements` for missing inputs and `coverage` for the measured scope. A local pour measurement can say `failed` while the review lists it as advisory. Check separate tracks and the connectivity audit before reporting an open net.
2. Open a family under `groups`. For example, Orbit has 20 `acute_junctions`. The first example points to `/checks/routing/acute_junctions/0`, where GND traces `id105` and `id354` meet on layer 2. This angle measures centerlines in degrees. Inspect actual copper separately.
3. Resolve each JSON Pointer against its original full report. If `location_unavailable` appears, use the supplied object IDs or source records. Inspect `unresolved_reasons`, `unresolved_detail` and any `unmapped` pointers before drawing conclusions.

Each family reports a total `count`, an `omitted` count and the number of `groups` by layer, net and known region. The largest group sets `group_count`. Frequency does not measure risk. Set `examples_per_check` to a nonnegative integer. Extra examples visit other groups before repeating a group. Findings take priority over unresolved examples within that limit. Zero retains the counts and reasons. Each example shows up to four entries per list. Its `omitted` map records any remaining entries.

For close-ups, `quality.review_svg(board, layer=1, focus="R1.1", span_mm=4)` returns SVG in board mm, viewed from above. Use `net` to highlight one net or `xy` to center a finding. Hiding zones with `pours=False` also hides fixed fills and planes. Both images use the same framing. Re-evaluate any edited design against fresh copper.


Use Python 3.12 with the SDK design and films extras. Keep all geometry in board millimetres with Y down. Layer 1 is top and 2 is bottom. Read inner IDs in physical order from the bound stackup. Choose physical pad keys such as `J1.1#p4` for repeated pin numbers. A simple `J1.1` must identify one land. Keep project files and decisions outside the checkout.

```python
from coppertoys import Project, delivery, inspection, quality
from coppertoys.copper import CopperBoard
from coppertoys.native import read_check

project = Project.read(manifest)
proof = read_check(check, project)
board = CopperBoard.from_project(project, evidence=proof)
inventory = quality.route_inventory(board)
process = inspection.inspect_process(manifest, check, films, profile=profile, variant=variant)
```

Inspect `failed`, `unresolved`, `advisory`, `excluded` and `evaluated` together. A failed measurement takes priority over incomplete evidence. The inventory returns the underlying physical audit plus intervals and via contacts. Its cycles and overlaps need review. The repeated area is length times redundant width, without end caps. Only the manifest-based process call verifies the native bundle. For the lower-level calls record the project and input hashes alongside the measurements. Use `json.dumps(report, default=inspection.encode, allow_nan=False)` for trace records.

## Compare saved rules

Use `before.compare_rules(after, baseline=old_digest, final=new_digest, native_checks=(old_check, new_check))` on two saved PCB views. Pass `region_sets=[["A", "B"]]` for known region intersections. Native checks corroborate base per-net spacing, track and via assignments. Review peer and region settings independently. An approval consists of the exact returned `approval` mapping and a nonempty `reason`. A stale approval cannot cover a new digest. Conflicting evidence remains unresolved.

## Select process rules

This synthetic profile illustrates field names. Replace the example URL, copper weights, service, materials and every limit. Supply a named assembly plan with a `parts` map covering every reference. `inspect_process` validates each fit decision, records the plan digest and compares the full profile including internal cuts and both masks against the project. Use `variant_review` for BOM and paste discrepancies.

```json
{
  "id": "coupon", "vendor": "fixture", "service": "rigid",
  "source": "https://example.org/fixture", "revision": "A", "units": "mm",
  "finish": "test", "mask": "test", "routing": "mill",
  "layers": {"1": {"role": "outer", "oz": 1}, "2": {"role": "outer", "oz": 1}},
  "rules": [
    {"check": "gap", "minimum": 0.25, "relation": "same", "layer": 1},
    {"check": "slot_ratio", "minimum": 2, "plated": true, "layer": 1},
    {"check": "mask_dam", "minimum": 0.1, "layer": 2},
    {"check": "edge", "minimum": 0.2, "process": "mill", "layer": 1}
  ]
}
```

Each rule selects one physical layer and a minimum. Set `uncertainty` in the rule's units to flag marginal results. The 0.003 mm registration tolerance does not define process uncertainty. Set a realistic error budget for arcs, rounded tools, mask registration and tessellation. For an approved exception give `exceptions` an entry with the exact check, layer, objects and reason. Preserve the underlying result.

| Checks | Measurement and required context |
| --- | --- |
| `gap`, `width` | Opposing sections through void or metal on the pre-drill image. Optional `relation` is `same` or `different`. Optional `pair` lists two feature kinds drawn from pad, via, track and pour. Check unmapped features separately. |
| `area`, `angle` | Polygon area in mm² and convex exterior angle in degrees. Small features and intentional tapers require review. |
| `tool`, `finished`, `slot_ratio`, `hole_gap`, `ring`, `hole_copper` | Optional Boolean `plated`. Use `compensation_mm` for the total diameter reduction. Slot ratio uses overall length divided by tool diameter. A retained ring uses the intersection of the film and intended land. Identify omitted inner lands explicitly with `unused` operation IDs. |
| `mask_dam`, `mask_track`, `legend_mask`, `legend_land` | Inspect actual openings, shared windows and printed legend. Review intentional trace entries separately. |
| `edge` | Use process `mill`, `score` or `tab`. Milling defaults to the registered design perimeter including cuts. Pass other boundaries as `sections={"score": [line]}` with board-space Shapely lines. Check panel drawings independently. |

The section search samples opposing polygon edges. Curved or nonparallel necks may need additional CAM sections. Check the film registration and actual process coverage independently. The enabled checks do not change electrical spacing rules or the default export policy.

## Inspect assembly and access

Use the same physical board, masks and fitted parts throughout. The following calls use external drawings and project inputs. The [synthetic recipe](../../examples/pcb_inspection.py) runs without a project. The [mechanical fixtures](../../tests/test_quality_inspection.py) and [access fixtures](../../tests/test_access_review.py) show complete numeric inputs.

```python
mounts = quality.mounting_clearance(board, hardware, masks=masks)
parts = quality.body_clearance(bodies, edges, minimum=body_gap)
thermal = quality.pad_connections(board, requests, window=radius, pairs=passives)
returns = quality.bypass_paths(board, assignments, fitted=fitted, loads=loads)
access = inspection.probe_access(board, targets, masks=masks, tip=tip, shank=shank,
                                 tolerance=alignment, obstacles=obstacles, enclosure=verified_access,
                                 variant=variant["name"])
modes = inspection.programming_paths(board, requirements, fitted=fitted, links=links,
                                      variant=variant["name"], probes=access, connections=design.connections(),
                                      assembly=(project, variant, reviewed_films))
marks = delivery.orientation_review(mark_specs, legend=legend, masks=masks,
                                    placements=placements, cpl=cpl,
                                    tolerance=center_error, angle_tolerance=rotation_error)
returns_and_cables = quality.emc_review(board, signals=signals, transitions=transitions,
                                        perimeters=perimeters, loops=loops, cables=cables,
                                        fitted=fitted)
```

- Key real legend and mask polygons by outer layer. A hardware section selects a hole or `cutout:0`, a layer, diameter or hex across flats, rotation, travel offsets, positional tolerance, optional inner diameter, height and allowed nets. Without hardware the call measures rims only. Use a fixed rotation in degrees or an increasing pair such as `[-15, 15]` for the permitted range. Unknown rotation sweeps all hex corners. Partial sweeps use outer tangents at most one degree apart. Allow for radial overestimation up to `radius * (1 / cos(0.5°) - 1)` when reviewing marginal contact. Check covered copper as well as exposed metal.
- Use actual body polygons. Supply a board-space axis or transform a drawing with center, layer and angle. For confirmed MLCCs include the long axis. Name each score, tab and routed segment individually. Scope exceptions to reference, face and edge.
- Specify each pad, layer and intended thermal gap. Use `electrical.thermal_defaults(rule_set, net, multi=multi, pad=pad_body)` as `defaults` for supported native all-layer copper rules. The helper converts saved pad gaps and widths from mil to mm. Keep layer-specific and plane rules separate. The spoke count can come from explicit pad settings or ranked zone, plane, layer and pad defaults. The measurement uses three contour offsets. Compare two pads with `pairs=[("R1.1", "R1.2", 1)]`. Zero total copper gives no ratio. Area imbalance is advisory.
- Assign load, supply and ground pins, supply net, reference net and target layer. Set `plane` to the fill ID and `anchor` to an independently verified point when multiple regions exist. Use a closed ordered board-space loop only when independently traced. The area describes the XY projection. It cannot establish inductance.
- Supply probe tip and shaft diameters, alignment allowance, target and return terminals, face choices, expected readings and maximum spacing. Include installed bodies and hardware in the obstacles. Review the candidate pair on the actual fixture. If nearby regions overlap the shaft exclusion and no tested center pair fits, check the unresolved result against the fixture geometry.
- Declare each device and mode separately. Use the current EasyEDADesign and match the requirement’s `instance` to the terminal sheet path. Repeated pad numbers require a local pad ID. Each required role names a pin and alternate access paths. Each fitted link must name two distinct pins on its own reference. Recompute probe results after any board, variant, mask or fixture change. The programming check compares the copper and terminal digest and any supplied variant name. Include firmware and reset-state evidence. Use `CopperBoard.from_project` and supply the result of `delivery.review` from the same project as `reviewed_films`. Keep enclosure operation and programming tests separate.
- Bind each polarity template to the package drawing, revision and marked pin. Supply local template, search region and body. Normalize both native placements and supplier CPL to board coordinates, side, pin and angle first. Preserve the supplier zero correction as `offset`. Review hidden, ambiguous or missing marks on actual films and confirm the factory preview.
- Declare both reference region IDs for transitions. Supply the signal layer mapping so that each incident trace can be checked against its selected plane. Use closed perimeters with exclusions in arc-length coordinates. A wrapping exclusion can cross zero. Include connector and load endpoints in `fitted`. Trace cables through each fitted filter’s own pins and the connector return. A geometric report cannot establish EMC compliance.

## Compare unrouted placements

[Placement channels](../../examples/placement_channels.py) compares alternative poses on the same board. `planning.measure_channels(design, sections=cuts, rules=rules, reserved=areas)` measures continuous openings across each specified line in board mm. Compare the limiting objects and signed margin with the requested tracks and spaces. Two smaller disjoint openings cannot serve a wider group. A viable cut gives no route between distant pads. Keep connector sweeps, fitted heights, local priorities and the final choice in the project.

## Measure selected circuits

[The circuit example](../../examples/circuit_requirements.py) accepts a JSON array of sourced limits. Use endpoints that resolve to one sheet instance, component, pin and physical pad. Inspect lookup failures before relying on a measurement.

```python
from coppertoys import Project, profiles, quality

bound = profiles.resolve_requirements(
    manifest, requests, profile=design_profile, variant=parts,
)
results = quality.measure_requirements(Project.read(manifest), bound, evidence=proof)
```

Pass a matching `native-check/2` mapping as `proof`, or omit evidence to inspect saved copper. Look for `unresolved` when paths branch, additional copper changes the possible routes, a required part is absent or a pad remains ambiguous. A selected component link expresses intent. The path still needs physical evidence. Length, skew and reference coverage do not establish impedance or signal integrity.

## Review the impact of a revision

Use [compare_revisions.py](../../examples/compare_revisions.py) for saved projects with the same single Board and PCB identities. The two optional receipts must each match their own project. Inspect `changes`, `rules` and `unresolved` before deciding how far to extend a recheck.

```sh
python examples/compare_revisions.py "$BEFORE" "$AFTER" --impact --variants "$OLD_PLAN" "$NEW_PLAN"
```

```python
from coppertoys import inspection

delta = before.compare_revision(after, native_checks=(old_check, new_check))
impact = inspection.change_impact(
    delta, requirements=old_bindings, placement=old_decision,
    delivery=(old_summary, new_summary), variants=(old_plan, new_plan),
    profiles=(old_design, new_design), processes=(old_process, new_process),
)
```

Pass a single historical requirement binding, placement review or [delivery summary](application-check.md#summarize-delivery-evidence), or pass a before and after pair. Profiles are DESIGN.md paths or loaded profiles. Plans and processes accept JSON paths or mappings. Omit unrelated inputs. A missing member of an explicit pair stays unresolved. A changed fit can affect assembly, access and a selected path without any board edit. A neighboring return plane change can justify a broader review even when no endpoints changed. Read each reason in `impacts` and the combined `recheck` list. The comparison never modifies the design, transfers an approval or runs those checks.
