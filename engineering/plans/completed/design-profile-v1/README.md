# Design Profile v1 · Read-only review

Completed locally on 2026-12-28 · [Evidence](ACCEPTANCE.md) · [Apply and redraw](../../active/design-profile-v2/README.md)

Review a portable DESIGN.md, export a board's documented subset, compare another board, preview sheet styles and rank measured layout alternatives. The public boundary is `ctc profile lint|export|diff|check` and its SDK equivalents. A preview can write detached reports. No command edits a project, authorizes a change or establishes native print fidelity.

## Delivery order and dependencies

The original PR numbers identify work items in one checkout. PR01 and PR02 feed the first usable board comparison through PR04 and PR05. PR06 and PR07 complete the public review surfaces. PR03 protects the v2 sheet writer and has no v1 consumer. The split retains the original tests, desktop requirements and operator reviews. Evidence for a prerequisite must precede acceptance of its consumers. Merge, publication and manufacturing decisions are separate.

| PR | Priority | Requires | One observable outcome | Main files | Operator review |
| --- | --- | --- | --- | --- | --- |
| PR01 | P0 | trunk | Capture each native rule and stack capability separately | `client.py`, `bridge/rules.js`, `bridge/profile.js` | Internal |
| PR02 | P0 | trunk | Validate a Google document and its local EDA references | `profiles/document.py`, `C/profile.py` | Yes |
| PR04 | P0 | PR01 | Export reproducible board JSON with explicit coverage | `profiles/board.py`, `stackup.py` | Yes |
| PR05 | P0 | PR02, PR04 | Compare a profile with another board and produce a review | `profiles/review.py`, `C/profile.py` | Yes |
| PR06 | P1 | PR02 | Audit sheet roles and preview a style change | `profiles/sheets.py`, `drawing.py` | Yes |
| PR07 | P1 | PR05 | Check PCB preferences against effective rules and rank feasible options | `profiles/intent.py`, `pcb_rules.py` | Yes |

**File key.** Unprefixed Python and bridge paths are relative to `src/py/coppertoys/`. `C/` means `packages/coppertoys_cruncher/src/py/coppertoys_cruncher/`. Test, build and example paths start at repository root. `profiles/` and `C/profile.py` contain the read paths. Each public change also owns its relevant package exports, English usage example, bundled `skills/coppertoys/SKILL.md` section, and CLI tests where applicable. Keep algorithms in the SDK and let Cruncher call its public API. If a shared wire contract changes, start in `src/tsp/main.tsp` and regenerate. Never edit generated contracts by hand.

## Baseline before implementation

| Surface at the baseline | What to reuse | Gap that determines the plan |
| --- | --- | --- |
| `client.py:29`, `bridge/rules.js`, `bridge/route.js:132`, `bridge/native.js:108` | Four rule getters, native stack readback and existing session guards | The shared helper expects all four responses. Route capture has another read path. A new partial report must never turn an incomplete existing check into a pass. |
| `layout_rules.py:29,171,247,287,370`, `examples/layout_rules.py` | Fourteen default settings, review identity, guarded saved-record changes and verification | The example exports a projection. Mixed tables and complex selectors need separate handling. The saved-record writer cannot stand in for a native configuration import. |
| `pcb_rules.py:348,549`, `stackup.py:63,92`, `examples/inspect_stack.py` | Saved selectors, rule comparison, copper and dielectric order and thickness checks | Saved selectors, realized stack geometry and an editable physical configuration answer different questions. |
| `schematic_types.py:292`, `drawing.py:205,238,508,729`, `schematic_svg.py` | Text effects and sheet rendering | The renderer uses fixed ink and a display size scale. The public theme argument rejects customization. Detached previews cannot establish native appearance. |
| `schematic_graph.py:608,631,651`, `schematic_edit.py:333`, `C/schematic.py:347`, `easyeda_schematic.py:1102` | Connectivity checks, controlled property edits and new-sheet creation | A terminal grouping alone misses names and attributes. Existing property edits and creation do not authorize relayout of a populated page. |
| `eprj3.py:180,501`, `transaction.py:32,39`, `circuit.py:189`, `native.py:313,432` | Whole-tree digest, owned sessions, no-replace publication and independent checks | Bind profile inputs separately. A successful SDK write or a clean DRC cannot establish all the other checks. |
| `C/_cli.py`, `C/design.py:28`, `C/pcb.py`, `design_json.py`, `pyproject.toml` | Existing review, rule inspection and report formats | No DESIGN.md loader was found. Keep `ctc design`, `dr`, `design-review` and `ctc pcb rules [path]` unchanged. Use the proposed `ctc profile` namespace. Keep the base SDK usable without a Markdown or YAML dependency. |

### Evidence collected for this plan

- The synthetic [five-file profile](#what-travels-in-git) used during planning passed `designmd` 0.5.0 lint with zero errors and warnings. It has five colors, two typography entries and seven component styles. Its four references are linked code spans in a table under Overview. A reader restricted to Layout would miss them.
- The baseline SDK resolved the sample rule snapshot to a 4 mil minimum, 8 mil default and 20/12 mil through via. Passing that snapshot to `LayoutRules(**data)` raised `TypeError` on `configuration`. `Stackup.read(None, data)` accepted the sample copper order `1, 15, 16, 2`. This proves the read paths only.
- A synthetic three-label probe rendered all three colors as `#171b20`. Passing either numeric weight 400 or 700 directly to the native boolean field produced bold. Resolve weights before conversion and test SVG and native output separately.
- Focused baseline suites passed 227 SDK tests, 16 Cruncher tests and 61 JavaScript bridge tests. Both editable packages imported this checkout. The final acceptance used matching fresh wheels. No Pro session, installation change, project write or benchmark was part of this review.

### External contracts and client versions

- Follow the pinned [Google alpha specification](https://github.com/google-labs-code/design.md/blob/326ec860e51fce0241ce4d750df0fe880a374759/docs/spec.md#external-references) for Markdown, front matter, visual tokens and local references. The EasyEDA files below are a proposed extension. Google lint cannot establish EDA semantics.
- The [rule API](https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_drc.html) separates configuration, net, net-pair and region operations. The [configuration overwrite example](https://prodocs.easyeda.com/en/api/reference/pro-api.pcb_drc.overwritecurrentruleconfiguration.html) passes the inner `config`. Treat [net rule replacement](https://prodocs.easyeda.com/en/api/reference/pro-api.pcb_drc.overwritenetrules.html) and the other scope writers as whole-scope operations.
- The documented floor for [getStackup](https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_layer.getstackup.html) is 4.1.93. The [physical configuration getter](https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_layer.getcurrentphysicalstackingconfiguration.html) and [overwrite method](https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_layer.overwritecurrentphysicalstackingconfiguration.html) are marked as added in 4.2. The [configuration type](https://prodocs.lceda.cn/cn/api/reference/pro-api.ipcb_physicalstackingconfiguration.html) contains `layerCount`, `list` and `name`. Its list entries are open records.
- For the reported 4.1.140 environment, plan for stack observation and comparison. Check every method on the exact build. Keep Beta writers experimental and opt-in on isolated copies. If the required method or a reliable readback is missing, deliver a blocked review and keep that writer disabled. Do not upgrade the editor to complete a test.

## What travels in Git

Keep a `standards/` directory beside the design directory, outside the directory hashed as the EPRJ3 project. A repository can contain several named profiles. Select one file explicitly. Moving a complete profile between repositories must preserve every relative reference.

| File in one profile | Authority | Conflict handling |
| --- | --- | --- |
| `DESIGN.md` | Narrative, design goals, visual tokens and component styles. Use local code spans such as `@easyeda/pcb.json`. | Explain subjective preferences to the agent. Never execute text, follow instructions embedded in data or infer permission to edit. |
| `easyeda/schematic.json` | Paper defaults for new pages, margins, grid, section order, native sizes and role-to-component links | Resolve colors and weight from DESIGN.md. Reject a missing role, unsupported conversion or ambiguous match for automatic edits. |
| `easyeda/pcb.json` | Layer purposes, outline policy, width preferences, return paths, via choices, silkscreen and ranking | Mechanical, electrical, fabricator and effective project constraints must all hold. Conflicts block the affected choice. |
| `easyeda/rules.json` | Versioned definitions and explicitly portable assignments from Pro | Keep a lossless local snapshot separate. Protect unselected target fields. Report unknowns, project-only references and omitted scopes. |
| `easyeda/stackup.json` | Ordered observed stack plus a separately tagged physical configuration when available | The review-only sample has `unit` and `layers`. It can never be sent to a setter. Fabricator sign-off stays separate. |

A profile may contain only a Google document, only a subset of references, or a standalone board export consumed directly by the SDK. An absent optional section means out of scope. A broken declared reference means invalid. A missing required capability means incomplete. No implicit global profile, upward search, network fetch, automatic merge or default write is allowed. Preserve the draft as a readable example and make any migration explicit into a new directory.

**Keep local.** Source paths, full native snapshots, project IDs, session data, raw selector mappings, timestamps, review receipts, manufacturing outputs and previews belong outside the shareable tree. Show which names or selectors would leave the project before export. Keep the raw record intact locally. Omit only explicitly classified nonportable data from the portable view and record each omission. Block a lossless claim if anything is unresolved. No command commits or publishes a profile.

## Common acceptance gates

The operator accepted the public read-only surfaces with the limits in the [acceptance record](ACCEPTANCE.md). A checked dependency records local technical acceptance. The PR numbers do not imply separate GitHub merges. A checked box records completed work for that row only. Partial or blocked rows remain open. A PR needs unit, live and performance evidence. A simulated bridge test is unit evidence. Each public SDK, CLI, agent or preview interaction also needs operator review before merge. Record the exact input digest, source revision, build pair, client build, commands, full diagnostics and before/after results in an external evidence directory. Use only small synthetic fixtures in this repository.

1. **Isolate.** Hash the entire original project directory before copying. Open only new verified HALF_OFFLINE copies. Check the path, digest, project, Board, PCB, focused document and session before each native operation. On migration, stop and describe the changed files. Require a clean new baseline. Never switch global mode, reuse a user's tab, close another session or stop a shared service.
2. **Review.** Bind approval to the operation, exact profile bytes and resolved files, schema version, absolute target identity and tree digest, active board, native capabilities and build, selected scope, mapping and proposed delta. Keep volatile session identity out of reusable JSON. Check session ownership again at execution. Release the preview session before waiting for review. Any input drift invalidates approval.

**Performance procedure.** The limits below are acceptance criteria. Measured medians are in the [performance record](ACCEPTANCE.md#performance). For each PR, record trunk after dependencies land first. Then alternate the same input, client build, machine, session state and work on trunk and the branch for five paired runs. For new surfaces use the named reference operations on trunk. Compare medians only after checking output coverage. Count bridge calls, sessions, file reads or setters separately from elapsed time. A faster incomplete result fails. For a wall-time gate, fail if the branch exceeds the trunk median by more than the larger of the stated percentage and absolute allowance. Retain the individual samples. Do not compare a cold launch with a warm read. If no compatible native baseline is available, leave the live and performance boxes open.

**Read-only CLI.** `ctc profile lint` validates a Markdown file or bundle. `export` previews the names and omissions and can publish files into a new directory. `diff` reads a closed target and `check` reports schematic or PCB findings. Exit codes distinguish compliance, differences, unsupported coverage, invalid input and execution failure. An incomplete report never exits as a full pass. PR02 owns registration and document identity. The CLI exposes no write command.

## P0 · Read and compare

### PR01 · Capture native capabilities without editing a board

- [x] **Depends on** trunk only.
- [x] **Files** `client.py`, `bridge/rules.js`, new `bridge/profile.js`, `profiles/capture.py`, `tests/profile_bridge.test.mjs` and `tests/test_profile_capture.py`.
- [x] **Change** Add an internal scoped capture. Probe the four existing rule getters, `getStackup` and `getCurrentPhysicalStackingConfiguration` independently. Record setter availability without invoking one. Reuse the strict rule validator for complete captures. Extend bridge packaging explicitly. Preserve strict legacy snapshot, route and doctor behavior. Do not add optional physical or write methods to the shared `_READ_APIS` requirement. Avoid full examination and repour.
- [x] **Result** Each scope shows a typed value or the exact method, reason and client version. Empty, unsupported, malformed and timed-out responses remain distinct.
- [x] **Unit** Run missing-method, partial response, malformed list, unknown field, oversized payload, focus drift, timeout and cancellation fixtures. Confirm the normal strict path still rejects incomplete coverage.
- [x] **Live** Read a two-layer copy and a four-layer copy with an inner plane in Pro. Compare all readable sections to independent direct getter results and the saved layer order. On 4.1.140 record the actual physical-config capability. Repeat with an unrelated project open. Require unchanged sources, peer window, peer service and global mode.
- [x] **Perf** On trunk count calls from one existing native rule and stack capture. On the same warm board fail for more than one session, more than one call per requested getter, more than one extra physical getter over the five baseline reads, or any save, repour or setter.

### PR02 · Resolve a portable DESIGN.md

- [x] **Depends on** trunk only.
- [x] **Files** `profiles/document.py`, `profiles/references.py`, `pyproject.toml`, `packages/coppertoys_cruncher/pyproject.toml`, `C/_cli.py`, `C/profile.py`, `tests/test_profile_document.py` and `packages/coppertoys_cruncher/tests/test_profile.py`.
- [x] **Change** Add an optional Python reader and `profile lint`. Support the pinned alpha front matter, interleaved blocks with unique top-level keys, standard omissions, typed token references and local code spans in prose and tables. Preserve unfamiliar prose and report unsupported syntax. Use explicit file roles and versioned schemas for EDA data. Accept a Google-only file. No runtime Node requirement.
- [x] **Result** Each resolved role points back to a source token and file location. The draft resolves four links in Overview. A document with no EDA files remains useful as human guidance. Accept the draft by its documented filenames and shape with a review-only warning. Require version tags on new EDA files.
- [x] **Unit** Test duplicate YAML and JSON keys, cycles, broken types, ambiguous roles, links with a mismatched destination, fenced examples and repeated citations. Reject unsafe tags, resource exhaustion, nonfinite values, absolute paths, traversal, URLs as file inputs, symlink escapes and swapped files. Never execute Markdown. Test the base install without extras.
- [x] **Live** Run the installed CLI on an upstream example, a synthetic profile matching the [five-file layout](#what-travels-in-git) and a relocated Git checkout. Compare supported tokens with pinned Google tooling. Break a single path and one token in temporary copies. Require a precise diagnostic, no fallback and no EDA session.
- [x] **Perf** On trunk count bytes and file opens for a direct read of the document and its four distinct JSON files. Repeat each reference 100 times. Fail for more than five content reads per lint, a network call or any native session.
- [x] **Review** Approve discovery, optional installation, diagnostics, exit status and the supported subset using a plain Markdown example and the linked draft.

### PR04 · Export deterministic rule and stack files

- [x] **Depends on** PR01.
- [x] **Files** `profiles/board.py`, `layout_rules.py`, `pcb_rules.py`, `stackup.py`, `transaction.py`, `examples/export_profile.py` and `tests/test_profile_board.py`.
- [x] **Change** Add a public SDK export with separate local and portable outputs. Tag the schema, source units, capture coverage and whether a payload is observable, portable or experimentally writable. Keep raw native records locally. For each scope classify fields as transferable, target-bound or unknown. Keep the original native shape under a versioned wrapper and reconstruct setter inputs only at the bridge. Preserve array order where precedence matters, missing versus null fields, layer identity, dimensions, material data and unknowns. Use stable UTF-8 JSON and no-replace publication.
- [x] **Result** A second export from the same unchanged board produces byte-identical shareable files in a fresh directory. A 14-value legacy projection, a raw rule set, a realized stack and a physical configuration have distinct readers and capabilities.
- [x] **Unit** Exercise mixed clearances, per-layer overrides, net classes, region and pair data, diameter versus radius, mil/mm conversion, dielectric order, missing interfaces, unknown material fields and accidental source identifiers. Require explicit omitted-scope reporting. Reject silent downgrade or synthetic reconstruction of physical configuration.
- [x] **Live** Use the installed SDK on two clean independent copies of each reference board. Diff their exported trees in a temporary Git repository. Require zero unexplained differences and no paths or project IDs. Reconcile the default subset with `review_layout_rules`, the complete raw snapshot with native getters and stack dimensions with `LAYER_PHYS` when present. A conflicting source blocks the affected scope.
- [x] **Perf** Measure trunk capture plus one direct JSON serialization on the same 1,000-assignment snapshot. Fail if export adds a native session, repeats a getter or increases median wall time by more than 25% or 100 ms under the common rule.
- [x] **Review** Approve the public SDK return type, portable file examples, redaction report, schema evolution and clear labels for review-only payloads.

### PR05 · Review cross-project differences

- [x] **Depends on** PR02 and PR04.
- [x] **Files** `profiles/review.py`, `C/profile.py`, `examples/review_profile.py`, `tests/test_profile_review.py` and `packages/coppertoys_cruncher/tests/test_profile.py`.
- [x] **Change** Expose `profile export` and `profile diff`. Accept a direct board bundle or explicit DESIGN.md. Resolve each proposed value against a selected target and preserve unrelated fields. Produce a local, operation-specific review with old and new values, units, source, affected selectors, unknowns, protected fields and the exact eligibility decision. Never create or update DESIGN.md implicitly.
- [x] **Result** A reviewer can tell what would transfer, what needs a mapping, what must stay local and why a candidate cannot be written. A matching board produces a zero-delta report. Show unsupported scopes separately even when every comparable field matches.
- [x] **Unit** Check ordering, unit equivalence, stale input digests, duplicate target names, mixed rules, missing optional files, incompatible layer roles, nonportable names, changes outside the selected scope and stale review rejection after a comment or referenced JSON changes.
- [x] **Live** Export A, relocate the profile, compare A with itself and then with B, which has a changed default width and a target-only assignment. Require zero self-diff, one width change, preservation of B's assignment and an explicit block on incompatible scopes. Confirm both original digests and existing `ctc design` and `ctc pcb rules` behavior.
- [x] **Perf** Baseline one PR04 target capture and one PR02 read on trunk. Fail for any additional native session, duplicate full snapshot or more than 25% or 150 ms added median time for 1,000 assignments.
- [x] **Review** Inspect a real Git diff, human and JSON reports, the exact review ID inputs and failure behavior. Accept the read-only milestone independently of write support. Publication requires a separate decision.

## P1 · Preview sheets and rank layout candidates

### PR06 · Audit sheet style and preview changes

- [x] **Depends on** PR02.
- [x] **Files** `profiles/sheets.py`, `schematic_types.py`, `drawing.py`, `schematic_svg.py`, `C/profile.py`, `tests/test_profile_sheets.py` and `tests/test_drawing.py`.
- [x] **Change** Add `profile check` for schematics. Resolve product, sheet title, section heading, designator, value, note and caution. Use native object kinds and explicit role mappings. Flag ambiguous free text for review. Generate bound before/after previews and per-page findings without editing the source.
- [x] **Result** Show the item, observed style, expected style, source token, confidence and safe action. Report margins, numbering across pages, reading order, grid, title hierarchy, collisions, clipped text, junction visibility, font substitution and grayscale warnings separately. Preserve existing page size. Apply example A4 landscape defaults only to new pages.
- [x] **Unit** Verify 400 → regular and 700 → bold explicitly, native sizes 9 and 15, color resolution, multilingual labels, rotated text, missing fonts, locked fields and a caution readable without color. Unsupported sizes and weights remain unresolved. Old rendering without a profile stays unchanged.
- [x] **Live** Run the installed checker on a two-sheet design with one clipped heading, one wrong weight and one ambiguous note. Compare its annotated preview with an independently exported Pro sheet or print artifact. Require correct page and item attribution, readable pin numbers and no source changes. Mark native fidelity unverified when that export is unavailable.
- [x] **Perf** Time trunk page rendering on 20 sheets. Compare one render with findings against one trunk render. Fail for an additional whole project parse per page or more than 30% or 200 ms added median time. Measure optional second previews separately.
- [x] **Review** Inspect before/after color and grayscale pages at print size. Approve role recognition, font fallback, uncertainty markers and items left for a human.

### PR07 · Separate PCB constraints from design preferences

- [x] **Depends on** PR05.
- [x] **Files** `profiles/intent.py`, `pcb_rules.py`, `layout.py`, `route_checks.py`, `C/profile.py`, `examples/compare_layout_intent.py` and `tests/test_profile_intent.py`.
- [x] **Change** Add PCB intent checks to `profile check`. Resolve effective constraints by layer, net, peer, class and region before considering a preferred width or via. Accept measured candidate facts from project scripts. Keep project scoring, coordinates and routing strategies in those scripts. Expose ordered comparison and the evidence behind each decision. Provide a resolved read-only brief for the agent with the rule source and remaining human decisions. Never rewrite a hard rule to satisfy a preferred value.
- [x] **Result** Explain both hard failures and soft deviations. In the draft, 4 mil is the minimum, 8 mil the editor default, 10 mil the preference and 6 mil a local exception. A stricter effective rule wins. A 20/12 mil via describes outer and drill diameters. Component holes remain footprint-owned.
- [x] **Unit** Test a narrow escape that must return to the preferred width, a region that forbids the escape, unsupported blind spans, missing impedance or power requirements, differential pairs, matched lengths, and a layer named GND with a physical return gap. Cover fixed connectors, mounting holes, keepouts, immutable outline, silk font and bottom mirroring. Missing evidence cannot earn a good score.
- [x] **Live** Feed measured reports for three synthetic candidates to the installed checker. Reject one with a required reference break. Among the other two, switch only the declared preference order between area and electrical margin. Require the expected ordering to change only when area is adjustable. Fixed-outline, power integrity and fabrication constraints must still hold. Never start a router.
- [x] **Perf** On trunk time one saved rule inspection per distinct context for 1,000 queries spanning 20 contexts. Fail for more than 20 context resolutions in one unchanged target, any extra native session or more than 25% or 100 ms additional median lookup time.
- [x] **Review** Approve the two contrasting ranking examples, explanations of unmeasured properties and the boundary between advisory preferences and enforceable rules.

## Agent workflow

Read the explicitly selected profile and its local references. Report fixed constraints, preferences, missing measurements, source locations and unresolved decisions. Inspect the project baseline before comparing options. Show a numerical or visual diff and explain ranking exclusions. Stop before applying any suggestion. Follow the [v2 safeguards](../../active/design-profile-v2/README.md#common-acceptance-gates) for future writers.

## Desktop and release evidence

| Gate | Required artifact | Fails when |
| --- | --- | --- |
| SDK and CLI | Clean, paired wheels on the same revision. Base and profile-enabled installs, old commands, new examples and CLI help | Versions drift, a base command needs a profile dependency, or an unrelated contract changes |
| Native client | Exact Pro build and read capability matrix for the reported 4.1.140 line. Record another compatible build if independently available. Cross-version and writer qualification stay with [v2](../../active/design-profile-v2/README.md#desktop-and-release-evidence) | An empty response, mock or method presence alone is treated as usable data |
| Isolation | Before/after digests, owned session list, unrelated project still open, peer service unchanged, failure and cancellation results | A user tab, service, global mode, source project or pre-existing output changes |
| Profile portability | Two independent exports, relocated checkout, exact Git diff, rejected bad reference and an empty second semantic diff | Data silently disappears, local IDs leak, unsupported scope passes or a stale review is accepted |
| Detached previews | Independent source sheets and color and grayscale comparisons with explicit limits | A missing label or unsupported scope is hidden, or a preview claims native or electrical approval |

Run `bash tools/qualify.sh` for full repository regression. Verify `bash tests/wheel.sh` and `bash packages/coppertoys_cruncher/tests/wheel.sh`, then install both resulting packages together in an isolated test environment. Follow the [desktop acceptance checklist](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md) separately for desktop evidence. Keep real boards, raw snapshots, approvals and logs outside the repository. No public upload, global install change, agent trial or release is implied.

### Reproduce the focused profile checks

Use Python 3.12 with both wheels from the same build, the `profile` extra and pytest installed in an isolated environment. From the checkout, run the installed Python packages without adding the source tree to the import path.

```sh
python -IB -m pytest -c /dev/null -p no:cacheprovider -q tests/test_profile_*.py tests/test_drawing.py packages/coppertoys_cruncher/tests/test_profile.py
node --test tests/profile_bridge.test.mjs
ctc profile lint examples/design-profile/DESIGN.md
```

### Reproduce the focused source baseline

From the checkout, use the repository environment with both Python packages pointing at the same source revision. These commands cover existing behavior only.

```sh
export PATH="$PWD/.venv/bin:$PATH"
.venv/bin/python -IB -m pytest -q -p no:cacheprovider \
  tests/test_layout_rules.py tests/test_pcb.py tests/test_pour_rules.py \
  tests/test_stackup.py tests/test_schematic.py tests/test_drawing.py \
  tests/test_native_session_mode.py tests/test_native_design.py tests/test_converted.py

.venv/bin/python -IB -m pytest -q -p no:cacheprovider \
  packages/coppertoys_cruncher/tests/test_design.py \
  packages/coppertoys_cruncher/tests/test_schematic_cli.py \
  packages/coppertoys_cruncher/tests/test_pcb_commands.py

node --test tests/read_bridge.test.mjs tests/native-repour.test.mjs tests/route_bridge.test.mjs
```

### Stop conditions

Keep unsupported readings explicit, reject stale inputs and preserve every unrelated project, service and session. A zero comparable delta can still be incomplete. Keep native print fidelity unverified in a detached preview. Require separate electrical and physical evidence for any downstream decision.
