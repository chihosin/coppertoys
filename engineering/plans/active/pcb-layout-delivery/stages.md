# Implementation and acceptance checklists

The owner approved the [architecture](architecture.md) and [landing order](README.md#landing-order-and-dependencies). The [integrated results](verification.md#acceptance-record) distinguish regression coverage from live and owner review. A checked change or result records implementation within the stated limits. Use the [verification protocol](verification.md) for test groups, project definitions, performance baselines and required records. Each row below is an independent acceptance condition. A blocked live case stays open.

SDK paths are relative to [coppertoys](../../../../src/py/coppertoys). `F` denotes its [Skill references](../../../../src/py/coppertoys/skills/coppertoys/references). Example names refer to [examples](../../../../examples). The file lists below describe the planned boundaries. The integrated code keeps each new report beside its existing public module. The legend, delivery summary, process, channel, circuit, revision and impact implementations use focused modules. The [circuit example](../../../../examples/circuit_requirements.py) keeps measurements separate from candidate rankings. The [revision example](../../../../examples/compare_revisions.py) accepts the impact and variant options. Existing planning and ranking examples retain their behavior.

## Phase 10. Delivery integrity

### 10A. Four-layer artwork

- [x] **Base and files.** Branch from main. Limit SDK changes to `artwork.py`, `delivery.py`, `inspection.py`, `native_films.py`, `fab/films.py` and `stackup.py`. Update `docs/sdk/application-check.md`, `pcb_inspection.py` and F `production.md`.
- [x] **Change.** Extend strict review with the approved four-layer scope. Resolve the actual validated inner members and preserve all existing rejection conditions. Expose the option through `inspect_design` and its module CLI.
- [x] **Result.** A qualified stack returns per-layer comparisons and member hashes covering every copper layer. Any unresolved inner member prevents a strict result.
- [x] **Unit.** Run M and W. Include nonconsecutive IDs, swapped inner data with valid names, duplicate entries, wrong headers, missing and extra layers, unsupported planes, unused lands, unknown via spans, a slot mismatch and one positive two-layer control. Check failures without partial member hashes.
- [ ] **Live.** On B2 and B4 independently map every output to the native stack and separate CAM readback. Compare Gerber bytes and per-layer features. Change one inner feature in a controlled replay with valid test bindings. Require a localized rejection. Keep an unrelated failing job as a negative control.
- [ ] **Performance.** Compare with main's `delivery.review` on B4. Fail above one extra parse per inner member or any additional editor launch. Count actual parser calls including failed reads.
- [ ] **Owner.** Review the positive archive manifest and failure details before merge.

### 10B. Printed legends

- [x] **Base and files.** Branch from main. Edit `inspection.py`, `delivery.py`, `fab/__init__.py`, `fab/typeface.py`, `pcb_inspection.py`, `docs/sdk/pcb-inspection.md` and F `quality.md`.
- [x] **Change.** Share the existing physical target and glyph comparison between strict review and an independent, bound legend check. Keep inventory and printed coverage separate.
- [x] **Result.** Locate a mismatched string by side, ID and bounds. Identify missing expectations, unsupported glyphs and unverified directions. No automatic flips.
- [x] **Unit.** Run M and R. Exercise every saved anchor, both faces, rotation, asymmetric and symmetric strings, repeated text, missing fonts, mixed fonts, clipped ink, images, empty layers and an intentionally unsupported style.
- [ ] **Live.** On L compare the actual bottom film with a physically flipped independent view. Hold label text constant across good and reflected controls. Require a mismatch only on the reflected sample and no confident direction for the ambiguous one. Repeat while unrelated strict artwork review is blocked.
- [ ] **Performance.** Compare main's strict glyph loop on B2 and its isolated film reader on L. Fail above one silhouette comparison per target per tested orientation, one ink parse per requested face in the scoped call or any new native capture.
- [ ] **Owner.** Review aligned crops and configured acceptance limits before merge.

### 10C. Process agreement

- [x] **Base and files.** Branch from main. Edit `profiles/review.py`, `profiles/__init__.py`, `profiles/pcb.py`, `inspection.py`, `pcb_inspection.py`, F `layout-rules.md` and F `production.md`.
- [x] **Change.** Compare the selected process and assembly identity with existing targets and native readback. Reuse the DFM profile validator. Extract it within `dfm.py` only if needed to share validation.
- [x] **Result.** Identify compatible constraints, conflicts and missing correspondence by field, unit, layer and source. Keep process measurements separate.
- [x] **Unit.** Run M and P. Cover alternate vendors, preference versus service, copper order, mixed units, unknown plating, stricter design limits, exceptions, absent rules, changed variant, invalid source and stale checks. Compare default profile bytes and approval IDs.
- [ ] **Live.** On F4 compare an actual selected service with its documented revision, native layers and a fitted variant. Change the external selection only. Require a specific disagreement or unknown mapping. A synthetic process covers behavior only.
- [x] **Performance.** Against main's profile and process reads, count native captures and DFM calls. Fail above zero new captures or geometry inspections for agreement alone.
- [ ] **Owner.** Confirm which service and field comparisons have defensible meanings.

### 10D. Delivery coverage

- [x] **Base and files.** After 10A, 10B and 10C. Edit `inspection.py`, a private projection if needed, `_assessment.py` only for shared helpers, `pcb_inspection.py`, `docs/sdk/application-check.md` and F `production.md`.
- [x] **Change.** Project declared evidence coverage from existing results. Retain separate failures, gaps, exceptions and review items. Reuse the phase 7 pointer convention.
- [x] **Result.** A reader can distinguish a missing check, an unrequested check, a scoped exception and a measured failure on the same revision.
- [x] **Unit.** Run M, P and R. Test empty scopes, all excluded, multiple witnesses, omitted labels, partial reports, mismatched identities, equal summaries from different receipts, byte versus mapping digests, zero examples and unresolved pointers.
- [ ] **Live.** On B4 and F4 compare the short view against an independent inventory of the detailed results. Remove one report, then switch variants and substitute a receipt. Require an explicit gap for absence and rejection for a mismatch. Every retained example resolves.
- [x] **Performance.** Compare canonical bytes with the same full input reports on main. Fail if a default projection exceeds half the combined bytes on the dense fixture, loses any requested family or performs even one new geometry or native call.
- [ ] **Owner.** Review the scope vocabulary, missing evidence and example density.

### 10E. Manufacturing package

- [x] **Base and files.** After 10A and 10B. Keep 10D independent of publication. Edit Cruncher `production.py`, its `tests/test_production.py`, `docs/Fabrication.md`, `docs/Stackup.md`, `examples/README.md`, F `native-design.md` and F `production.md`. Use the SDK's strict member selection.
- [x] **Change.** Expose the opt-in in `ctc export` and `--verify`. Keep temporary input freezing, prepublication checks, failsafe cleanup and the existing manifest format.
- [ ] **Result.** Package the exact reviewed bytes and selected population. Reject an unsafe output directory, a missing required font or film or an altered package.
- [x] **Unit.** Run M and W with glyph support. Check defaults, omitted font controls, changed inner bytes, duplicate names, excluded paste, swapped plan, output collision, interrupted publication and retention of a pre-existing good directory.
- [ ] **Live.** Use installed packages on B2 and B4. Compare ZIP members byte for byte with the checked native subset. Reconcile BOM, CPL, side, rotation, omissions and drills independently. Verify a clean repeat and reject an altered copy. Never place an order.
- [ ] **Performance.** Compare main B2 packaging and the main B4 measurement control plus archive construction. Fail above one strict review per export or verify call, any new editor session or any replacement of an accepted destination.
- [ ] **Owner.** Inspect the delivered archive, unsupported cases and installed command help.

## Phase 11. Placement feasibility

### 11A. Placement clearances

- [x] **Base and files.** Branch from main. Edit `planning/__init__.py`, `planning/placement.py` or a focused sibling, `geometry.py`, `planning/_space.py` for shared extraction only, `examples/layout_rules.py` and F `placement.md`.
- [x] **Change.** Report free intervals and limiting objects at requested sections using existing rules and reservations. Separate ordinary, pair and unresolved demands.
- [x] **Result.** Show the largest usable interval, required width, signed margin and location, including where two disconnected gaps cannot carry the demand.
- [x] **Unit.** Run G. Cover rotations, inner cutouts, nested obstacles, tangency at tolerance, mixed layers, overlapping rules, region changes, omitted part with retained pads, keepouts limited to vias, and a pair with unequal clearances. Check the uniform formula against `signal_channel_mm`.
- [x] **Live.** On U measure one open and one blocked cut independently in board coordinates. Reposition a permitted passive in an in-memory comparison. Check margin direction and limiting identities. No candidate copper objects or solver work.
- [x] **Performance.** Compare with main's feature index and identical queries. Fail above one index build per candidate and layer set or any routing call, new trace, via or fill.
- [ ] **Owner.** Review a measured obstruction and a known false inference about global routability.

### 11B. Candidate comparison

- [x] **Base and files.** After 11A. Edit `examples/layout_rules.py` or a dedicated synthetic example, its tests, `docs/sdk/pcb-inspection.md`, F `placement-review.md` and F `quality.md`.
- [x] **Change.** Compose existing candidate comparison and access evidence with section results. Show competing allocations for power, reference, signals, component access and insertion clearance. Keep scoring outside the SDK.
- [x] **Result.** A scaled comparison identifies a tradeoff, missing data and fixed items without authorizing placement. Provide a tabular alternative to an annotated crop.
- [x] **Unit.** Run G and P. Test a dominated proposal, a genuine tradeoff, missing demand, shared opening, missing enclosure and incomplete population. Preserve review IDs for unchanged inputs.
- [ ] **Live.** On U and an unrelated mechanical layout compare two unrouted options. Check the proposed view against actual poses and an independent assembly envelope. Withhold the fixture height. Expect an unknown access result, with no fabricated obstruction.
- [x] **Performance.** Compare with main's placement example and equivalent individual queries. Fail above one section evaluation per distinct candidate and demand set, any automatic route attempt or any required desktop call.
- [ ] **Owner.** Review both variants and the explanation of what still needs confirmation.

## Phase 12. Circuit requirements

### 12A. Circuit requirements

- [x] **Base and files.** Branch from main. Edit `profiles/intent.py`, `profiles/__init__.py`, `netlist.py` only for shared resolution, `compare_layout_intent.py`, F `pcb-design.md` and F `layout-rules.md`.
- [x] **Change.** Resolve supplied roles, source, limits, population and selectors to one identified set of endpoints. Reuse the existing graph, special net declarations and rule contexts.
- [x] **Result.** Each request has unique targets or a precise reason it cannot be measured. Keep preferences, hard limits and unsupported quantities distinct.
- [x] **Unit.** Run I and P. Include reused sheets, duplicate pad numbers, a renamed ref, aliases, explicit NC, an omitted link, a contradictory pair, an unknown metric and a stale variant. Legacy facts and ranks remain unchanged.
- [x] **Live.** On C verify assigned bypass and pair endpoints against an independently annotated schematic and native pad list. Give two capacitors on one net different roles. Remove one mapping and require ambiguity or missing evidence.
- [x] **Performance.** Compare with main's graph and rule queries on the same candidate set. Fail above one graph compilation per revision, one lookup per distinct rule context within a batch or any native launch.
- [ ] **Owner.** Confirm that endpoint shorthand is safe and project assumptions remain local.

### 12B. Measured results

- [x] **Base and files.** After 12A. Edit `quality.py`, `profiles/intent.py` or a private measurement adapter, `compare_layout_intent.py`, `docs/sdk/pcb-inspection.md` and F `pcb-design.md`.
- [x] **Change.** Apply existing path, pair and bypass measurements to resolved requests. Bind the result to the measured revision, population, settings and requirement source.
- [x] **Result.** Expose actual paths, metrics and incomplete evidence side by side. A clean width measurement cannot establish impedance.
- [x] **Unit.** Run I, P and R. Exercise parallel paths, branched stubs, missing via height, split references, one violated limit and one absent input together, assertion-only evidence, same-net ground detours and DNP variants.
- [ ] **Live.** On C and a second board with a different interface, compare an endpoint length and bypass or pair result against independently traced segments after refill and reopen. Require explicit uncertainty when a path or reference cannot be resolved.
- [x] **Performance.** Compare with the equivalent main SDK measurements. Fail above one board construction per compatible evidence set, more than one execution per distinct measurement request or any extra editor open.
- [ ] **Owner.** Inspect the evidence for one compliant metric, one failure and one unsupported engineering claim.

## Phase 13. Change impact

### 13A. Revision differences

- [x] **Base and files.** Branch from main. Edit `easyeda_design.py`, a private revision comparison if needed, `profiles/equivalence.py` and `candidate.py` for extraction only, `inspect_project.py` and F `native-design.md`.
- [x] **Change.** Compare identified saved revisions and optional matching native checks. Keep sibling preview, style equivalence, protected edits and existing rejection behavior intact.
- [x] **Result.** Expose normalized before and after objects, revision metadata, unresolved identities and changed topology. No operation authorizes or performs an ECO.
- [x] **Unit.** Run E and P. Exercise ref reuse, removed parts, pin swaps, alias-only changes, pad stack changes, identical counts with different endpoints, geometry-only edits, changed locks, unknown records and incompatible lineage. Verify existing writers still reject prohibited edits.
- [ ] **Live.** On H reconstruct a documented connector change and a marking-only revision. Compare against an independently prepared list of intentional differences. Include a netlist check per revision. Keep unrelated files and sessions untouched.
- [ ] **Performance.** Compare with main's saved and graph comparisons. Fail above one additional full record traversal per revision or any editor launch by the comparison.
- [ ] **Owner.** Confirm the correspondence policy and which changes force a wider review.

### 13B. Change impact

- [x] **Base and files.** After 13A, 10D, 11B and 12B. Use the 11B example as a live placement control. Edit `easyeda_design.py` or its private revision helper, `inspection.py`, `inspect_project.py`, `docs/sdk/pcb-inspection.md`, F `native-design.md` and F `production.md`.
- [x] **Change.** Relate changed subjects to affected measurements, placement decisions, files and checks. Expose reasons and unknown dependencies. Reuse existing approval checks without issuing new decisions.
- [x] **Result.** The reviewer sees why an item needs work and which fresh evidence is required for the new revision. No previous receipt can validate changed inputs.
- [x] **Unit.** Run E, I, P and M. Cover return-plane removal affecting a neighboring pair, process-only changes, altered fit with unchanged board, renamed net, unchanged replay, routing reminder change, moved fixed connector, record of unknown type and stale evidence supplied as current.
- [ ] **Live.** On H compare predicted impact with independent full reinspection of both revisions. Require all independently identified invalidations and reasons for broader flags. Repeat on an unchanged revision and on an external variant change. No automatic mutation or transfer of approval.
- [x] **Performance.** Compare with a direct scan of the same delta and scope inventory on main. Fail above one index construction per inventory, any implicit DFM, routing or native run, or any stale conclusion presented as current.
- [ ] **Owner.** Review an end-to-end revision pair, including an unresolved dependency, before accepting the final integrated result.
