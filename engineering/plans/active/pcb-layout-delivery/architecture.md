# Architecture and interface decisions

The owner approved this design against `e218888`. Examples here illustrate the design. See the [inspection recipes](../../../../docs/sdk/pcb-inspection.md), [application check](../../../../docs/sdk/application-check.md) and [acceptance record](verification.md#acceptance-record) for implemented signatures, verified scopes and remaining controls. Project scripts choose endpoints, copper strategies, tolerances, weights and exception reasons.

## Existing owners

Paths in the first column start at the [Python SDK](../../../../src/py/coppertoys). The [architecture guide](../../../../ARCHITECTURE.md) defines the package boundary. The SDK has no Cruncher dependency.

| Existing owner | Keep | Missing connection |
| --- | --- | --- |
| [inspection](../../../../src/py/coppertoys/inspection.py), [delivery](../../../../src/py/coppertoys/delivery.py), [artwork](../../../../src/py/coppertoys/artwork.py) | Bound native checks, project readback, drilled connectivity, actual Gerber geometry, drill matching, strict mask and paste checks | Carry validated inner members through strict review and packaging. Explain what each result covers. |
| [FabView](../../../../src/py/coppertoys/fab/__init__.py), [typeface](../../../../src/py/coppertoys/fab/typeface.py), [quality](../../../../src/py/coppertoys/quality.py) | Physical glyph targets, absolute glyph overlap, board text inventory and film conflicts | Allow a scoped check of printed text even if strict review stops elsewhere. |
| [profiles](../../../../src/py/coppertoys/profiles), [dfm](../../../../src/py/coppertoys/dfm.py), [assembly](../../../../src/py/coppertoys/assembly.py) | Existing targets, profile lookup, rule readback, process inspection, population, assembly tables and part orientation | Identify the exact process and variant to which an observation applies. |
| [layout rules](../../../../src/py/coppertoys/layout_rules.py), [planning](../../../../src/py/coppertoys/planning), [geometry](../../../../src/py/coppertoys/geometry.py) | Width budgets, obstacle index, keepouts, placement search, reservations and candidate comparison | Locate remaining contiguous space on an unrouted candidate. |
| [schematic graph](../../../../src/py/coppertoys/schematic_graph.py), [measurements](../../../../src/py/coppertoys/measurements.py), [route checks](../../../../src/py/coppertoys/_routes.py) | Instance-aware connectivity, path metrics, reference coverage, bypass and EMC checks | Connect a sourced requirement to an unambiguous physical measurement. |
| [equivalence](../../../../src/py/coppertoys/profiles/equivalence.py), [candidate](../../../../src/py/coppertoys/candidate.py), [PCB rules](../../../../src/py/coppertoys/pcb_rules.py) | Strict invariants, saved PCB comparison and rule deltas | Explain intentional changes and their impact without relaxing any writer. |
| [Cruncher production](../../../../packages/coppertoys_cruncher/src/py/coppertoys_cruncher/production.py) | Freeze inputs, apply variant, publish a new directory and recompute it for verification | Opt into the same supported four-layer result and expose exactly what was exported. |

[PCB inspection](../pcb-inspection/acceptance.md#remaining-gates) already covers geometry, DFM, DFT and assembly checks. Its supplier, physical and operator gates remain open where recorded. [Design Profile v2](../design-profile-v2/ACCEPTANCE.md) owns the existing profile formats and native write qualifications. [Phases 7 to 9](../pcb-review-evidence/acceptance.md) own review summaries, rule explanations and native diagnostics. These plans retain their statuses. No phase here closes their outstanding gates by inference.

## Interface choices

| Alternative | Invocation and output | Compatibility and context cost | Implementation and maintenance |
| --- | --- | --- | --- |
| One verdict on every invocation | `pcb.review()` returns one additional `ready` flag | Short, but changes defaults and collapses unchecked topics into a verdict | Requires a universal release policy. A small inspection would acquire unrelated dependencies. Reject. |
| One complete workflow | `design.verify_all(profile, process, variant, ...)` returns all measurements | Large payload and unwanted work for a local edit. Requires inputs that some boards lack. | Duplicates native, process and placement orchestration. Reject. |
| Scoped calls and an optional projection | `inspection.summarize_delivery(..., required=...)` points to selected evidence | Existing calls retain their defaults. One short example per requested family by default. Full reports remain available. | Reuse owners. Add identity checks and an explicit mapping for each supported report. Recommended. |

A disposable probe on one archived four-layer job compared these representations. The first retained clean native DRC, matching connections and no missing labels. Only the detailed reports and a projection of those same results retained the strict refusal, a top legend conflict location and the unverified reading side together. The probe resolved the projection's pointers. It did not run a new native session or measure model success. See [baseline evidence](verification.md#planning-evidence).

## Evidence and compatibility

- **Identity.** Preserve each owner's key names. Compare the exact project directory digest, Board and PCB identifiers, native check digest, film receipt digest and consumed file hashes as applicable. Derive missing identities only from a verified parent. Keep process revision and hash, profile digest, assembly variant, selected sections, font hash and measurement settings with the result that uses them. Candidate measurements also bind the submitted outline and complete poses. A matching filename or revision label is insufficient.
- **Input form.** Use the existing loaders, `profiles.references.Inputs`, `Profile.verify()`, `read_check` and `verify_bundle`. Freeze caller mappings before use. The application check hashes variant file bytes while process inspection hashes a decoded mapping. Verify raw bytes against the file identity and compare like canonical mappings separately. Never compare unrelated digest conventions directly. Recheck inputs after reads. Reject mismatched identities and changed files before yielding a combined result.
- **Trust.** A projection summarizes supplied reports. It cannot establish their authenticity or authorize export. A missing expected input leaves that request incomplete. Malformed or cross-revision evidence is an error. An unbound report remains contextual. A verified native failure stays visible alongside unavailable process data. No optional evidence may replace a failed required check.
- **Results.** New measurement rows reuse [assessment](../../../../src/py/coppertoys/_assessment.py). Retain `failed`, `unresolved`, `advisory`, `excluded`, `evaluated` and evidence. Preserve a producer's original status, including `warnings` and `review`. Keep unrequested work outside the requested set. For the projection, use the existing precedence of failed, incomplete, review and measured. An explicit exclusion with no remaining measured scope yields incomplete. Require an explicit reason and scope for an exclusion. A fully excluded request has no measurement. Compute completeness by requested subject and check, never by comparing total row counts. Several witnesses can describe one request.
- **Compatibility.** No new document format, serialized approval, receipt or background service. Keep default CLI output, exit codes, seed files, review IDs and decision hashes. Optional arguments must leave no new false-valued keys in default `application-check/1` requests. The new Python views are read-only and carry no authority. If implementation requires a shared protocol change, stop that unit for a versioned design starting in [TypeSpec](../../../../src/tsp/main.tsp). Regenerate readers and contracts together. Do not edit generated files by hand.

## Phase 10. Manufacturing evidence

### Four-layer scope

SDK and inspection calls preserve two-layer defaults.

```python
result, members = delivery.checked_artwork(
    project, check, films, dnp=(), mechanical=(), variant=parts,
    allow_four_layer=True,
)
report = inspection.inspect_design(
    manifest, check, films, artwork=True, allow_four_layer=True,
    variant=plan_path, saved=repour_path,
)
```

Only enable the extension for a verified four-layer physical order, supported positive signal-layer images and proven through spans. Validate enabled IDs, physical order, native stack, plotted order and archive headers together. Require a unique mapping even when inner IDs are nonconsecutive. Reject missing or ambiguous order, unsupported plane representations, unresolved spans, conflicting polarities, unknown production members and duplicate names. Keep legacy read-only diagnostics available.

Use [Stackup.read](../../../../src/py/coppertoys/stackup.py), [artwork_layers](../../../../src/py/coppertoys/fab/films.py), `inner_copper` and [native film parsing](../../../../src/py/coppertoys/native_films.py). Share the ordinal-to-member mapping between parsing and selection. In the current strict path `specs[layer.extension]` only knows outer films and the outline. Removing the layer guard alone leaves inner extensions unmapped.

Compare each registered pre-drill image in both directions using existing tolerances. Preserve unused inner land semantics. Verify through operations, slot endpoints and the drilled connectivity checks separately. Keep both masks, stencil exclusions, silk conflicts, outline and native check requirements. Extract the exact validated bytes once for the returned members. No synthesized or corrected manufacturing image can stand in for the export.

### Printed text and process scope

Independent views use the same verified film bundle.

```python
legend = inspection.inspect_legend(
    manifest, check, films, labels=expected,
    silk_font=face, minimum_silk_iou=agreed_limit,
)
agreement = profiles.compare_process(
    profile_path, manifest, check=check, process=process, variant=parts,
)
dfm = inspection.inspect_process(
    manifest, check, films, profile=process, variant=parts,
)
```

- `expected` uses the existing independent layer, text and multiplicity list. Preserve object IDs and anchors for the observed strings. Keep inventory coverage, glyph geometry and physical readability separate. Missing label expectations permit inspecting observed text only. `silk_paths` already constructs a physical target independently of the mirror bit. `silk_match` measures absolute board-space overlap. Reuse both. A low score establishes a mismatch. Only identify a likely mirror when a separately compared reflection distinguishes it. Ambiguous, symmetric, unsupported or obscured targets cannot prove direction. Real font identity matters. Never infer readability from an editor preview, a boolean or component orientation.
- Compare the existing stack target, effective rule evidence and the selected process where units, object scope, layer and meaning match. Examples include copper weight by physical position and an explicitly scoped minimum spacing. Show desired, saved, native and supplier values separately with provenance. An absent field, incompatible service name or uncertain mapping stays unresolved. A comparable contradiction fails agreement. Keep nominal copper weight in ounces distinct from physical thickness in the native stack. Compare them only with a documented process conversion. A stricter compatible target remains valid. Do not coerce a preference into an order option.
- `profiles.pcb.process_review` screens a limited starter envelope. `dfm.inspect_layers` consumes selected limits and real geometry. Preserve both purposes. A user may run DFM without a Design Profile. Keep process source, uncertainty, exceptions and incomplete coverage visible. Store the same mapped variant identity on both sides of the agreement check. A missing rule cannot generate a compliant result. Preserve existing SMT, manual and DNP decisions. Do not infer installation methods from an SMD flag. Keep BOM, CPL, paste and fitted-part orientation evidence distinct. Mixed installation and unverified offsets remain review items.

### Optional delivery view

The read-only call and abbreviated result follow. The caller supplies the original variant file when comparing its byte hash with a mapped variant. No data in this example is a threshold or an approval.

```python
brief = inspection.summarize_delivery(
    report, required=("artwork", "legend", "process", "assembly"),
    legend=legend, agreement=agreement, process=dfm,
    variant=plan_path, examples_per_check=1,
)
```

```json
{
  "failed": [{"check":"artwork","source":"application","pointer":"/film_conflicts/top/silk_mask_hits/0"}],
  "unresolved": [{"check":"legend","reason":"unverified font"}],
  "advisory": [{"check":"assembly","reason":"manual paste needs review"}],
  "excluded": [],
  "approval": null
}
```

Define a closed set of supported request names. Map `artwork` to strict member evidence, `legend` to printed and expected coverage, `process` to the selected limits plus requested agreement, and `assembly` to available variant evidence. Distinguish native checks, saved and independently reopened evidence. Never infer an independent reopen from a native receipt alone. Reject unknown requests. Retain counts, source identity, required scope, missing reasons and resolvable pointers even when samples are limited. If a parent result lacks film identity after an early failure, show the failure and withhold combined film claims until binding is established. No second geometry pass.

Cruncher reserves `ctc export --allow-four-layer`. Export and verification both refuse the option until a supported B4 passes independent checks. After qualification, use the existing export arguments. Use the same options and external files for `--verify`. Forward an optional paired `--silk-font` and `--minimum-silk-iou` to strict review. For the new four-layer mode require the pair when board strings exist. Reject unsupported legend objects under existing strict rules. Keep the same production manifest and hash only the actual members as today. The existing manifest does not attest the user's selected font, process or tolerances. Retain those inputs and the matching evidence outside the package. Verification with a different threshold can reproduce identical package bytes. Treat that as a new check under different inputs. Never consume a summary as permission. Preserve `manufacturing.export_package` as the separate route-job workflow.

## Phase 11. Unrouted placement

A placement search can optimize pad distances and still block an escape. A routing trial would require an accepted or delegated placement. Instead, offer an optional geometric measurement on sections the designer selects. This also works when comparing candidates outside the editor.

```python
sections = planning.measure_channels(
    design, sections=[{"id": "east", "layer": 1, "cut_mm": [(2, 1), (2, 3)],
                       "nets": ["A", "B"], "kind": "ordinary"}],
    rules=rules, reserved=reservations,
)
```

Illustrative row with a 0.15 mm width, 0.15 mm clearance and two ordinary traces.

```json
{"section":"east","layer":1,"required_mm":0.75,"largest_mm":0.64,
 "margin_mm":-0.11,"limits":["U2.3","R6.1"],"status":"failed"}
```

Measure a straight section in board mm inside the outline. Keep intervals separate across holes and obstacles. Report limiting objects, witness coordinates, clearance source and any omitted constraints. `largest_mm` in the uniform case is the usable raw opening before track clearances. Apply clearance exactly once. Reuse `LayoutRules.signal_channel_mm(count)` for this case. For a pair, include both widths, the edge gap and the two applicable outer clearances. Preserve layer, net, peer and region context. If a common rule cannot describe the cut, split by applicable boundaries or report it unresolved. Edge setbacks and reserved space must have explicit semantics.

Reuse the feature index, planning keepouts and reservation shapes. Preserve the distinction between forbidden tracks, blocked via envelopes and mechanical obstacles. Dynamic copper, bends, transition returns and later competing escapes require separate evidence. A failed hard minimum concerns the specified demand on this cut only. Include other eligible exits in the presentation when the design leaves their choice open. Preferred widths produce advisories. A clear cut proves no complete path.

For multiple candidates, use the existing `quality.compare_candidates` on equal demand sets and comparable metrics. Compare fixed interfaces, return and power reservations, assembly access and fitted envelopes alongside the limiting cuts. A shared opening cannot satisfy multiple simultaneous demands independently. If simultaneous feasibility cannot be shown, mark the shared resource unresolved. Keep probe and programming claims conditional on their own inputs. Preserve the `review_placement` baseline and adjustment radii. Generate no trial traces, vias or pours while a new placement awaits a decision.

## Phase 12. Circuit intent

Three possible owners for circuit requirements have different costs.

| Choice | Example | Consequence |
| --- | --- | --- |
| Infer roles from net names | Treat every capacitor on a rail as decoupling | Low effort but incorrect for mixed bulk, filter and local roles. Permit hints only. |
| Extend every profile | Require per-pin paths inside `pcb.json` | Couples reusable rules to part names, variant changes and review hashes. Defer. |
| Resolve explicit requests against the project | Supply named endpoints, roles, sources and limits in Python | Recommended. Project scripts own decisions. The SDK validates identities, records gaps and measures supported quantities. |

Reuse `DESIGN.md` selection and existing linked `pcb.json`, `rules.json` and `stackup.json`. Preserve `specialNets`, `requiresProjectRules`, routing preferences, reading side, stack roles and native selectors. These describe different levels of intent. A target impedance, a saved width and a boolean under `verified` are distinct from a measured path. Keep `profiles.check_intent(..., explain=True)` and its candidate rankings unchanged.

Python inputs are local to a design. A selector can use an unambiguous convenience name or explicit instance, component and pad identity. The example assumes unique names and a fitted device.

```python
requests = [{
    "id": "local-supply", "kind": "bypass",
    "roles": {"load": "U2.4", "supply": "C8.1", "return": "C8.2"},
    "limit": {"metric": "supply_length_mm", "maximum": 2.0},
    "source": "project drawing rev B, note 4", "strength": "required",
}]
bound = profiles.resolve_requirements(
    manifest, requests, profile=profile_path, variant=parts,
)
observations = quality.measure_requirements(project, bound, evidence=proof)
```

- Resolve each path through the schematic instance and its physical pad mapping. Check population and optional links. Retain occurrence, pad ID, selected scope, source, revision and units. Bind input hashes at resolution and check them again at measurement. Distinguish a preference from a hard limit. Report multiple plausible mappings, conflicting limits and missing operating conditions instead of choosing a convenient match.
- Start with a local bypass path, an ordered point-to-point path and a declared differential pair. Reuse `bypass_paths`, `path_details`, `route_profile`, `matched_lengths`, `pair_geometry` and reference checks under their actual preconditions. Respect branch ambiguity, connected stubs, via depth, gaps in fill and shared pads. For switch-state and RF requests, support explicit segments only. Keep unmeasured loops, impedance, voltage drop, tuning, EMI, temperature and firmware behavior open.
- Report metric, value, units, endpoints, actual objects, evidence source and applicability for each supported result. For example, a measured 1.7 mm supply path meets a 2.0 mm maximum. A missing return reference stays unresolved alongside it. Never set the existing caller's `verified` flags. A project can use the measurements to supply its own candidate facts. No second scoring system.

## Phase 13. Engineering changes

Compare saved revisions. Both inputs are read-only. A matching project directory digest is required for evidence **within** each revision. Different revisions are expected to have different digests.

```python
delta = before_design.compare_revision(after_design, native_checks=(old, new))
impact = inspection.change_impact(
    delta, requirements=bound, placement=decision, delivery=previous_scope,
    variants=(old_parts, new_parts), profiles=(old_profile, new_profile),
    processes=(old_process, new_process),
)
```

Compare saved, unmodified design snapshots. Reject a dirty candidate with a pointer to the existing preview comparison. Return a plain revision mapping. Derive impact from that mapping and optional evidence for each side. Keep historical requirements and prior delivery scope tied to the old revision. Report a missing dependency when a requested comparison lacks an input. No persistent journal is needed. Use `EasyEDADesign.diff` for sibling actions. Preserve `candidate.changes` refusals on edits to component sets, locked items and pad networks. Use the graph and identity extraction behind `compare_circuit` without weakening its equivalence requirements. Use `compare_rules` for pinned rule scopes. Do not convert a rejected edit into a valid change by catching its exception.

Record old and new identities, changed properties, graph endpoints, poses, copper, rules and unknown records. Match by stable board, sheet instance, component and local pin or pad identity. A reused reference alone cannot establish continuity. Require explicit correspondence for ambiguous renames. Reject unrelated projects. For unclassified edits widen the review scope and expose why. Caller-supplied variant or requirement changes matter even when the project digest stays fixed.

| Change | Revisit at minimum | Preserve |
| --- | --- | --- |
| Title or annotation only | Affected drawing and fresh revision evidence | Electrical equality only when separately established |
| Printed legend | Film, label inventory, opening clearance and final package | Geometric placement comparison if proven unchanged |
| Part population or supplier | BOM, placement, paste, fit, access and any switched path | Unchanged board geometry as historical context |
| Connector, footprint or pad mapping | Mating and mounting, placement scope, affected nets, escape, nearby copper and manufacturing files | Locks and original positions outside the approved scope |
| Return plane, rules or layer stack | Consumers of that reference, geometries, clearances and relevant process evidence | Unaffected intent and original source records |
| Unknown record or correspondence | Broader manual comparison with explicit unknowns | No implicit equivalence |

An example consequence for a changed layer under an unchanged pair follows.

```json
{"change":"reference_fill","objects":["zone-9"],"layer":15,
 "affected":["pair-2"],"recheck":["reference_coverage","inner_artwork"],
 "reason":"changed copper intersects the pair reference region"}
```

For each consequence retain the changed subject, dependency, affected scope, reason and required evidence. Cover neighboring nets, reference layers, copper refill, fitted variants and mechanical interfaces. Unsupported dependency discovery remains incomplete. A cleared local issue never silently clears an entire revision.

Use existing placement and rule approval checks to decide applicability. When a digest changes, old receipt-bound claims remain historical, including those outside the suggested work list. The impact result can prioritize engineering work. It cannot refresh a receipt, retarget an approval or waive final native and manufacturing checks. Automatic ECO execution, rerouting and writes to existing boards remain outside this plan.
