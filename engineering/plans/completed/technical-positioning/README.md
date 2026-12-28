# CopperToys technical positioning

## Technical positioning

**Decision** · Keep the Python SDK as the maintenance priority for designing, inspecting and verifying changes to existing EasyEDA Pro boards. Use Pro for native execution. Adopt external tools at the points where their inputs and outputs match a real project need. Keep the default saved-project path usable without Node, a running client, network access or a parts account.

**Scope** · The [technical review and controlled experiments](evidence.md) describe the development evidence behind these boundaries. Preserve local wheel qualification, existing tests and solver adapter support.

## Choose the tool by task

| Task | Use directly | Responsibility retained here |
| --- | --- | --- |
| Look up and compare an LCSC part | [Pro library inspection](../../../../src/py/coppertoys/circuit.py) through the official native API | Confirm the exact part and variant, symbol and footprint identities, pin and pad mapping and model binding through [SDK library checks](../../../../src/py/coppertoys/library_compare.py). |
| Start a new schematic or small board from requirements | [Native circuit workflow](../../../../src/py/coppertoys/skills/coppertoys/references/operations.md) with explicit requirements and official system-library bindings | Use SDK design tools and an isolated project with native admission and reopen verification. |
| Read, edit or migrate an existing design | [Pro format reference](https://github.com/easyeda/easyeda-client-cli/blob/5452c638fca802ea29e27277479a56d869feb10a/easyeda-format.md) and installed `doc format` for field semantics | [Lossless edits](../../../../src/py/coppertoys/transaction.py), [project index](../../../../src/py/coppertoys/eprj3.py), [sheet instance graph](../../../../src/py/coppertoys/schematic_graph.py), library relinking, UUID selection, original bytes outside scope, stale-input rejection and [script compatibility](../../../../docs/sdk/support.md). |
| Control Pro and obtain native results | [Desktop CLI](https://github.com/easyeda/easyeda-client-cli/blob/5452c638fca802ea29e27277479a56d869feb10a/easyeda-cli.md) for discovery, validation, sessions and `invoke`. Use documented editor operations for library lookup, save, refill, ERC, DRC and export. | [Session ownership](../../../../src/py/coppertoys/client.py), [narrow JavaScript calls](../../../../src/py/coppertoys/bridge), explicit document selection, copy isolation, cleanup, readback and [receipt verification](../../../../src/py/coppertoys/native.py). |
| Compare placements or try a simple signal | [SDK planning](../../../../src/py/coppertoys/planning) | Compare candidates against actual obstacles, layer and via budgets, reserved return paths and explicit constraints. Keep board coordinates, ranking and rules in project scripts. |
| Check the result | Use Pro on a verified copy for native ERC and DRC, with the SDK for independent saved-state and manufacturing checks. | [Conductor graph](../../../../src/py/coppertoys/copper.py), [spacing and route checks](../../../../src/py/coppertoys/route_checks.py), [reference coverage](../../../../src/py/coppertoys/geometry.py), [quality measurements](../../../../src/py/coppertoys/quality.py), post-drill connectivity and mismatch triage. |
| Deliver or simulate | Native manufacturing exports and the separate thermal package with its bundled KiTherm modules | [Film readback](../../../../src/py/coppertoys/artwork.py), [revision and delivery bindings](../../../../src/py/coppertoys/delivery.py), [Cruncher workflows](../../../../packages/coppertoys_cruncher/README.md) and the [KiTherm adapter](../../../../packages/coppertoys_kitherm/README.md). Keep thermal assumptions and approximations visible. |

For library lookup, use the Pro API. For a simple editor operation, use Pro directly on an authorized copy. The reason to maintain this SDK is the remaining workflow, especially the ability to compare changes against the same project revision and check the actual resulting copper and files.

## Boundaries worth enforcing

- **One project model.** Import a complete folder through `Project.read`. Keep `EasyEDAProject`, `EasyEDADesign` and `EasyEDAPcb` as public entry points. Preserve the complete source and work from explicit design intent. Keep record order, unknown fields, opaque files and repeated sheet instances. Use the existing TypeSpec process if a shared protocol actually changes.
- **One native owner.** Route writes through `Client` on fresh HALF_OFFLINE copies. Bind the original and candidate digests, absolute path, project, owned session, Board, PCB and permitted changes. Abort on mismatch and release only acquired sessions. Keep the external router opt-in. Avoid an additional MCP transport, session manager or general-purpose script runner.
- **Separate design intent from observed state.** Record SDK previews, saved geometry, refilled and reopened state, and exported films separately. Compare connectivity by terminal membership with instance identity. Resolve aliases before counting a mismatch. Keep an unsupported check, missing evidence, an error and an acknowledged warning distinct.
- **One-way dependencies.** Keep workflows and solvers outside the SDK. Use the official format documents for reference and the installed Pro client for native operations. Keep Python Cruncher at P1 for repeated review, assembly and delivery. Maintain current static contracts and independent regression checks.

## How to handle Pro updates

Record the executable version separately from the documentation revision. Check installed command help and editor API availability before using a new operation. If the client lacks a required operation, keep saved-state analysis available and stop the affected native step.

Use small synthetic cases for segmented outlines, rotated pads and incomplete project records. Keep board data private. On a Pro version change, rerun the controls and compare actual findings, input digests, supported cases and failure behavior. Retire local logic only when the replacement meets the same contract and existing callers pass. Preserve independent checks where both paths could share a failure, especially declared versus actual copper.

## Verification and adapter controls

The following development checks record technical findings and limitations. Repeat the applicable checks against the release candidate. Project files, logs and receipts remain outside Git.

### Consolidate verification without changing acceptance

- [x] Map existing callers of [`validate_source`](../../../../src/py/coppertoys/native.py), [candidate writes](../../../../src/py/coppertoys/transaction.py), [PCB saves](../../../../src/py/coppertoys/pcb.py), [library relinks](../../../../src/py/coppertoys/library.py) and [workflow checks](../../../../packages/coppertoys_cruncher/src/py/coppertoys_cruncher/pcb_check.py). Share stream iteration, structured format diagnostics and error handling. Preserve the distinction between files changed in a transaction and all streams checked for admission. Validate all streams before native writes to an imported draft.
- [x] Compare `native.verify_candidate` and Cruncher's `check_copy` on the same saved-state fixtures. Factor only shared identity, refill coverage, reopen stability and DRC result checks into the SDK. Keep candidate permissions, receipt format, read-only behavior, warning policy, destination publication and cleanup explicit for each caller.
- [x] Gate with [safe edits](../../../../tests/test_safe_edits.py), [native checks](../../../../tests/test_native_design.py), [refill tests](../../../../tests/test_refill_session.py), [delivery contracts](../../../../tests/test_delivery_contract.py) and installed SDK plus workflow tests. Reproduce an inner format failure with exit zero, missing fill, stale input, switched PCB, unrelated session, partial rebuild, failed reopen and changed film. Require no original mutation and no success receipt for a failed stage.
- [x] Run the [desktop checklist](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md) on separate copies and compare old and new decisions, artifact identities, cleanup and native call counts. Keep stricter checks when paths differ. Avoid additional native launches for offline queries.

#### Native verification controls

- `native.validate_sources` checks every project stream. Drawing transactions and legacy candidates without a profile still validate their selected members. The high-level SDK reuses the staged validation bound to the candidate digest. Direct repours validate the supplied copy before opening it. Cruncher repeats validation if the saved digest changes.
- `bash tools/qualify.sh "$MANIFEST"` passed with a digest-checked copy of the Simcom A7680C Shield project, including installed SDK and workflow tests, offline launch guards, index checks, KiTherm and documentation. Pro 4.1.128 validated four streams without errors or warnings. A malformed PCB returned eleven inner errors despite command success. No editor session was opened for these format checks.
- Replay used archived P8 reports and simulated client calls. Twelve of thirteen paired cases matched, including the successful receipt and published file hashes. Only the old workflow accepted a negative rebuild count. Both paths now require positive integers for the exact pour layers. Five additional cases covered missing copper, an occupied target and changed bytes after saving. Failures left originals intact and produced no success receipt or published copy. The delivery report matched byte for byte. A changed Gerber archive was rejected. Four ERC warnings and the drill reader's G90 warnings remain.

#### Desktop verification controls

JLCEDA Pro 4.1.128 and the matching Bridge ran in HALF_OFFLINE mode on four independent copies of the archived Simcom A7680C Shield revision P8. The SDK harness marked the existing fills for repour in memory. Each candidate had an empty edit preview and the same input digest. The workflow used `check_copy(refill=True)`. All ten headless sessions closed. The original folder digest and existing user session were unchanged.

| Operation per copy | Baseline Pro CLI calls | Candidate Pro CLI calls | Sessions per build |
| --- | ---: | ---: | ---: |
| SDK repour and independent reopen | 51 | 51 | 2 |
| SDK native manufacturing export | 16 | 16 | 1 |
| Cruncher repour, reopen and publish | 74 | 81 | 2 |

Counts exclude the harness's own mode and session probes. Cruncher added four format checks before opening and rechecked the Bridge, session and mode before writing. Both builds validated the four streams after the saved digest changed. A malformed draft with eleven inner errors and exit code zero stopped before opening in the candidate. Cruncher retained diagnostics and published nothing.

- All four runs rebuilt three top and two bottom pours. The five area differences on reopen matched the archived values exactly, including a maximum of approximately `1.61e-14` mm². Board, PCB, both pages, 61 components, 293 pads, 285 numbered pins and 73 vias matched. PCB DRC found zero violations. The four existing `ATTRMATCHCODE` ERC warnings matched by page and primitive.
- Verify each receipt against its own files before comparing copies. Pro assigned new project and fill IDs and updated save metadata. The two SDK exports matched the archived BOM and placement bytes. All 17 archive members matched after accounting for time headers and resolving Gerber aperture selections to their definitions. Both `inspect_design` runs with saved reports and independent artwork checks returned `warnings` with no failures or missing evidence. Using the archived JetBrains Mono Bold face and the 0.85 IoU example from the SDK guide, the minimum over 83 labels was 0.952. The new reader rejected a modified Gerber archive.
- Four BOM groups still lack supplier codes. Preserve the existing DNP, manual assembly and mechanical exclusions. This regression covers software and desktop behavior only. Physical testing and production approval remain separate.

### Format interpretation and native admission

Use the [EPRJ3 format guide](../../../../src/py/coppertoys/skills/coppertoys/references/eprj3-format.md) and the official file-format references for fields and document relationships. Check actual saved bytes, supported SDK parsing, physical copper and native format validation independently. Unknown or ambiguous records must remain intact until their semantics are established. See the [saved-board evidence](evidence.md#existing-board-and-independent-checks) for separate native and physical results.

### Native part lookup and comparison

Use `ctc parts fetch` or SDK `lib inspect` to query exact LCSC devices from the official Pro library. The [comparison](../../../../src/py/coppertoys/library_compare.py) reuses SDK library health and saved definitions with the native report. The [Cruncher workflow](../../../../src/py/coppertoys/skills/coppertoys/references/parts.md) records the report and project digests and publishes a read-only review.

An earlier native library check with JLCEDA Pro 4.1.128 returned one match for C21190 on a new digest-checked HALF_OFFLINE copy. The headless session was released and the initial sessions and directory digests were unchanged.

The [v0.6.0 CLI checks](../../active/first-distribution/README.md#local-candidate-checks) used simulated native responses. A live query through the current `ctc parts fetch` command remains unverified.

Use the [synthetic controls](../../../../packages/coppertoys_cruncher/tests/test_parts.py) for native identity matching, ambiguous and missing evidence, changed variants, swapped pads, multi-unit symbols, model-binding or transform differences, input integrity and unsafe outputs. Keep model fit and effective instance checks separate.

## Stop and resume criteria

Use the [maintenance and regression guidance](../../../../CONTRIBUTING.md) for future board tasks. Keep desktop checks on fresh HALF_OFFLINE copies. A native DRC count alone cannot settle a fabrication rule, return path, impedance, temperature or RF question.

The [openEMS study](../coppertoys-openems/evidence.md) records stackup, ports, reference results and solver budgets.
