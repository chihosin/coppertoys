# PCB diagnostics, design rules and native verification

**Phases 7 to 9 · Implemented through 9B · 9C deferred · 2026-12-30 · Baseline `0f72be6`**

Give a PCB reviewer a location to inspect, the rule that applies there and a clear account of what the editor and SDK checked. Preserve existing outputs by default. Keep choices about placement, routing, aesthetics and tradeoffs with the designer.

The owner approved the optional views, their measurement budgets and the reproduction requirement for 9C. The [acceptance record](acceptance.md) separates completed work from the remaining desktop and evidence checks. No PR is open. The [interface decisions](interfaces.md) compare alternatives. The [evidence and verification guide](evidence.md) records the baseline and defines the checks referenced below.

## Landing order and dependencies

Each row lists direct dependencies. Changes marked **main** can start independently. Land in table order and recheck shared files on the new base. Each row needs owner review of the named behavior before merge.

| ID | Depends on | Main files | What the owner reviews |
| --- | --- | --- | --- |
| [7A](#7a-locate-a-finding) | main | `review.py`, `_review_summary.py` | Which evidence a short SDK response retains |
| [7B](#7b-expose-the-short-view) | 7A | `routing_cli.py`, `examples/review_board.py`, `quality.md` | Optional CLI output and inspection workflow |
| [8A](#8a-explain-design-targets) | main | `profiles/planning.py`, `profiles/review.py`, Cruncher `profile.py` | Intent, native differences and outstanding decisions |
| [8B](#8b-explain-a-scoped-measurement) | 8A | `profiles/intent.py`, Cruncher `profile.py` | Rule selection and measurements for a particular route |
| [9A](#9a-explain-a-native-result) | main | `inspection.py`, `_cli.py` | Separate editor and independent checks on one revision |
| [9B](#9b-diagnose-desktop-failures) | main | `_server.py`, `client.py`, `_desktop.py` | Failure details, ownership and cleanup |
| [9C](#9c-fix-only-a-reproduced-failure) | 9B, conditional | One demonstrated failing boundary | Any change to scheduling, retry or recovery |

SDK paths start at [src/py/coppertoys](../../../../src/py/coppertoys). Cruncher paths start at [its Python package](../../../../packages/coppertoys_cruncher/src/py/coppertoys_cruncher). Skill paths start at [references](../../../../src/py/coppertoys/skills/coppertoys/references). Test paths start at [tests](../../../../tests) unless qualified.

Keep the existing [single Skill entry](../../completed/progressive-skill/README.md). Change examples and the nearest reference alongside each public change. Leave the entry unchanged. Review any proposed change to discoverability separately. Avoid new approval prompts, required command sequences, default board scores and mandatory profile files. An inspection never grants permission to edit.

## Phase 7. Locate and explain observations

### 7A. Locate a finding

- [x] **Base and files.** Start on main. Edit `review.py`, a private `_review_summary.py` if needed, `test_board_review.py`, `test_review_view.py` and [PCB inspection](../../../../docs/sdk/pcb-inspection.md).
- [x] **Change.** Implement [the summary projection](interfaces.md#review-summary). Use the existing measurements. Retain simultaneous failures, advisories and missing evidence. Give each populated family a traceable example or an explicit reason why no location exists.
- [x] **Unit.** Run group R. Cover a hidden reminder, a pad with a separate feed, a covered but necessary trace, disjoint clusters on one net, ties, omitted labels, malformed input and a draft without fills. Verify that every example resolves to its source. Reject negative limits.
- [x] **Live.** On fixture H, compare one saved review with an independent inventory. Follow one finding into two aligned copper views. Check the layer, net, IDs and count against the original objects. Preserve evidence gaps. Require no desktop calls.
- [x] **Performance.** Compare canonical bytes and geometry calls with the full main report on Orbit and dense input H. Fail above half the full size on either fixture defined in the [measurement protocol](evidence.md#measurement-protocol), or on any repeated geometry pass.

### 7B. Expose the short view

- [x] **Base and files.** Start after 7A. Edit `routing_cli.py`, `test_board_review.py`, `tests/wheel.sh` if needed, [review_board.py](../../../../examples/review_board.py), `quality.md` and [PCB inspection](../../../../docs/sdk/pcb-inspection.md).
- [x] **Change.** Add `coppertoys pcb review --summary`. Keep the default detailed response. Expose the option in command help and the existing quality reference. Show how to get the corresponding detail or crop when useful. No image generation during a summary request.
- [x] **Unit.** Run R and the SDK wheel tests. Compare parsed CLI and SDK outputs and unchanged default stdout, stderr and exit codes on identical inputs. Cover `--only silk`, `--labels`, `--plan`, a stale check, multiple boards, partial evidence and a physical failure.
- [ ] **Live.** Use the installed CLI on H with and without a matching receipt. Verify that a missing power check identifies the required evidence. The same input with evidence must show a located observation or a measured scope. No unrequested checks or files.
- [x] **Performance.** Measure actual stdout bytes against the default command on main. Fail if either summary exceeds 60% of its full baseline. Reject extra board reads and changes to default output.

**Phase exit.** A reviewer can identify the affected object, examine the geometry and distinguish an advisory from a confirmed defect without parsing the full JSON by hand.

## Phase 8. Compare intent with observed rules

### 8A. Explain design targets

- [x] **Base and files.** Start on main. Edit `profiles/planning.py`, `profiles/review.py`, Cruncher `profile.py`, `test_pcb_planning.py`, Cruncher `tests/test_profile.py`, [examples](../../../../examples/README.md) and `layout-rules.md`.
- [x] **Change.** Add the [optional rule comparison](interfaces.md#rule-comparison) to planning. Report the selected source, target, readback kind, current default and applicable bounds. Show missing scope explicitly. Preserve the existing decision hash inputs and publication path.
- [x] **Unit.** Run P. Cover inherited and explicit targets, old profiles, protected selectors, lower and upper limit conflicts, mixed units, stale approvals and independent placement consent. Require identical IDs, warnings, saved profile bytes and legacy status with explanations on and off.
- [x] **Live.** On U, compare saved and native plans using one isolated copy per native run. Independently inspect a default and a conflicting target. Show that rule confirmation can coexist with a native conflict. Simulate approval only on synthetic data. No native writes or inferred placement approval.
- [x] **Performance.** Count capture calls against main. Fail above zero for saved planning or one for native planning. Fail if the new output changes any file in the project or requires a second desktop launch.

### 8B. Explain a scoped measurement

- [x] **Base and files.** Start after 8A for consistent terms and CLI rendering. Edit `profiles/intent.py`, Cruncher `profile.py`, `test_profile_intent.py`, Cruncher `tests/test_profile.py`, [compare_layout_intent.py](../../../../examples/compare_layout_intent.py) and `layout-rules.md`.
- [x] **Change.** Expose route and candidate references for the existing PCB intent comparison. Distinguish a hard limit, a preference and an unresolved selector. Label supplied measurements and assertions. Keep existing ranking and comparisons.
- [x] **Unit.** Run P. Exercise repeated contexts, identical names in different regions, missing peers, special nets, disabled layers, unsupported spans, stale facts and changed reminder settings. No broad default can stand in for an unresolved exception.
- [x] **Live.** Use a routed project H with an explicit exception. Follow one width or via through its selector, rule, reported measurement and independent saved geometry. Check a second scope outside the exception. Withhold the region and verify that the unresolved comparison stays visible.
- [x] **Performance.** Count `inspect_rules` calls on the repeated-route case from main. Fail above two resolutions for the two distinct contexts. Fail if a route repeats a complete rule table or the offline check opens Pro.

**Phase exit.** A designer can explain an allowed departure from a default and a genuine conflict. A rule decision never acts as placement consent or proof of physical compliance.

## Phase 9. Make verification results auditable

### 9A. Explain a native result

- [x] **Base and files.** Start on main. Edit `inspection.py`, `_cli.py`, `test_installed_inspection.py`, `test_native_design.py`, `test_delivery_contract.py`, [Native design](../../../../docs/NativeDesign.md) and `native-design.md`.
- [x] **Change.** Expose [independent check outcomes](interfaces.md#verification-outcomes) for a verified receipt and an optional explained native check. Reuse the existing pass predicates. Keep the sealed file, default exit codes and delivery readers unchanged.
- [x] **Unit.** Run N. Include zero DRC with no groups, ERC warnings, missing pages, a geometry failure, a failed but intact receipt, a mismatched copy and an altered receipt. Keep invalid inputs out of the success path. Check that delivery still rejects a failed receipt.
- [x] **Live.** Run a fresh native check on H. Compare DRC and each sheet's ERC to the editor. Verify connection differences and drill intersections independently. Replay the receipt offline. Match the live breakdown without reopening Pro. Record missing film or hardware checks separately.
- [x] **Performance.** Compare editor calls with main for the same board. Fail on any added native invocation or geometry audit, any desktop call during replay, or any new field in the sealed receipt.

### 9B. Diagnose desktop failures

- [x] **Base and files.** Start on main. Inspect `_desktop.py`, `_server.py`, `client.py`, `circuit.py`, `native.py`, `_cli.py` and Cruncher `profile.py`. Edit the smallest set that preserves failure context. Update `test_server_task.py`, `test_native_session_mode.py`, Cruncher `tests/test_profile.py`, `operations.md` and [desktop acceptance](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md).
- [x] **Change.** Attach [observed task facts](interfaces.md#desktop-failures) to existing errors. Preserve the first failure if cleanup also fails. Distinguish borrowed and private launches. Leave concurrency and retry behavior unchanged.
- [x] **Unit.** Run N and the Cruncher profile tests. Inject startup failure before a session returns, consistency timeout, cancellation, lost ownership, socket replacement, changed mode and cleanup failure. Verify error codes, diagnostics, residual files and session ownership.
- [ ] **Live.** Run matrix D. Record the earliest failing operation or an explicit unknown. Compare SDK and CLI explanations. Verify unchanged unrelated sessions, source digests and global mode. A failed open must produce no successful receipt.
- [ ] **Performance.** Compare operation counts on main in both simulated modes and on desktop. Fail on any diagnostic-only open, extra poll, retry or shutdown. Record real counts, failures and durations even if the startup issue never recurs.

### 9C. Fix only a reproduced failure

- [ ] **Base and files.** Start after 9B only if a controlled trace separates the failing condition from the control. Identify the owning boundary in `_server.py`, `client.py`, `_desktop.py` or `circuit.py`. Limit the change to that boundary, its regression test, `operations.md` and the desktop checklist.
- [ ] **Decision.** Submit the failing trace, proposed remedy, numeric deadline and rollback for owner review first. Prefer isolated resources. Consider a bounded wait on a proven shared startup resource only if isolation fails. Never replay a write, reattach to an uncertain session or close a foreign window.
- [ ] **Unit.** Run N. Demonstrate the failure on the parent and its absence with the fix. Interrupt startup and cleanup. Check lost ownership, a late success, identical session names on different endpoints and exhausted time limits.
- [ ] **Live.** Repeat the failing condition and its control in D. Require zero occurrences of the reproduced defect and zero foreign actions across the planned trials. If the cause remains unproven, defer 9C and retain the diagnostic evidence. Do not mark recovery verified.
- [ ] **Performance.** Measure cold and borrowed starts separately against the 9B parent. Reject any extra open on an unaffected run, any wait beyond the approved deadline, or a median unaffected startup regression above 10% outside measured variation.

**Phase exit.** A user can separate editor findings, independent geometry, missing evidence and operational errors. Report 9C as verified or deferred. A clean editor result alone cannot approve a design for fabrication.

## Review and rollback

- [x] The owner approved the interface decisions, performance budgets and conditional scope of 9C before implementation.
- [x] Run the [integration checks](evidence.md#integration-and-review) for each cumulative phase. Compare both installed packages and record gaps in the [acceptance record](acceptance.md).
- [ ] Before any merge, review the remaining live checks and the evidence for the proposed scope.

**Rollback.** Roll back in reverse dependency order. Remove an optional view with its examples and reference. Keep existing profiles, receipts and CLI defaults readable. A recovery change can be reverted independently of diagnostic reporting.

No release, publication, managed update, new blind trial or edit to a user board is part of this plan.
