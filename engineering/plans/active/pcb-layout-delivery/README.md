# PCB layout and delivery, phases 10 to 13

**Implementation reviewed · 2026-12-30 · Baseline `e218888` · Live qualification in progress**

A designer should be able to identify which manufacturing files match a board, inspect a placement bottleneck before routing, check a circuit requirement against real copper and tell which conclusions need revisiting after a change. Each operation works independently. The designer chooses the layout, methods, tradeoffs and deliverables.

## Landing order and dependencies

These identifiers describe independently reviewable units in landing order. Read each row as the direct dependency graph. A row marked `main` has no earlier implementation prerequisite. The worktree integrates all units. Recheck shared files if splitting changes for review. There is no run-time phase order.

| Priority | Unit and verification checklist | Depends on | Main edit boundary | Owner reviews before merge |
| --- | --- | --- | --- | --- |
| P0 | [10A. Four-layer artwork](stages.md#10a-four-layer-artwork) | main | `artwork.py`, `delivery.py`, `inspection.py` | New strict scope and rejection rules |
| P0 | [10B. Printed legends](stages.md#10b-printed-legends) | main | `_legend.py`, `delivery.py`, `fab/typeface.py` | Physical reading side and unverified glyphs |
| P0 | [10C. Process agreement](stages.md#10c-process-agreement) | main | `profiles/process.py`, `dfm.py` | Conflicts, missing data and process applicability |
| P0 | [10D. Delivery coverage](stages.md#10d-delivery-coverage) | 10A, 10B, 10C | `_delivery_summary.py`, `_assessment.py` | Requested checks, evidence and omissions |
| P0 | [10E. Manufacturing package](stages.md#10e-manufacturing-package) | 10A, 10B | Cruncher `production.py` | Explicit export opt-in and verification |
| P1 | [11A. Placement clearances](stages.md#11a-placement-clearances) | main | `planning/channels.py`, `planning/_space.py` | Meaning of a section measurement |
| P1 | [11B. Candidate comparison](stages.md#11b-candidate-comparison) | 11A | `examples/`, placement references | How to present competing demands |
| P2 | [12A. Circuit requirements](stages.md#12a-circuit-requirements) | main | `profiles/requirements.py` | Endpoint identity and requirement sources |
| P2 | [12B. Measured results](stages.md#12b-measured-results) | 12A | `_requirement_measurements.py`, `quality.py` | Measurements, assertions and unsupported claims |
| P3 | [13A. Revision differences](stages.md#13a-revision-differences) | main | `_revision.py`, `easyeda_design.py` | Supported revision pairs and ambiguity |
| P3 | [13B. Change impact](stages.md#13b-change-impact) | 13A, 10D, 11B, 12B | `_impact.py`, `inspection.py` and examples | Reasons to recheck or seek a new decision |

[Architecture and interfaces](architecture.md) describes the technical choices. [Stage checklists](stages.md) specify allowed files, observable results and failure cases. [Verification](verification.md) defines the measurements, project copies and exit criteria. The [acceptance record](verification.md#acceptance-record) lists the integrated wheel identities and remaining limits.

## Approved design decisions

1. **Qualify a narrow four-layer path first.** Keep two-layer defaults. Add explicit four-layer opt-in for physically ordered positive signal layers and supported through drills. Keep unsupported plane encodings and via spans blocked. Require separate negative and positive manufacturing controls before enabling export. An export verifies package consistency within its declared scope. It grants no fabrication approval.
2. **Keep process limits and circuit evidence separate from design targets.** Use the existing Design Profile for intent. Pass a selected process revision, assembly variant, endpoint bindings and evidence as optional SDK inputs. Keep starter files, decision hashes and existing CLI output stable. Add a persistent profile field only after repeated use demonstrates a missing shared setting.
3. **Leave layout and change decisions with the designer.** Measure requested sections before routing. Keep candidate selection and exceptions local. Report change impact read-only. Preserve the existing placement decision and edit boundaries. Automatic propagation into a routed design would require a separate proposal and native qualification.

## What each priority delivers

| Phase | Result the owner can inspect | Limit |
| --- | --- | --- |
| 10 | An opt-in four-layer member review, a physical legend check and a list of outstanding evidence | Four-layer publication awaits B4. Supplier acceptance remains separate. |
| 11 | Comparable unrouted placements with measured restrictions and explicit assumptions | No claim that the board will route |
| 12 | Check results tied to selected pads, paths, requirements and fitted parts | No automatic inference of circuit function or compliance |
| 13 | A revision comparison with reasons to repeat specific work | No write access or transfer of old receipts to a new revision |

Keep the [single Skill entry](../../../../src/py/coppertoys/skills/coppertoys/SKILL.md) and update the nearest reference and runnable example with each change. Preserve narrow inspections without a profile. No prescribed routing sequence, global layout score, compulsory 22-step process or blanket new approval prompt. No changes to editor scheduling. [Phase 9C](../pcb-review-evidence/acceptance.md) still depends on independent reproduction.

## Evidence still needed

The SDK can review supported four-layer artwork. Cruncher refuses four-layer export and verification until an independent positive B4 qualifies. The two-layer package passed repeat export and verification. The [fixture list](verification.md#live-fixtures-and-independent-expectations) describes the remaining supplier, printed legend, mechanical, second circuit and revision controls. No order, publication, new agent trial or change to a user project took place.

## Review state

- [x] Owner approved all three decisions and authorized implementation.
- [ ] Each unit has its regression, live, performance and owner evidence in the [acceptance record](verification.md#acceptance-record).
- [x] Both installed packages pass integration checks on the final tree. Document remaining engineering and physical evidence separately.

The implementation spans all four phases. Four-layer publication still requires independent qualification. Keep this plan active until the remaining live and owner checks close.
