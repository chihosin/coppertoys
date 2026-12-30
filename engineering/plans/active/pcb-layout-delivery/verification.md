# Verification and acceptance record

## Planning evidence

The repository and managed Main 14.1 both reported `e218888`. The planning probe used the installed SDK on an externally archived four-layer job. It verified archive member inputs against the stored inventory, matched the restored project digest, Board and PCB, and rechecked the directory after reading. No editor session ran. No production source or project data changed.

| Observation | Decision | Limit |
| --- | --- | --- |
| The native DRC and connection checks passed. The independent board text inventory reported no missing entries. The film review still located a top legend opening conflict. | Keep native, inventory and physical results separate. | The inventory alone cannot identify a mirror or establish readability. |
| The physical order was `(1, 15, 16, 2)`. The installed inner reader returned both inner IDs. The strict selector's outer and outline specification table lacked `G1` and `G2`. Strict review stopped at the stack guard. | Share the ordinal mapping and qualify the whole path through the package. | The lookup gap was inspected independently. The existing guard prevented execution beyond it. The job is a negative control. |
| A short projection retained the refusal and resolved a pointer to the overlap. A list of successful checks omitted both. The detailed report retained full geometry. | Offer a compact view of existing measurements, with pointers. | The shape comparison measured neither latency nor agent performance. |
| `LayoutRules.signal_channel_mm()` already calculates the outer clearances. The default 5 mil trace and two 6 mil clearances require 17 mil, or 0.4318 mm. | Measure free intervals and identify blockers. Reuse width arithmetic. | This example concerns one uniform rule set. It establishes no fabrication limit. |

The replay retained drill parser warnings about the location of `G90`. These warnings did not stop readback. The inspection did not qualify a fabrication service. Raw project files, replay code, receipts, logs and machine-specific paths remain outside Git.

For the baseline below, run from the repository root under Bash with the [development environment](../../../../CONTRIBUTING.md#regression-checks). The first invocation passed 435 SDK cases. The second passed 13 Cruncher cases with both source roots explicit. These are existing targeted checks only.

```bash
.venv/bin/python -IB -m pytest -q -p no:cacheprovider tests/test_{artwork,delivery_contract,native_films,inspection_copper,board_review,dfm,assembly,stackup,access_review,design_planning,planning_geometry,layout_rules,placement_review,pcb_planning,quality_inspection,profile_intent,profile_equivalence,profile_review,profile_document,design_edits,route_checks,pcb,profile_selectors,safe_edits,native_explanation}.py
.venv/bin/python -IB -m pytest -q -p no:cacheprovider -o "pythonpath=$PWD/src/py $PWD/packages/coppertoys_cruncher/src/py" packages/coppertoys_cruncher/tests/test_{production,profile}.py
```

The six source groups below also passed separately. They overlap the baseline. The checkout virtual environment had a Cruncher launcher pointing to an obsolete interpreter, so three assembly subprocess cases failed to start. Group W now uses both wheels in a fresh environment. With that arrangement, all 16 workflow cases and 11 installed inspection cases passed. Do not add overlapping group counts.

## Regression groups for implementation

Include the new positive and negative cases in the corresponding group. Keep SDK and Cruncher test imports separate. The filenames below identify the existing minimum controls.

```bash
# M. Artwork, stack order, process and assembly
python -IB -m pytest -q -p no:cacheprovider tests/test_{artwork,delivery_contract,native_films,inspection_copper,native_explanation,dfm,assembly,stackup,fab_view,fab_files}.py
# R. Local review and projections
python -IB -m pytest -q -p no:cacheprovider tests/test_{board_review,review_view,routing_review,copper_review,quality_inspection}.py
# P. Profiles and placement consent
python -IB -m pytest -q -p no:cacheprovider tests/test_{layout_rules,pcb_planning,placement_review,profile_intent,profile_review,profile_document,profile_selectors,profile_board}.py
# G. Planning and assembly geometry
python -IB -m pytest -q -p no:cacheprovider tests/test_{access_review,design_planning,planning_geometry,layout_rules,quality_inspection,board_placement}.py
# I. Circuit paths and identity
python -IB -m pytest -q -p no:cacheprovider tests/test_{schematic,converted,profile_equivalence,access_review,quality_inspection,route_checks}.py
# E. Revision comparisons and protected edits
python -IB -m pytest -q -p no:cacheprovider tests/test_{pcb,design_edits,safe_edits,profile_equivalence,profile_selectors,refill_session,placement_review}.py
# W. Downstream workflow with executable entry points from the candidate wheels
(
    set -eu
    root="$PWD"
    work="$(mktemp -d)"
    uv build --no-sources --wheel --out-dir "$work/dist" .
    uv build --no-sources --wheel --out-dir "$work/dist" packages/coppertoys_cruncher
    cd "$work"
    uv venv --python 3.12 --no-project env
    py="$work/env/bin/python"
    uv pip install --python "$py" dist/*.whl pytest "coppertoys-cruncher[profile]" "coppertoys[films]" --find-links dist
    uv pip check --python "$py"
    PATH="" "$py" -IB -m pytest -c /dev/null -p no:cacheprovider -q -rs "$root"/packages/coppertoys_cruncher/tests/test_{production,profile,assembly_cli}.py
    PATH="" "$py" -IB -m pytest -c /dev/null -p no:cacheprovider -q -rs "$root/tests/test_installed_inspection.py"
)
```

Run W whenever a public SDK change affects Cruncher. Test the SDK and downstream wheels together outside the checkout using [SDK wheel checks](../../../../tests/wheel.sh) and [Cruncher wheel checks](../../../../packages/coppertoys_cruncher/tests/wheel.sh). Exercise `tests/test_installed_inspection.py` in the installed environment. Check both base installation imports and required extras. Add `typeface` to the installed SDK extras for physical glyph tests and `production` where required. Preserve a separate negative control without those extras. Compare help, stdout, stderr, exit codes, exception types, reruns and rejected writes against the immediate baseline.

For each public change, run the revised example against the installed SDK. Follow the nearest Skill reference to the example. Verify that a local inspection still works without another task's profile, the desktop, a solver or unrelated approvals wherever it did before. A documentation walkthrough does not demonstrate autonomous agent behavior. New blind trials require separate authorization.

## Live fixtures and independent expectations

Choose independent real projects before inspecting candidate output. These are roles, not claims that the inputs are already available. A prior failing sample can demonstrate a regression. It cannot be the only qualification board. Use public synthetic examples for small controlled perturbations and never publish private fixture names, photos, logs or receipts. The dense 10D case must include per-layer findings on B4 and per-object process results on F4. Pin the selected fixtures and full reports before tuning the projection.

| Role | Prerequisite | Independent evidence |
| --- | --- | --- |
| B2 | Known two-layer project with a valid strict result | Archived exact member set, original tolerances, native exports and production verification |
| B4 | Unrelated four-layer board with positive inner signal layers, complete physical stack, distinct inner features, through drills and a separate negative case | Editor layer order, CAM layers with preselected features, measured drills, assembly records and an independent reopen |
| L | Actual board with supported asymmetric text at multiple angles on both faces, exact static font and approved comparison limit | Label expectations prepared separately, original outlines, cropped film and flipped physical view |
| F4 | Four-layer order configuration with a traceable process revision, assembly plan and supplier-specific limits | Human comparison of service, material, finish, thickness, layer weights, exceptions and actual variant. Leave unavailable parameters unresolved. |
| U | Unrouted design with a fixed connector, dense escapes, a pair, overlapping reservations and assembly constraints | Dimensions from mechanical and pad drawings, manual cut calculations, fitted envelope and a control with different priorities |
| C | Schematic, repeated or ambiguous endpoints, routed paths and known population | Independent pin map, designer-selected requirements, endpoints, reference layers and path annotations. Include a second product family. |
| H | Two identified revision pairs, one affecting a connector and one affecting only a marking, plus an external variant change | Original change request, independent record inventory, full native comparison and repeated relevant manufacturing checks |

Record the **entire directory digest first**. Use fresh local HALF_OFFLINE copies for native activity. Follow [desktop acceptance](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md). Match path, project, session, Board, PCB and digest. Stop on mismatch. Preserve the initial failure and cleanup status. Never edit a source folder, online project or user window. Release only acquired sessions. Refuse stale rule records, edited receipts or unrelated exports. Record unexpected editor rewrites as blocked evidence.

Where a real positive cannot be obtained, record what is missing and keep the gate open. A deliberately damaged archive tests rejection. To test downstream geometry independently, use controlled synthetic inputs with matching test receipts or a separately authorized new native export. Never relabel a tampered bundle as authentic.

## Performance and regression protocol

For every PR, first measure the immediate trunk revision on the same machine with the same installed dependencies and fixture digests. Record the change under test and the rejection threshold in [the unit checklist](stages.md). These are proposed budgets. They are not measurements of unimplemented features.

- For a new API, use a local driver over the named existing operations on trunk. It must consume the same inputs and request the same geometry or report families. For a new projection compare its output with the fully materialized reports it summarizes. For a previously rejected request, use the supported suboperations as the work baseline and keep the refusal as a separate compatibility check.
- Count work using a temporary external probe around the actual graph, parser, spatial index, geometry, hashing, session or file operations named by that unit. Include exceptional paths. Check the resulting IDs, objects, measurements and complete output inventory before accepting any count. Never count an early failure as an improvement. Record the identifiers of the traced functions with the results.
- Where a direct end-to-end comparison exists, warm both installations and alternate at least five runs each. Record median, range, failures, peak output bytes and the dominant operation. Report cold and warm caches separately. Investigate a repeatable median regression over 10% on unchanged paths. Reject it if it exceeds run-to-run variation on a second paired series. Mark unstable or unequal workloads inconclusive. No speed claim follows from a call count.
- Count UTF-8 JSON bytes with `json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")`. Compare complete, parseable responses. A bounded projection limits examples, never outstanding families. The 10D size budget applies to dense evidence only. These measurements do not estimate model tokens.

## Acceptance record

Use the recorded wheel identities until a candidate commit exists. Keep private project data, receipts, captures, scripts and operator logs outside Git.

| PR | Revision and controls | Unit | Live | Performance | Owner and remaining limits |
| --- | --- | --- | --- | --- | --- |
| Planning | `e218888` | Existing baseline above | Offline archive replay only | No implementation measured | Three decisions approved |

### Integrated candidate · 2026-12-30

The owner approved the three design decisions. The evidence below covers the integrated candidate tested before commit against `e21888842f589fb93f473d774656d9398636f51f`. The row identifiers are review units, not published pull requests. The private ledger key is `layout-impl-e218888`. Relative names in this section refer to that ledger. Each final build was installed in isolation. Both packages identify as 0.6.0. Use these SHA-256 values to distinguish their contents from other builds.

| Wheel | SHA-256 |
| --- | --- |
| SDK | `e3eefc85da2f7be82c0371b72c633088496611a6200d5a389c9b9b203956ea11` |
| Cruncher | `ec6edd6e4d7cb50542e8295b51ccc9527c9a3d3c28f0a90c0144c5ef9ab337c8` |

`bash tools/qualify.sh` passed on the integrated code. See `qualify-4.log` for 1,983 SDK cases, six subtests, 159 Cruncher cases, 71 JavaScript cases, contracts, distribution checks, both solver packages and the documentation check. During integration the documentation check exposed a shell example that hid its options from the parser. Expanding the command and giving it a numeric example fixed it. Group W passed again in the two-wheel installation with typeface support, 33 workflow and 11 installed inspection cases. These sets overlap. The changed examples ran against installed code. A final documentation pass after updating this plan checked 107 documents, 1,127 links and 264 CLI examples. No shared protocol, default profile, approval format or desktop scheduling change was required.

| Unit | Regression and independent control | Measured work | Outstanding acceptance |
| --- | --- | --- | --- |
| 10A | M, W and four-layer tests. The nonconsecutive stack `1,19,15,2` returned eight files. Swapped inner artwork, contradictory file roles, polarity and blind drill declarations refused. B2 matched Main. | One read per selected member and one additional parse per inner member in the synthetic control. | No supported positive B4 with a complete reopen and independent CAM proof. |
| 10B | M, R and printed legend cases. The asymmetric bottom glyph failed when reflected even at 0.05 minimum IoU. Stale native pose, font and duplicate targets rejected. Symmetry yields no direction claim. | On three synthetic strings, three targets, six orientation overlaps, one parse per face and zero capture calls. | L with a supported physical font and agreed limit on both faces. The archived job uses an unsupported default font. |
| 10C | M, P and process comparisons. An unavailable saved width no longer hides a known native conflict. A spacing-only selector no longer suppresses a width failure. | Agreement invoked neither DFM nor native acquisition in the recorded four-layer replay. | F4 with a traceable supplier service, material and order options. |
| 10D | M, P, R and delivery summaries. The negative control retains the measured overlap, missing receipt and reopen, unresolved lettering and independent process results. Omitted reports stay open. Wrong receipt and variant identities refused. | 4,463 bytes vs 195,923 for all four reports, seven requested families and zero geometry or editor calls in each of five checks. | Repeat the complete comparison on qualifying B4 and F4. |
| 10E | M and W. B2 export, verify, repeat, changed table rejection and exact file inventory passed. Synthetic four-layer routines run only behind a test override. Normal calls refuse four layers before creating output. | One strict pass per export or verification in the control. See the paired B2 runs below. | Four-layer export and verification remain disabled. No B4 production timing. |
| 11A | G and channel checks. Twenty-five cuts matched independent dimensions and baseline hit IDs. The permitted in-memory shift increased one margin by 0.20 mm while reducing another by 0.20 mm. Two disjoint openings each failed the demand. | One index per batch, five queries, zero routing, copper creation or editor calls. | Engineering review of the measured sections. |
| 11B | G and P. Two competing options remained visible. Cases covered a dominated option, changed demand, off-board pose, full plug sweep and missing height. | One section evaluation per distinct pose and demand set. Repeated poses reused the result. | The unrelated control is a mechanical projection. A fitted envelope on an unrelated original unrouted product remains open. |
| 12A | I, P and bindings. Nine independent pin identities, two roles on one rail, a differential pair and a missing bypass mapping checked against C. Duplicate physical references preserve unresolved evidence. | One graph and four rule queries on both eight and sixteen requests. | Owner review of selector and source semantics. |
| 12B | I, P and R. C agreed with traced length 1.257859 mm, skew 0.370344 mm and bypass supply 1.473190 mm. Width failure and missing reference coexist. A second saved control measured 14.017706 mm including a via. | One board, four path groups and six metric evaluations for both batch sizes. No additional editor session. | A different product with an independently reopened pair or bypass. |
| 13A | E and P. The connector pair retained terminal changes. The mixed marking and paste case preserved both kinds. Unsaved in-memory edits, unrelated projects and exchanged receipts refused. | The simple synthetic control added one record scan per side. Streams with historical deletions can require a second decode to prove active identities. | Measure that fallback separately. Obtain a pure marking change with independent native receipts. |
| 13B | E, I, P and M. Eleven revision observations passed. All 32 changed fill references matched the parent layer and net. A variant-only change required fresh assembly checks. Unchanged replay retained current failures and issued no approval. | One consumer index per comparison. Five paired replays on 534 changes and unchanged data made no geometry, DFM, route or editor calls. | Full independent reinspection of the H pair, including a pure marking change. |

Implementation review remains with the owner for all units. A passing negative control confirms a refusal. It cannot qualify the corresponding positive path.

### Evidence by fixture

- **B2 and B4.** See `native/ledger.md`, `native/independent.json`, `native/installed-977zbees/success.json` and `fixtures/current.json`. Pro 4.1.148 opened only owned HALF_OFFLINE copies. Five sessions closed and all directory digests stayed fixed. The positive B2 `19bf9461fc91` retained one ERC warning, zero DRC violations, 11 native members, five plated operations, one unplated operation, three BOM parts and two machine placements. A changed placement table failed verification. B2 `5485608ea65e` retained the prior mixed-font refusal and drill-origin disagreement. No tolerance was changed. On B4 `5185174b11ce` the CopperToys native check stopped at H3 with `INCOMPLETE_DESIGN` despite zero DRC violations. It produced no passing receipt. Another archive `35499eb7c8d1` had distinct inner witnesses and independent drill and assembly counts but lacked qualifying receipts. The PLANE control remained unsupported. Final wheels replayed sealed captures offline.
- **L, F4 and C controls.** See `handoff/`, `coverage.json`, `counter/results.json` and `circuit/CONNECTED.md`. Four-layer archive `300d266321e4` retained zero DRC violations and a measured top legend opening overlap. All 77 text records matched the inventory. Neither a default font nor a substitute proved their physical reading direction. The fitted plan was derived from the archived assembly table for inspection only. The 0.10 mm mask rule and font threshold were illustrative. No vendor limit or release decision follows. The later connected-copper probe supersedes the earlier LED ground-path expectation. Four thermal spokes at a plated endpoint leave the overall path unresolved even though its three trace segments have a total length.
- **U.** See `placement/replay.PWqxjQyA`. Candidate `f2e33b869880` and the other controls were measured without routing. The final harness uses the full swept area, complete demand identities and the same boundary precision as the SDK. The earlier harness that could no longer apply its substitutions was retired.
- **H.** See `revision/results.json`, `revision-final.log` and `samples.log`. The connector comparison used `bc833f942d36` to `29433c39fe20`. The comparison starting at `ba65f2972665` also changed paste settings. Historical raw netlists and export inventories were independent checks. They do not provide current native receipts. A prior placement decision was pending. The example kept it historical.

### Matched B2 runs

The initial comparison mixed Python patch levels and cache states. It is excluded. Both installations were rebuilt with CPython 3.12.13 and identical dependencies. Each invocation started a separate CLI process. The first call was recorded separately. Five subsequent pairs alternated Main and candidate in each series. All returned the same 16,877 bytes across five output files, with no failures. Times are milliseconds, shown as median (range). See `paired-1.json`, `paired-2.json` and `paired-compiled.json`.

| Cache | Main export | Candidate export | Main verify | Candidate verify |
| --- | --- | --- | --- | --- |
| Bytecode disabled, first series | 384 (382–409) | 406 (405–431) | 384 (382–387) | 405 (403–433) |
| Bytecode disabled, repeat | 384 (379–396) | 408 (405–432) | 382 (380–404) | 405 (404–407) |
| Both precompiled | 189 (189–191) | 196 (195–200) | 189 (188–191) | 194 (194–196) |

The table measures the whole CLI. Precompiling both environments reduced the observed times. Startup and imports may explain part of that difference. The probe did not isolate them. Main ran first in each pair. The candidate medians were higher in every series, with all increases below the 10% investigation threshold. This comparison does not predict large-board throughput.

No PR can be marked complete with a missing mandatory live case, a failed control, an unmeasured budget or a pending interaction review. An independent PR may proceed on its own approved base. On a regression, keep the previously qualified behavior, isolate or revert the affected change and requalify dependent units. Do not loosen a tolerance, remove a warning or change a receipt to get a pass.

At integration, run `bash tools/qualify.sh` from the repository root with authorized manifests as applicable. Repeat the installed positive and negative package checks, compare a changed revision end to end, and independently inspect manufacturing outputs. Reuse earlier results only if the relevant code, inputs and environment still match. Separate automated evidence, owner review, supplier acceptance and physical tests. Publication, manufacture, firmware flashing and new agent trials require separate instructions.
