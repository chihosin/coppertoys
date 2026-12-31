# Confirm layout rules before placing components

Resolve open constraints that affect a new or materially changed layout. Existing rules, project evidence and decisions can be sufficient. The commands below are optional ways to compare and record them.

Respect explicit decisions for this board, including delegated choices. Use a selected profile or authorized personal rules first. Offer a proposal for the gaps. A user may accept, adjust, provide settings or delegate a choice. Bundle unresolved tradeoffs into one short question in the user's language. Do not require the user to edit JSON, copy IDs or select an algorithm. Revisit only affected decisions when inputs change.

## Prepare the proposal

Keep profiles and private scratch files outside every EPRJ3 folder. With a closed single-board project and the [desktop safeguards](../SKILL.md#verify-on-a-copy), compare against Pro. Without the client, omit `--native` and `--work-dir` and report missing readback. The saved layer count alone cannot establish effective rules.

```sh
ctc profile plan --path "$TARGET" --native --work-dir "$WORK" --out "$DRAFT" --json
```

Use `--profile "$PROFILE"` for a selected DESIGN.md. Otherwise the planner reads `<manifest-stem>.design/DESIGN.md` beside the project directory, then DESIGN.md in that workspace. It fills unspecified scopes from the starter. Use `--layers 2|4` and `--priority compact|debug` for open choices. A personal export belongs in `profile diff` or the rules-only workflow below. Never silently replace an invalid profile or use a donor's board geometry. An editable draft can be revised in its own directory. Re-run planning with the edited profile before recording a decision.

- Explain the proposed process, thickness, layer roles and copper weights. The compact JLC FR-4 starter favors coupon-compatible options. Check [current process limits](https://www.jlc.com/portal/vtechnology.html) and [order terms](https://www.jlc.com/portal/server_guide_65083.html). A price, coupon qualification, vendor stack ID and controlled impedance service all need independent evidence.
- A blank board with apparent RF nets can benefit from four layers and a continuous reference. Compare two layers for cost. Confirm the actual stack and dielectric dimensions before dimensioning RF or USB. Names are hints. Check the chip and circuit, connector, antenna, matching, switching node and return paths. Put confirmed exceptions in `pcb.json` under `specialNets`. Never apply the ordinary width to every net.
- The starter prefers compact placement and power copper where appropriate. Set `layoutPreferences.assemblySides` and `passivePackages` only for a project that needs them. Keep high-current loops short, constrain switch-node copper and verify current capacity, thermals and return paths. More probe access can take priority. These preferences allow other solutions with suitable evidence.
- Show the consequential Pro differences, including any current minimum that would reject the proposal. Preserve retained clearances, net, pair and region assignments. Leave unresolved coverage visible. While awaiting a decision, continue work independent of the unresolved choices.

The editable DESIGN.md includes a snapshot of differences, net hints and unresolved checks. Keep any user guidance outside its generated review markers. `profile lint` validates declarations only. In the planning report, `conflicts` prevent accepting inconsistent targets. `nativeConflicts` identify values Pro would reject today. A successful proposal can contain these. For example, the 18/12 mil starter may require changing a higher native minimum. Keep the proposed size visible, explain the change and offer a compatible alternative if needed. A missing outline needs agreed dimensions and mechanical anchors before placement. The private JSON report records the temporary copy, verified digest, session and close status under `nativeEvidence`. Keep those details outside shared profiles.

Confirm net names against connectivity. For example, the following optional `specialNets` entries in pcb.json describe an RF feed, two members of a USB pair and a crystal connection. The 90 ohm target applies to the pair. Verify actual pairing, stack and tolerances separately.

```json
{
  "specialNets": {
    "RF_ANT": {"kind": "rf", "impedanceOhm": 50},
    "USB_P": {"kind": "differential", "impedanceOhm": 90},
    "USB_N": {"kind": "differential", "impedanceOhm": 90},
    "XTAL_IN": {"kind": "crystal"}
  }
}
```

## Record and verify

To save a rule decision the user made or delegated, use the same readback mode and current review ID. A separate receipt is optional.

```sh
ctc profile plan --path "$TARGET" --profile "$DRAFT/DESIGN.md" --native --work-dir "$WORK" --approve "$REVIEW_ID" --out "$DECIDED" --json
```

The new directory contains DESIGN.md and linked files. Reuse the profile on subsequent reviews. A recorded decision covers design intent only. It grants no editing permission and does not change Pro. With separate permission, transfer supported defaults to a fresh copy using the reviewed import below. Reopen it and verify defaults, scoped rules and physical stack before relying on them. Run affected placement, escape, copper and return-path checks again after changes. For findings and ranking use [measured candidates](design-profiles.md#review-sheets-or-measured-alternatives).

## Review placement before routing

For a new or materially changed [placement](placement.md) outside existing acceptance or delegation, [show the unrouted candidate and resolve the placement decision](placement-review.md) before routing. Rule confirmation covers the rules only. An explicit hold includes trial routes, vias and pours.

### Record the reviewed positions

Use `ctc profile placement` or `profiles.review_placement` to compare the candidate with the selected editable profile, including older profiles without `placementReview`. This is an offline review. It never opens Pro or creates an EPRJ3 copy. Keep the preview, facts, placement ID and actual user decision together outside the project. The agent handles file names and IDs.

From the project script supply the same `target` as the rule plan, the ordered board outline in mm and **all** fitted references. Use a consistent top-view frame, X right, Y down. Each pose is `[anchorXmm, anchorYmm, counterclockwiseDegrees, "top" or "bottom"]`. Cross-check against the design and preview. This comparison cannot establish part coverage, native synchronization, fit or routability by itself.

```python
from coppertoys import profiles

facts = {
    "target": plan["target"],
    "outlineMm": [[0, 0], [24, 0], [24, 16], [0, 16]],
    "parts": {"J1": [12, 2, 180, "top"], "SW1": [6, 12, 0, "top"], "R1": [8, 7, 90, "bottom"]},
    "adjustableMm": {"R1": 0.2},
}
review = profiles.review_placement(manifest, facts, profile=profile)
```

`placementReview.fixedRefs` in pcb.json lists required anchors. Propose optional per-reference `adjustableMm` radii only for suitable parts and show those allowances in the review. Unlisted positions stay fixed. Never relax a project lock or assume every passive is movable. Check cumulative displacement from the approved position. The example is synthetic.

```sh
ctc profile placement --path "$TARGET" --profile "$PROFILE" --facts "$PLACEMENT" --json
```

Exit 4 with `pending` means the profile has no matching placement record. Check for applicable acceptance or delegation before asking again. To record acceptance of this candidate, use its `review_id` in a new private profile directory.

```sh
ctc profile placement --path "$TARGET" --profile "$PROFILE" --facts "$PLACEMENT" --approve "$PLACEMENT_ID" --out "$REVIEWED" --json
```

Use `--delegate` in place of `--approve` only when the user explicitly delegated this choice. The result distinguishes `delegated` from `confirmed`. Compare subsequent placements against `$REVIEWED/DESIGN.md` with the original project baseline and current candidate facts. Check `requiresPlacementReview` and `issues`. A stale project needs fresh facts. Keep the original reviewed baseline for permitted adjustments. Never automatically accept a new ID. The record grants no edit or manufacturing permission.

## Explain a difference

For a proposed default, `ctc profile plan --explain` or `profiles.plan_pcb(..., explain=True)` adds a `comparison` of targets, sources, readback and limits. A partial readback can establish a width while leaving mixed clearance values unresolved. A confirmed target can still conflict with the editor.

For submitted measurements, `ctc profile check "$PROFILE" --scope pcb --path "$TARGET" --facts "$FACTS" --explain` or `profiles.check_intent(..., explain=True)` adds a comparison per candidate. Follow a row's route and rule context to the net, layer, peer and regions. Separate hard limits from preferences. Keep missing context visible. Verify submitted measurements and assertions against the board before relying on them.

## Check a selected fabrication process

Use an editable Design Profile and a matching saved project and native check. Pass the same process and assembly plan mappings to both calls. See [production checks](production.md) for the export and variant.

```python
from coppertoys import inspection, profiles

agreement = profiles.compare_process(
    profile_path, manifest, check=check, process=process, variant=parts,
)
for row in agreement["failed"] + agreement["unresolved"]:
    print(row["check"], row["layer"], row.get("net"), row["reason"])

dfm = inspection.inspect_process(manifest, check, films, profile=process, variant=parts)
```

The first call works offline without films. Compare `desired`, `saved`, `native` and `supplier` in each row's units. Follow `evidence` for the process revision, source, input hashes and fit decisions. A service preference such as `coupon-preferred` leaves the selected service unresolved. Read `copperOz` by physical layer position. The `copperMm` rows preserve actual thickness readings. Converting nominal weights requires supplier evidence.

For example, a `gap` limit with `"pair": ["track", "via"]` and `"relation": "different"` compares the different-net clearance on the requested layer. A stricter minimum is compatible. Review missing rules, uncertain mappings and thresholds within the stated uncertainty. Keep object exceptions separate from the board rules. Only the second call measures exported artwork. Neither check grants fabrication approval.

## Confirmation checklist

| Topic | Include in the decision |
| --- | --- |
| Process | Layer count and roles, thickness, copper weight, process limits, board and drill clearances, fixed areas and assembly constraints |
| Signal escape | Ordinary track minimum and preferred width, applicable gaps, via minimum and preferred outer/drill diameters and radial annulus. Keep component holes separate |
| Copper | Different-net clearance, single-layer and plated through-hole pad connection, thermal gap and spoke width separately. Check ordinary stitching vias independently |
| Exceptions | Actual net and layer overrides, RF impedance and reference, differential width and gap, power trunk or pour width, return paths, via arrays and explicit pad overrides |

## Reuse ordinary defaults with the Python SDK

Install the design extra and use a local single-board Pro 4.1 folder project. Keep the personal JSON file outside every project. Each field comes from the selected defaults. For a rules-only export, run the following with a user-authorized source and a fresh profile path.

```python
import json
from pathlib import Path
from coppertoys import Client, Project
from coppertoys.eprj3 import decode
from coppertoys.layout_rules import LayoutRules, review_layout_rules

def export_defaults(client, source, path):
    project = Project.read(source)
    if Path(path).resolve().is_relative_to(project.manifest.parent):
        raise ValueError("Choose a profile outside the project")
    review = review_layout_rules(client, project)
    with Path(path).open("x", encoding="utf-8") as stream:
        print(json.dumps(review["current"], indent=2), file=stream)
    return review
```

Use the target manifest and the selected file for preview. With no file, omit the profile argument to inspect project defaults. Keep the review ID with the decision. The agent handles this ID. It binds the preview to the inputs and cannot establish user intent.

```python
client = Client()
project = Project.read(manifest)
from coppertoys.profiles import read_defaults

profile = LayoutRules(**read_defaults(decode(Path(profile_path).read_bytes())))
review = review_layout_rules(client, project, profile)
print(review["changes"], review["via_ring_mil"], review["net_overrides"])
print(review["stackup"], review["limits_mil"], review["retained_clearances_mil"])
```

Only after confirmation, use the reviewed inputs and a new output directory. Load the verified manifest before generating poses. For an ordinary signal channel with uniform side and inter-track clearances, use the width including both margins. Supply a project-specific centerline in mm and merge the resulting area with other reservations by layer.

```python
result = review_layout_rules(client, project, profile, destination=output,
                             approved=review["review_id"])
baseline = Project.read(result["manifest"])
if baseline.digest != result["verified_sha256"]:
    raise ValueError("Changed layout baseline")
verified = LayoutRules(**result["proposed"])
reserved = {layer: centerline.buffer(verified.signal_channel_mm(count) / 2)}
```

Pass `reserved` to [placement planning](placement.md). Resolve affected nets, vias, holes and individual spacing pairs against the actual board. Estimate escape, return and power space from geometry during placement. Verify the paths on authorized routes. Keep the usual [independent copper and DRC verification](native-design.md) for the routed project.

## Scope of the profile

- Pro can report each all-layer rule in mm or mil. `review_layout_rules` returns all profile lengths in mil. The electrical checks return lengths in mm. Use each value as returned and flag unknown units for review.
- The JSON object contains the fields of `LayoutRules`. Via values are diameters. `DIRECT` gives a solid connection and `DIVERGENCE` selects thermal relief. Gap and spoke values remain stored when direct connection is active.
- Track clearance covers track against track, SMD pad, through-hole pad and via. Pour clearance covers copper/plane zone against those objects and other zones. Thermal relief applies to same-net pads separately.
- Import targets an unrouted project. It retains the target's maxima, layer stack, remaining spacing cells, individual pad settings, plane rules, thermal angles and net selectors. Review special nets separately. The personal file contains ordinary defaults only.
- When reading defaults without a profile, `copper_rule_layers` lists the original layer IDs for repeated copper settings. SMD rows must cover both faces. Explicit through-hole and track rows must cover every active copper layer. All rows within each group must agree, including any declared but disabled layers. A single key `1` is Pro's all-layer form. A conflict or a gap in coverage blocks the preview. Preserve the source rows and investigate the reported group and layer IDs.
- Import still requires all-layer defaults. Mixed clearances within a profile field, net classes, regions and pair selectors require separate review. Keep the original values when a profile cannot represent them. A successful import checks rule readback only. Verify manufacturability independently.

Compare pinned saved revisions with `before.compare_rules(after, baseline=approved_digest, final=current_digest)`. Check effective values, membership, unresolved selectors and raw definition edits. Each approval binds the exact change, scope and digests with a reason. A new digest requires a new review.

Pass `region_sets` for known overlapping regions and `native_checks=(old_check, new_check)` to compare saved per-net spacing, track and via assignments with the native tables. Missing or conflicting assignments remain unresolved even after approval.

## PCB review preferences

To include authored route geometry, set `routingPreferences.style` to `orthogonal-45` or `rounded-45-90`. Use `netStyles` inside that object for exact net names. Set both members of a declared pair consistently. Supply `minimumRadiusMm` only for a known design limit. See [route evidence](quality.md#inspect-a-candidate-or-a-delivered-board).

Project `pcb.json` can override starter `routingPreferences` booleans for `preferCenteredPadEntry`, `avoidUnnecessaryBends`, `avoidAcuteCopperCorners` and `reviewCoveredTracks`. These select advisories while preserving measurements. For a scoped review, a linked `pcb.json` with `format: easyeda.pcb-intent.v1` and these preferences is sufficient. Comparing layout intent still needs signal widths or linked rules. `silkscreen.editableText` defaults to true for board labels. Artwork may include vector logos. [Review](quality.md#inspect-a-candidate-or-a-delivered-board) the actual result against the expected labels and the intended circuit.
