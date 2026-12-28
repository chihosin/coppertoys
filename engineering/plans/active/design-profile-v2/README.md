# Design Profile v2 · Apply and redraw

Active · PR03 verified locally · Private trials for PR08 and PR10 · Public writers disabled · [Read-only review](../../completed/design-profile-v1/README.md) · [Evidence](ACCEPTANCE.md)

Use reviewed inputs to create verified copies. Preserve original work item numbers. PR03 passed local comparison checks and is an internal prerequisite for PR10. PR01, PR02 and PR04–07 passed local v1 acceptance. Treat landing and revalidation on the intended base as separate prerequisites. PR08 and PR10 have private qualification paths. The installed public interfaces remain read-only. This plan does not authorize a write, a client upgrade or a release.

## Delivery order and dependencies

| PR | Priority | Requires | One observable outcome | Main files | Operator review |
| --- | --- | --- | --- | --- | --- |
| PR03 | P0 | trunk | Detect electrical changes independently of sheet styling | `profiles/equivalence.py`, `schematic_graph.py` | Internal |
| PR08 | P1 | PR05 | Apply reviewed default rule changes on an eligible copy | `profiles/apply.py`, `bridge/profile.js` | Yes |
| PR09 | P1, conditional | PR05 | Apply a compatible physical stack on a capable client | `profiles/physical.py`, `bridge/profile.js` | Yes |
| PR10 | P1 | PR03, PR06 | Apply approved presentation changes without moving the circuit | `profiles/sheet_edit.py`, `schematic_edit.py` | Yes |
| PR11 | P2 | PR08 | Transfer explicitly mapped rule assignments | `profiles/selectors.py`, `bridge/profile.js` | Yes |
| PR12 | P2 | PR10 | Redraw reviewed functional blocks across sheets | `profiles/redraw.py`, `schematic_edit.py` | Yes |

PR08 and PR09 qualify independently. On one board, finish and remeasure a requested stack change before generating a new rule review. See the [file key and baseline](../../completed/design-profile-v1/README.md#delivery-order-and-dependencies), [client versions](../../completed/design-profile-v1/README.md#external-contracts-and-client-versions) and [portable inputs](../../completed/design-profile-v1/README.md#what-travels-in-git).

## Common acceptance gates

A checked box records completed work for that row only. Partial or blocked rows remain open. A PR needs unit, live and performance evidence. A simulated bridge test is unit evidence. Each public SDK, CLI, agent or preview interaction also needs operator review before merge. Record the exact input digest, source revision, build pair, client build, commands, full diagnostics and before/after results in an external evidence directory. Use only small synthetic fixtures in this repository.

1. **Isolate.** Hash the entire original project directory before copying. Open only new verified HALF_OFFLINE copies. Check the path, digest, project, Board, PCB, focused document and session before each native operation. On migration, stop and describe the changed files. Require a clean new baseline. Never switch global mode, reuse a user's tab, close another session or stop a shared service.
2. **Review.** Bind approval to the operation, exact profile bytes and resolved files, schema version, absolute target identity and tree digest, active board, native capabilities and build, selected scope, mapping and proposed delta. Keep volatile session identity out of reusable JSON. Check session ownership again at execution. Release the preview session before waiting for review. Any input drift invalidates approval.
3. **Apply.** Recompute the plan immediately before mutation on a new copy. Require explicit scope, review ID and an unused destination outside both input trees. A no-op runs zero setters and creates no candidate. Treat false, missing methods, timeouts, unexpected values, partial saves and lost focus as failures. Discard the owned stage on failure. Never retry a setter after an uncertain result.
4. **Verify.** Close, reopen independently, re-export the affected scopes, compare untouched records and inspect the native and saved results. Check connectivity, ERC, DRC, airwires and copper coverage separately where relevant. Report baseline findings, new failures and unverified checks separately. Never suppress unsupported geometry or relax existing acceptance. Refill only if expressly scoped and reviewed. Any manufacturing claim needs fresh bound receipts. An old receipt or a zero count alone cannot establish equivalence.
5. **Publish.** Publish only a verified closed candidate into a new directory with no replacement. Recheck original and destination identities and source digest. Repeat the operation against the accepted candidate and require an empty semantic diff. Exercise cancellation, interrupted saves and a simultaneous peer session using [the desktop acceptance checklist](#desktop-and-release-evidence).

**Performance procedure.** The limits below are proposed release gates, not measured speeds. For each PR, record trunk after dependencies land first. Then alternate the same input, client build, machine, session state and work on trunk and the branch for five paired runs. For new surfaces use the named reference operations on trunk. Compare medians only after checking output coverage. Count bridge calls, sessions, file reads or setters separately from elapsed time. A faster incomplete result fails. For a wall-time gate, fail if the branch exceeds the trunk median by more than the larger of the stated percentage and absolute allowance. Retain the individual samples. Do not compare a cold launch with a warm read. If no compatible native baseline is available, leave the live and performance boxes open.

**Proposed write interface.** `ctc profile lint` validates a file. `export` writes a new directory. `diff` reads a target. `check` reports schematic or PCB findings. `apply` always names one scope and a reviewed plan. A report must distinguish compliance, differences, unsupported coverage, invalid input and execution failure. A partial report never exits as a full pass. The installed namespace currently exposes only lint, export, diff and check. Register each scope independently when its owning PR lands. PR02 owns shared CLI registration and the immutable document identity. No empty write command should appear in a read-only install.

## P0 · Electrical equivalence

### PR03 · Prove that a style edit preserves the circuit

- [x] **Depends on** trunk only.
- [x] **Files** `profiles/equivalence.py`, `schematic_graph.py`, `native.py`, `tests/test_profile_equivalence.py` and `tests/test_converted.py`. Reuse the existing graph and native readers unchanged.
- [x] **Change** Add an internal comparison for a before/after pair. Include sheet identities and order, component and unit identity, selected device, symbol, footprint, values, designators, properties, pin-to-pad mapping, explicit net labels, aliases, cross-page connectivity, NC status, mechanical parts and the PCB tree. Use native netlists from both sides and the offline graph as independent evidence.
- [x] **Result** A change to one pin, alias or physical pad is locatable even when terminal groups or the ERC count happen to match. Unresolved evidence blocks an equivalence verdict.
- [x] **Unit** Include inherited bindings, rotated nonzero origins, repeated labels, buses, coincident pins, meaningful zero-length wires, empty attributes and intentional shorts. Perturb each invariant separately. Match ERC findings by identity and affected terminals. Report location changes separately for approved moves. Counts alone cannot establish equivalence.
- [x] **Live** Reopen two equivalent multilingual two-page project copies in Pro. Then alter one visible title, one net alias and one NC pin in separate controlled fixtures. Only the approved title edit may qualify. Capture page readiness, consistency timeout data and both netlists. A missing check stays incomplete.
- [x] **Perf** On trunk count graph compilations and netlist captures for independent before/after inspections of a 20-sheet fixture. Fail if comparison adds more than one full graph traversal per side or any extra native open per sheet.

## P1 · Narrow writes

### PR08 · Import selected default rules with the official API

- [x] **Depends on** PR05.
- [ ] **Files** `profiles/apply.py`, `bridge/profile.js`, `layout_rules.py`, `C/profile.py`, `tests/profile_bridge.test.mjs` and `tests/test_profile_apply.py`.
- [ ] **Change** Add an experimental `profile apply` scope for verified default definitions on simple unrouted boards. Build a complete configuration from the freshly read target, patch only allowlisted fields, validate dependent references, and send the inner configuration to `overwriteCurrentRuleConfiguration`. Preserve unselected fields and all assignment scopes. Keep the existing saved-record workflow separate.
- [ ] **Result** The new copy shows exactly the approved default changes. A routed board, unsupported mixed table, unverified dependency, stale review or missing setter produces a blocked report and no output. Do not fall back to patching files when the API fails.
- [x] **Unit** Capture the actual setter payload. Check false, thrown error, timeout after mutation, wrong focus, concurrent edits, unsupported precision, unchanged input, interrupted publication, unrelated record changes and a reset of target assignments. Confirm no replacement or implicit retry.
- [ ] **Live** On separate two- and four-layer test boards first round-trip an unchanged native config in a disposable capability test. Then transfer a verified default width and via pair from A to B. Reopen B's candidate, check the Pro rule panel, all four getters, saved `RULE` values including via radii, geometry and pre/post DRC. Re-export and require a zero second diff. A failed getter, new DRC issue or unrelated change must leave no published candidate.
- [ ] **Perf** Count sessions for trunk `review_layout_rules` with save and verification on the same eligible board. Fail for more than one additional owned session, more than one configuration overwrite per changed candidate or any overwrite on a production no-op.
- [ ] **Review** Approve the experimental warning, explicit review and destination arguments, changed fields, refusal cases and independent reopen receipt.

### PR09 · Import same-structure physical stacks when supported

- [ ] **Depends on** PR05. Enable execution only after PR01 proves both physical configuration methods on the chosen build. Share existing transaction primitives. Do not duplicate or require the PR08 rule writer.
- [ ] **Files** `profiles/physical.py`, `bridge/profile.js`, `stackup.py`, `C/profile.py`, `tests/profile_bridge.test.mjs` and `tests/test_profile_physical.py`.
- [ ] **Change** Add a separate physical scope. Require an actual configuration payload, understood material fields and target-compatible layer count, types, order, layer mapping and via spans. Call `overwriteCurrentPhysicalStackingConfiguration` only with the reviewed target configuration. No layer insertion, deletion, signal-to-plane conversion or guessed dielectric values.
- [ ] **Result** The candidate reports both the configured layers and the realized stack. A changed stack invalidates earlier routing assumptions, rule approvals and fabrication evidence. Re-read the stack, check constraints and issue a fresh rule review before a subsequent import.
- [ ] **Unit** Reject the sample `getStackup` payload as writable input, a two-to-four-layer request, ambiguous inner layers, incomplete thicknesses, reordered planes, unknown materials, unsupported spans, a false setter and readback drift. Exercise unit conversion and the existing dimensional tolerance boundary.
- [ ] **Live** On 4.1.140 verify a missing capability produces an actionable read-only report. On an independently available capable build, round-trip a known valid configuration, then change one permitted dielectric specification on a compatible copy. Reopen and reconcile the physical getter, `getStackup`, saved `LAYER_PHYS`, material fields, total thickness, untouched copper, drill spans and DRC. Reject an incompatible target before calling the setter. Without the positive case keep the writer disabled.
- [ ] **Perf** On capable trunk count calls in a direct approved isolated write and independent reopen. Fail for more than one setter, more than one extra read session relative to that control or any setter on the incompatible fixture.
- [ ] **Review** Approve the capability matrix, explicit stack-only scope, displayed dimensions and stated limits on impedance, manufacturing approval and layer conversion.

### PR10 · Apply a presentation-only sheet style

- [x] **Depends on** PR03 and PR06.
- [ ] **Files** `profiles/sheet_edit.py`, `schematic_edit.py`, `C/profile.py`, `tests/test_profile_sheet_edit.py` and `packages/coppertoys_cruncher/tests/test_schematic_cli.py`.
- [ ] **Change** Write only approved visual attributes on identified, unlocked items in a new copy. Preserve text content, object identity, page order, component positions, symbols, wires, labels, pins, net flags, sheet variables and PCB bytes. Reuse the PR06 preview and bind it to the exact approved records using the common review rules.
- [ ] **Result** A project can adopt the chosen typography and palette across sheets. Ambiguous items stay listed and untouched. A partial selection cannot be reported as full compliance.
- [x] **Unit** Simulate changed text, moved pins, renamed labels, modified inherited attributes, altered line endings, lost same-point wires, locked items, clipped results, stale approvals, a false save and approval replay on another sheet. Check a second application makes no edits.
- [x] **Live** Apply the seven roles to a multilingual multi-page copy. Compare native before/after print artifacts in color and grayscale, run PR03, reopen in Pro, verify per-page consistency, ERC, DRC and netlists, and require byte-identical PCB files. Force one alias change and one actual timeout on independent fixtures. Both must block publication with different diagnostics.
- [ ] **Perf** Measure trunk `SchematicEdit.write_copy` for a comparable multi-page property edit. Fail for more than one additional verification session, any save per individual label or more than one write per affected page before verification.
- [ ] **Review** Approve one visual diff per page and an itemized list of allowed attributes before enabling batch use.

## P2 · Extend only after the narrower operation is proven

### PR11 · Transfer target-specific assignments safely

- [ ] **Depends on** PR08.
- [ ] **Files** `profiles/selectors.py`, `pcb_rules.py`, `bridge/profile.js`, `C/profile.py`, `tests/test_profile_selectors.py` and `tests/profile_bridge.test.mjs`.
- [ ] **Change** Resolve explicit source-to-target mappings by scope. Validate net, class, pair and region identities and precedence. Build each full replacement from the target including unselected rows. Enable `overwriteNetRules`, `overwriteNetByNetRules` and `overwriteRegionRules` independently after a successful round trip for that scope. Require target definitions to exist first.
- [ ] **Result** A changed assignment identifies the definition, target object and effective rule before and after. Target-only rows survive. Never infer a match from a reused UUID, display name or source coordinate alone. Unresolved class membership and ambiguous regions block the affected import.
- [ ] **Unit** Exercise missing nets, renamed classes, reversed pairs, overlapping regions, changed priority, duplicate IDs, intentional empty scopes, unknown attributes, dangling definitions and failure after the first scope. Ensure no accidental mass deletion or partial publication.
- [ ] **Live** Transfer a mapped power net, one net pair and a region to a board with different IDs and one protected target-only row. Reopen, export every scope and query effective rules inside and outside the region. Verify a rejected second scope leaves the original and output untouched. Repeat with one unavailable setter and preserve readable evidence.
- [ ] **Perf** Use the same direct native capture, mapped scope writes and reopen on trunk. Fail for more than one setter per changed scope, any setter for an unchanged scope or a bridge request per selector on the 1,000-assignment fixture.
- [ ] **Review** Approve the mapping table, precedence changes, protected rows, deletion policy and scope-by-scope support matrix.

### PR12 · Constrain batch redraw by functional block

- [ ] **Depends on** PR10.
- [ ] **Files** `profiles/redraw.py`, `schematic_edit.py`, `C/profile.py`, `examples/redraw_profile.py` and `tests/test_profile_redraw.py`.
- [ ] **Change** Add a distinct, explicitly authorized redraw plan. Let the agent propose functional groups, reading order, whitespace, headings, component poses and wire paths. Accept only reviewed groups and legal transforms. Keep new-page creation separate from editing populated sheets. Use project-specific scripts for placement choices.
- [ ] **Result** Report each proposed move and affected connection with page-level before/after previews. Preserve selected parts, aliases, pin assignments, inter-sheet links, NCs, locked objects, page identity and all PCB geometry. Never delete zero-length connections merely because they look redundant.
- [ ] **Unit** Include regulator feedback loops, cross-column groups, rotated symbols, net flags on coincident pins, incomplete PCB checks, interrupted batches and a second run on a compliant board. Prevent guessed reconnection, unapproved renumbering or exporting a half-completed batch.
- [ ] **Live** First redraw two synthetic sheets with a shared rail. Then, only with authorization, repeat on independent copies of two projects using the same profile. Check PCB completeness before touching a populated hardware project. Require equal PR03 evidence, zero new ERC/DRC findings, per-page visual review, unchanged PCB files and no unresolved checks. One deliberate broken wire must stop the affected project and identify its terminals.
- [ ] **Perf** Measure the trunk PR10 inspection and verification path on 20 sheets. Fail for more than one additional native session per project, any native open per component or a second full-project parse for every block. Time placement search separately and report unfinished groups.
- [ ] **Review** Approve functional grouping, the first redrawn project, per-project stopping behavior and the read-only agent instructions before unattended reuse.

## Agent workflow

1. Read only the explicitly selected profile and its validated references. Return a short brief with fixed constraints, preferences, missing measurements, editable scope and source locations.
2. Capture the project baseline. Inspect first. For an existing project, stop a requested redraw at an incomplete PCB when completeness is required. Do not infer permission to route it.
3. Propose a change with a visual or numerical diff. Compare only eligible choices. Show why a tighter layout lost to a protected return path, or why a larger board lost when both options satisfied all constraints.
4. Ask for approval of the exact proposed operation before any authorized application. Run it on a new copy. Compare the result and list all remaining limitations. Never convert Markdown guidance, a lint pass or an agent's judgment into a manufacturing release.

## Desktop and release evidence

| Gate | Required artifact | Fails when |
| --- | --- | --- |
| SDK and CLI | Clean, paired wheels on the same revision. Base and profile-enabled installs, old commands, new examples and CLI help | Versions drift, a base command needs a profile dependency, or an unrelated contract changes |
| Native client | Exact Pro build and capability matrix for the reported 4.1.140 line and an independently available compatible newer build | A writer is advertised on the strength of documentation, a mock or method presence alone |
| Isolation | Before/after digests, owned session list, unrelated project still open, peer service unchanged, failure and cancellation results | A user tab, service, global mode, source project or pre-existing output changes |
| Profile portability | Two independent exports, relocated checkout, exact Git diff, rejected bad reference and an empty second semantic diff | Data silently disappears, local IDs leak, unsupported scope passes or a stale review is accepted |
| Electrical and visual | Before/after native netlists, offline comparison, per-page readiness and ERC, native DRC, airwires, visual overlays and print review | A real difference is hidden by equal counts, an unknown is reported as clean or text obscures a connection |
| Manufacturing | Only for a claimed fabrication result, fresh candidate-bound native and independent film, drill and stack verification | A changed stack relies on an old receipt, or unresolved copper coverage is called a pass |

Run `bash tools/qualify.sh` for full repository regression. Verify `bash tests/wheel.sh` and `bash packages/coppertoys_cruncher/tests/wheel.sh`, then install both resulting packages together in an isolated test environment. Follow the [desktop acceptance checklist](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md) separately for desktop evidence. Keep real boards, raw snapshots, approvals and logs outside the repository. No public upload, global install change, agent trial or release is implied.

### Stop conditions

Keep any unverified feature read-only. This plan does not authorize production overwrites, changing a board's layer count, deriving impedance from a layer name, silently repairing source designs, automatically routing boards or applying unrestricted agent edits. No current result proves native import fidelity, manufacturing suitability, cross-version compatibility, large-project performance or full redraw equivalence.
