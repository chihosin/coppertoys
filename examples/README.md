# Runnable examples

[Installation](../docs/GettingStarted.md) · [Documentation](../docs/README.md)

| Example | What you need | Result |
| --- | --- | --- |
| [Orbit](../docs/Orbit.md) | Python SDK with the design extra | Draw a PCB and check its copper. Optionally export 3D and simulate heat |
| [New schematic](#start-a-styled-schematic) | SDK and Cruncher | Start with the default style or edit a local profile |
| [LED circuit](#check-the-led-circuit) | Base SDK | Check pin assignments before layout |
| [Review a saved project](#inspect-a-saved-project) | A saved project and Cruncher | Inspect references, nets and drawings |
| [Layout rules](#reuse-layout-rules-before-placement) | Project copies and Pro | Preview a rule transfer before placement |
| [Mounting holes](#pair-a-mounting-hole) | A PCB-only mounting hole and its pinless library part | Preview a matching schematic symbol |
| [Schematic to pad](#trace-schematic-terminals-to-board-pads) | A board with a linked schematic | Follow one named signal |

## Inspect selected circuits and decisions

Use the SDK with the design extra. Run these scripts from the repository root.

| Example | Inputs | Result |
| --- | --- | --- |
| [Module preview](schematic_blocks.py) | Built-in filter | SVG with functional groups and explicit terminals |
| [Circuit requirements](circuit_requirements.py) | Manifest and limits | Centerline and full-width coverage for selected paths |
| [Signal chains](signal_chains.py) | Manifest and [chain requests](../src/py/coppertoys/skills/coppertoys/references/signal-chains.md) | Per-section geometry and signed pair skew |
| [Power paths](power_paths.py) | Built-in load and shunt | Supply, return, sense and channel checks |
| [Independent review](independent_review.py) | [Saved project selections](../src/py/coppertoys/skills/coppertoys/references/independent-review.md) and a fresh output directory | Standalone HTML and a frozen packet. Use `--reconcile` with the packet and a returned JSON file |
| [Task review](task_review.py) | Saved project, drawing and Board UUID matching the selectors | Evidence and outstanding checks for one claim |

Run `python examples/schematic_blocks.py > modules.svg` and `python examples/power_paths.py` for the built-in cases. The schematic uses the [read-only terminal format](../src/py/coppertoys/skills/coppertoys/references/terminals.md). For a saved design, adapt the selectors in [task review](task_review.py) to the source drawing before measuring. Keep drawings, packets, and reviewer returns private.

## Start a styled schematic

Create the first project directly with the built-in style. To customize the next project, initialize the three schematic starter files and edit the colors in DESIGN.md or native sizes in easyeda/schematic.json. The second project picks up the local settings. Use the `profile` extra for this step.

```sh
WORKSPACE="$(mktemp -d)"
ctc project create --name First --dir "$WORKSPACE"
ctc profile init "$WORKSPACE"
ctc profile lint "$WORKSPACE/DESIGN.md"
ctc project create --name Second --dir "$WORKSPACE" --sheet-name Power --drawn-by "Example team" --document-number PWR-001
```

The example defaults to English. Its DESIGN.md links the [horizontal CopperToys mark](design-profile/brand.svg). Follow the [brand instructions](../docs/sdk/mac-project.md#brand-mark) to supply your own. Set `--language` at creation to match the user’s chosen language and supply titles and notes in that language. The starter reserves drawing credits without adding names. The [sample profile](design-profile/DESIGN.md) fills in fictional drawing, checking and approval credits to illustrate the complete footer. Edit the titleBlock values before using it outside the example.

Both projects are offline candidates. See [Python creation and SVG preview](../docs/sdk/mac-project.md#new-schematic-styles) and the [schematic and board example](design-profile/DESIGN.md). The starter excludes the example's synthetic PCB settings.

## Inspect a project in one headless task

Use a fresh local project copy. Pass the path to its manifest as the only argument. The task owns only the headless sessions it opens.

```python
import sys
from coppertoys import Client

with Client().task() as task:
    opened = task.open_project(sys.argv[1])
    print(task.inspect_project(opened["session"]))
```

The scope rechecks receipts and closes the remaining task sessions on exit. Use the same task client for all operations. A client outside this scope and the separate `project open` and `project close` commands retain their existing lifetimes. On Pro 4.1.140, [native checks and film exports](../docs/NativeDesign.md) request and verify their own `HALF_OFFLINE` sessions even when the global mode is `ONLINE`. Older clients with only a shared mode require a connected `HALF_OFFLINE` bridge.

On macOS, a cold start can use a private socket. Only a verified, idle server launched for that task is eligible for graceful shutdown. An existing server, a window, a foreign session or an inconclusive probe prevents shutdown. Other platforms retain the service. Pro has no atomic stop-if-idle command. Keep the private endpoint exclusive to the task.

## Check the LED circuit

Activate the Python environment at the project root per the [installation guide](../docs/GettingStarted.md#local-installation). The first command reads two local inputs without opening Pro.

```sh
python examples/check_led.py
```

The [circuit specification](led.json) uses device, symbol and footprint revision IDs and logical pins. An anchor locates each symbol. The [board constraints](led-board.json) use mils and define the outline, mounting holes, locked J1, keepouts, top ground pour and multilayer guard trace. The script matches references, supplier numbers and pin numbers. It expects three components, seven pins and three nets named VCC, GND and LED_A. Any mismatch fails the check. It performs no online component lookup or project edits.

Use `coppertoys lib inspect --session "$SESSION" --lcsc C1525` to read the official device. Each match includes `properties`, `model_3d` and `missing_source`. Inspect the original manufacturer, supplier, parameters and model transform before choosing a revision.

`circuit build` uses the native device and checks effective schematic and PCB properties again after reopening. `circuit check` also checks existing circuits. A `PROPERTY_CONFLICT` identifies the reference, stage, field and expected and observed values. For an intentional change, add `"property_overrides": {"Value": "22nF"}` to that component's specification. Both documents must already agree with the declared value. On a blank sheet, a conflicting override stops the build before placement. This option never edits the device. A missing source field provides no evidence for a binding. Check model availability separately in Pro.

## Inspect a saved project

To run the remaining examples on a saved single-board folder project, set MANIFEST to the manifest path. Choose a fresh output directory outside the project.

```sh
python examples/inspect_project.py "$MANIFEST"
bash examples/review.sh "$MANIFEST" "$OUT/review"
```

The first command prints the project summary. Append `--net` for an exact net name. For multiple boards, also supply `--board` and a UUID. The review package reads local files and produces drawings, clickable references and diagnostics. Existing directories are rejected. See [manufacturing notes](../docs/Fabrication.md) to compare copper, drills and production files.

## Verify a production package

Use a closed two-layer copy with [matching native evidence](../docs/Fabrication.md#pro-capture-and-verified-production-packages). Set `CHECK` to the check receipt, `FILMS` to the capture directory and `PLAN` to the full assembly plan named `pilot`. This example checks printed board text. Set `FONT` to its exact static monospaced TrueType file. The sample uses 0.85 for minimum IoU. Substitute your agreed overlap limit.

```sh
ctc export --path "$MANIFEST" --against "$CHECK" --films "$FILMS" \
  --plan "$PLAN" --variant pilot --out "$OUT/production" \
  --silk-font "$FONT" --minimum-silk-iou 0.85
ctc export --path "$MANIFEST" --against "$CHECK" --films "$FILMS" \
  --plan "$PLAN" --variant pilot --out "$OUT/production" \
  --silk-font "$FONT" --minimum-silk-iou 0.85 --verify
```

Omit both silk options if the board has no silkscreen strings. Compare `members` in `manifest.json` with the files in `gerber.zip`. Check manual parts separately because the machine placement table includes only SMT parts. For a [four-layer board](../docs/Stackup.md), use the SDK review. Four-layer packaging and verification remain disabled.

## Pair a mounting hole

Use the [mounting hole workflow](../docs/NativeDesign.md#pair-a-pcb-mounting-hole-with-the-schematic) to select the page and a free anchor. Set DIGEST and PAGE from the saved project index. This preview leaves the original project untouched.

```python
import os
from pathlib import Path

from coppertoys.mounting import pair_mounting_holes

preview = pair_mounting_holes(
    Path(os.environ["MANIFEST"]),
    expected_digest=os.environ["DIGEST"],
    sheet=os.environ["PAGE"],
    placements={"H1": (320, 580)},
)
print(preview["holes"])
```

To create a checked copy, pass the same arguments plus `destination=Path("paired")` and `client=Client()` from `coppertoys`. Review the returned status and native receipt before using the new manifest.

## Plan a PCB before placement

Use a closed single-board folder project and a fresh directory outside it. The [compact four-layer example](design-profile/variants/compact-pcb/DESIGN.md) shows editable targets with synthetic RF and USB exceptions. Single-side assembly, passive sizes and fixed references are specific to this example. The [board export example](design-profile/DESIGN.md) remains review-only.

```sh
ctc profile plan --path "$TARGET"
ctc profile plan --path "$TARGET" --explain --json
ctc profile plan --path "$TARGET" --profile examples/design-profile/variants/compact-pcb/DESIGN.md --out "$DRAFT" --json
ctc profile lint "$DRAFT/DESIGN.md"
```

Omit `--profile` to use project settings or generate a starter. Add `--explain` to see where each target came from and which limits are known. With route measurements, run `python examples/compare_layout_intent.py "$PROFILE" "$TARGET" "$FACTS" --explain` to compare each candidate with the rules for its nets, layers and regions.

Use `ctc profile init "$NEW_WORKSPACE" --pcb --layers 2 --priority debug` to seed both styles before creating a project. See [PCB decisions and evidence](../src/py/coppertoys/skills/coppertoys/references/layout-rules.md) for native review, confirmation and verification.

## Review placement before routing

The example profile requires J1 and SW1 as fixed anchors. Adapt those references to the board. Generate the [placement facts](../src/py/coppertoys/skills/coppertoys/references/layout-rules.md#record-the-reviewed-positions) from the same candidate as the clean placement preview.

```sh
ctc profile placement --path "$TARGET" --profile "$DRAFT/DESIGN.md" --facts "$PLACEMENT" --json
```

Exit 4 means there is no matching recorded placement decision. Reuse applicable approval or explicit delegation. If a new or changed placement still needs a decision, show the unrouted board and wait before routing. The rules review ID cannot approve the placement.

### Check a synthetic placement

In the [placement example](../src/py/coppertoys/skills/coppertoys/references/placement.md#local-placement-example), only E moves among A through F. Compare the full fitted set against the variant. If the proposed view shows E alone, correct the missing five references before requesting a decision.

Use the [socket check](../src/py/coppertoys/skills/coppertoys/references/placement-review.md#synthetic-connector-example) on `placed.design`. Both cases have 0.20 mm between the two courtyards.

| Plug span | Mark at A.1 | Findings |
| --- | --- | --- |
| 1.0 mm | P | No overlap with C in this projection. The mark matches the pin. |
| 1.4 mm | N | The plug overlaps C's courtyard by 0.08 mm². The mark disagrees with net P. |
| Unknown | P | Pin identity is correct. Insertion clearance remains unknown. |

The placement task ends with the unrouted review. For an authorized continuation, [resume the reviewed geometry](../src/py/coppertoys/skills/coppertoys/references/placement-review.md#resume-a-reviewed-placement) before using the [routing example](../src/py/coppertoys/skills/coppertoys/references/planning.md#runnable-recipe).

## Review design profiles

Use matching SDK and Cruncher wheels with the `profile` extra. From the repository root, try the [branded example profile](design-profile/DESIGN.md) without opening Pro.

```sh
ctc profile lint examples/design-profile/DESIGN.md
```

The [default layout](design-profile/easyeda/schematic-layout.json) uses an open two-column grid and a three-row footer. To try a different layout, copy the example to a fresh workspace. Replace only the copied easyeda/schematic-layout.json with the [left-logo variant](design-profile/variants/left-logo/schematic-layout.json). Keep the same link in DESIGN.md. Lint the copy and create a new project. The variant puts the logo on the left, uses two rows and five columns, reverses section heading and detail alignment and styles new wire labels. The software version stays in the saved title block. See [layout settings](../docs/sdk/mac-project.md#declarative-sheet-layout).

[Export a board](export_profile.py) to a new directory and [compare its defaults and stack](review_profile.py) with a second closed board. [Compare measured layouts](compare_layout_intent.py) using project measurements. The [redraw preflight](redraw_profile.py) requires an existing verified PCB receipt and explicit component and wire groups. It can produce detached previews only.

For a sheet review, write the report and the four SVGs per page to a new directory outside the project and profile. A detached review returns 4 because native fidelity remains unverified. Inspect dashed clipping markers and hover over the proposed labels to match them to the report.

```sh
ctc profile check examples/design-profile/DESIGN.md --scope schematic --path "$MANIFEST" --roles "$ROLES" --preview "$PREVIEW" --json
```

See [design profile operations](../src/py/coppertoys/skills/coppertoys/references/design-profiles.md) for role maps, measurement inputs, privacy, limitations and exit status. Keep private snapshots outside the profile.

## Reuse layout rules before placement

With the design extra installed and a matching local Pro client, [layout_rules.py](layout_rules.py) exports ordinary defaults from an authorized project, previews differences against an unrouted target, and applies the confirmed review to a fresh copy. Keep PROFILE outside project directories. Use a fresh file for export or skip export when a personal file is available.

```sh
python examples/layout_rules.py "$DONOR" --export "$PROFILE"
python examples/layout_rules.py "$MANIFEST" --profile "$PROFILE"
```

Run `python examples/layout_rules.py "$MANIFEST"` for a read-only preview. Pro can report individual rules in mm or mil. If the default copper rule repeats identical rows, check `copper_rule_layers` for the original layer IDs. Missing coverage or differing fields block the preview. Import still requires all-layer defaults. For a 5 mil minimum, 10 mil default and 6 mil clearance, check `current.track_min_mil`, `current.track_mil` and `current.track_clearance_mil` for 5, 10 and 6.

Review the proposed dimensions in mil, stackup, exceptions and [confirmation checklist](../src/py/coppertoys/skills/coppertoys/references/layout-rules.md) with the user. After approval, supply the preview's `review_id` as REVIEW_ID. Choose an unused directory with an existing parent.

```sh
python examples/layout_rules.py "$MANIFEST" --profile "$PROFILE" --approve "$REVIEW_ID" --out "$OUT"
```

Use the returned manifest and verified digest as the placement baseline. Import preserves the source. Rule verification is separate from fabrication checks and final DRC.

## Trace schematic terminals to board pads

Run `python examples/inspect_project.py "$MANIFEST" --connections RF_MAIN` to inspect the RF net. On an earlier revision of the Simcom A7680C Shield, it returns C13.1, R10.1 and U2.32. Instance paths distinguish reused sheets. Each terminal retains all physical pads. `local_id` distinguishes pads with identical numbers. Missing matches return `None`. Multiple matches raise `AmbiguousLookupError` with provenance in `sources`. The example exits with nonzero status for unknown nets.

```python
from coppertoys import EasyEDADesign

design = EasyEDADesign.from_file(manifest)
net = design.get_net("RF_MAIN")
for link in design.connections():
    if link.net is net:
        print(link.terminal.designator, link.terminal.pin, link.pcb_net_name)
        for pad in link.pads:
            print(pad.number, pad.local_id, pad.center, pad.shape.value)
```

`pad.center` uses board coordinates. `at_x` and `at_y` use footprint-local coordinates. Units are mm with Y down and positive angles counterclockwise in degrees. `pad.at_angle` gives board orientation with bottom mirroring already applied. Layer aliases include F.Cu, B.Cu and In1.Cu. `layer_ids` preserves native numbers and physical order. Common `shape.value` values include circle, rect, roundrect, oval and custom. Native noncircular ellipses retain ELLIPSE and both dimensions. Net numbers are local to the current board snapshot. Resolve them again by provenance and name across projects. `pcb_net_name` is None for logical terminals without board components. Unassigned board nets use an empty string. Trace collections match by net name. Verify copper connectivity separately.

Install `coppertoys[design]` for geometry queries. Use `pad.land(1)` and `pad.opening_on(1)` for nominal top copper and openings. `pad.opening` retains the legacy envelope. Two Gerber trials on Pro 4.1.128 showed noncircular ellipses rendered as circles using width as diameter, and corner diameters calculated as percentages of the shorter side. Use `film_land(1)` and `film_opening_on(1)` for artwork predictions on that version. Source geometry rejects nominal corner radii exceeding half the shorter side. Check final shapes against native artwork. `zone.native_contours` holds cached centerline contours. `filled_polygons` expands closed shapes using saved pour precision. See `fill_strokes` for stroke-only records. Saved caches can be stale.

## Review copper, slots and probe access

With the SDK design and films extras installed, run the [inspection recipe](pcb_inspection.py) from the repository root.

```sh
python -IB examples/pcb_inspection.py
python -IB examples/pcb_inspection.py --bundle "$MANIFEST" "$CHECK" "$FILMS" "$PROFILE" "$VARIANT"
```

The first run uses synthetic geometry. It reports a 0.05 mm slit, a via 0.50 mm away and a reachable exit 3.00 mm along a trace. For the second run supply the saved manifest, check JSON, native film directory, process JSON and named assembly option JSON. See [the SDK guide](../docs/sdk/pcb-inspection.md) for the input fields and decision boundaries. Keep all five inputs outside the checkout.

## Inspect a board during design

Run `python examples/review_board.py "$OUT/review"` with an unused path. The [read-only example](review_board.py) builds Orbit, checks three expected labels, records its saved routing and copper, and draws two same-scale SVGs. Orbit has no pours, so hiding them leaves the same conductors. See [review scope and limitations](../docs/sdk/pcb-inspection.md#review-a-board-during-design) for native evidence and project profiles.
