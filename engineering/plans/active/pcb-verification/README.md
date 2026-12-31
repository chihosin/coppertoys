# Outstanding PCB verification

The implementation records for [Help](../../completed/coppertoys-help/README.md), [output evidence](../../completed/pcb-output-evidence/README.md) and [routing style](../../completed/pcb-routing-style/README.md) cover software work. This list tracks evidence that the offline suite cannot supply.

## Desktop startup

- [ ] Complete phase 18C on an isolated host using [matrix D](../pcb-review-evidence/evidence.md#desktop-matrix-d) and the [desktop checklist](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md#headless-task-cleanup). Test private and borrowed services, single, sequential and overlapping opens, and cancellation before and after acquisition. Record three repetitions per condition and preserve session ownership.
- [ ] Keep 9C deferred until the same first divergence occurs at least twice with no failures in three matched controls. Review the paired traces before changing retry or cleanup behavior. Earlier borrowed sessions and fixture replays cannot qualify a private cold start.

## Help and interaction review

- [ ] Check both Skill links and mixed-version rollback on Windows. Run the [operator cases](../../../../tests/desktop/SKILL_ACCEPTANCE.md#optional-guide) in the intended hosts. Include Chinese guidance, a direct English task, delegated decisions, an unrouted view and an explicit hold.
- [ ] Compare first answers, actions and repeated questions with and without Help on the same task. Record what a newcomer can explain independently. Obtain owner review of the guide, reading controls, paste overlaps, saved comparisons, site grouping, views and routing advice. New blind trials require an explicit request.

## Calibration and delivery

- [ ] Before choosing thresholds, collect independent annotations on unrelated breakouts. Include intended oblique paths, rounded arcs, declared pairs, rotated and mirrored lands, drills, reference changes and timing constraints. Count eligible, excluded and unresolved objects. Measure false positives and omissions separately.
- [ ] For authorized edits, verify spacing, contact, refill, exact persistence and connectivity in fresh HALF_OFFLINE copies on the target build. Keep calibration by font, build and assembly process separate. A grid-only match leaves exact persistence open.
- [ ] Run external SDK parity only with a separately pinned inventory, reference tree and matching inputs. Track native delivery and physical tests under [layout and delivery](../pcb-layout-delivery/verification.md) and [inspection](../pcb-inspection/acceptance.md#remaining-gates). Supplier acceptance, signal integrity, thermal performance and hardware operation require independent evidence.

Retain private sources, labels and receipts outside the repository. A recorded warning or failure remains attached to its original revision.
