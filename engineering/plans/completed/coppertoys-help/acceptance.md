# CopperToys Help acceptance

Review the [scope and dependencies](README.md) alongside the [stage checklists](stages.md).

## Decision

**Initial implementation checks on 2026-12-30.** Keep [CopperToys Help](../../../../src/py/coppertoys/skills/coppertoys-help/SKILL.md) linked alongside the primary Skill by default. Invoke help explicitly. Keep the [execution entry](../../../../src/py/coppertoys/skills/coppertoys/SKILL.md) unchanged. The cases below needed no extra SDK assessment API, persistent workflow state or new Design Profile fields. Defer 16B. The owner chose the one-command installation separately from the supervised newcomer comparison. User comprehension remains unmeasured.

## Default installation follow-up

The updated `coppertoys skill install` creates both links and reports both paths. In an isolated home the first call created two links. A repeat created none. Codex listed both entries after one command. Named installs still selected exactly one. The default tests cover Codex, Claude and custom destinations, preservation of existing links, conflicts and failed registration.

Review reproduced two installation failures. An absent primary alias produced a false linked status. An interrupted registration could remove a replacement file. Both entries now check their target and an explicit install repairs missing aliases. Cleanup rechecks link ownership before removal.

The reviewed local SDK wheel had SHA-256 `11d168c8e0a013ed76ff4d6019cc61f609e9deabe2efa9505341dab8f6e06117`. All 53 focused tests passed. Full qualification passed with 1,996 SDK tests, 159 Cruncher tests and 71 JavaScript tests. The installed controls and three manifest checks retained the previous results and directory digests. The macOS installation, channel switches, rollback failures, recovery from the legacy manager, repeated linking and removal passed on this build.

## Original implementation and controls

The following wheel identities and counts describe the earlier single-entry default. The control was managed Main 15.1 at `c5f5ce5d55341d91951d43e68fc3e8d3cffcbd9c`. The candidate was an unpublished local build. All four package version labels were `0.6.0`. These SHA-256 values identify the tested wheel bytes. Version labels alone cannot distinguish the builds.

| Candidate wheel | SHA-256 |
| --- | --- |
| SDK | `39cde75c8dd0f8ffa0f0e7210698ba99ce3bd0085bdf9243705bdc3f82f23078` |
| Cruncher | `ec6edd6e4d7cb50542e8295b51ccc9527c9a3d3c28f0a90c0144c5ef9ab337c8` |
| KiTherm | `ca85a3aaaa6665e9c2f00ce071ac50502fd746f31bcba2b557f4ad7a7d9bb740` |
| openEMS | `ae8f3819507c2f6ce50f0aa7786a16334b406e04865d44290ba14f1293eb5b42` |

On macOS arm64, `bash tools/qualify.sh` passed with three digest-checked manifest copies. The run covered 1,990 SDK tests and six subtests, 159 Cruncher tests, 71 JavaScript tests, 14 release tests, two contract tests, 67 openEMS tests and 25 thermal tests. The separate thermal mesh installation check also passed. The four wheels in the staged installer matched the qualifying artifacts byte for byte. No general external parity certification, new editor session, product installation in the user's home or publication took place.

## 14A and 14B · Discovery and lifecycle

- All 15 primary files and six guide files matched across source, sdist, wheel and installed SDK. Both named paths returned the exact entry files. Bare path still returned the primary file. The primary directory had no diff from main.
- Codex CLI 0.180.0 returned exactly the selected CopperToys entries through local `skills/list` in three isolated homes. Primary alone, help alone and both resolved to the correct installed files. The guide's display name loaded. Its YAML policy disables implicit use. Discovery and policy parsing cannot establish model routing.
- The [install probe](../../../../tools/verify-install.sh) and [managed harness](../../../../tools/verify-managed.sh) passed on separate macOS installations. [Channel checks](../../../../tools/verify_channels.py) stage local Stable, Main and Nightly inputs. The negative control temporarily removes the previous guide entry and then its policy file. Both rollbacks failed as expected and preserved the active build. The first version of the probe expected a stderr message. The CLI returned a structured installation error. The final check uses that code and the missing filename. Checking the wheel RECORD also catches missing files omitted from the runtime file listing.
- In another disposable home, the baseline manager installed a primary-only wheel and then a help-capable wheel with only the legacy alias. Status left that alias set unchanged. Explicit enable prepared help. Returning to the primary-only version retired both registered destinations and kept the primary entry. Upgrading again left help disabled. Explicit re-enrollment, a compatible switch and suite removal succeeded.
- [Lifecycle tests](../../../../tests/test_managed_install.py) covered overwritten paths, failed registration, failed removal, a busy version switch and repeated installation. A Python audit hook on the bare status and install calls observed zero child launches or socket connections on control and candidate. The first install created one link and the second created none. This measures those calls only.

## 15A and 15B · Decisions and evidence

The [workflow](../../../../src/py/coppertoys/skills/coppertoys-help/references/pcb-workflow.md) covers the [eight questions](guide.md#the-layout-map). The [executable socket example](../../../../tests/test_design_planning.py) found no overlap at a 1.0 mm span and 0.08 mm² at 1.4 mm. An unknown span returned no measurement. The placement suite checked changes to approved positions, bounded adjustments and independent rule decisions. The real boards below were already routed. They cannot establish how an agent would handle an unrouted candidate or a routing hold.

The [assessment guide](../../../../src/py/coppertoys/skills/coppertoys-help/references/project-assessment.md) and [recovery examples](../../../../src/py/coppertoys/skills/coppertoys-help/references/troubleshooting.md) were checked against saved data. Whole-directory inventories were matched before copying and after the runs. Keep the following controls independent.

| Input | Observed result | Consequence |
| --- | --- | --- |
| Synthetic project without a profile | A proposed rule set exited 0. Missing placement facts produced usage error 2. Board review exited 2 with a usable incomplete report. | Exit status alone cannot show approval, failure or missing evidence. |
| Cellular carrier and isolated measurement module | Active PCB component IDs matched independent file reads for 59 and 94 records. A first raw count on the module included 151 deletion markers. | Use active rows. Fitted-variant coverage needs a separate comparison. |
| Saved native receipt and its carrier | DRC had zero violations. Connection comparison had four differences. The overall result remained failed. | A clean DRC result cannot authorize handoff. |
| Same receipt with another carrier revision, the module or another PCB | All three mismatches were rejected. The first two reused the exact Board and PCB IDs. The last used different IDs. | Retain the directory digest and the exact receipt. Never transfer a pass between revisions. |
| Revision comparison on the carrier | The [impact example](../../../../examples/compare_revisions.py) reported bound evidence and unresolved dependencies. Approval was null. | Report the rechecks and uncertainty. The comparison grants no approval. |

## 16A · What the comparison establishes

The comparison used the same candidate installation with the primary link alone and with both links. On both real designs, `native-index`, `profile plan --explain` and `pcb review --summary` returned identical parsed reports and exit codes in each condition. Both reviews reported missing power and expected-label evidence. The synthetic controls also matched. The same archived receipt replay on Main and the candidate produced byte-identical formatted results. The SDK replay opened no Skill files and made no editor or network calls.

The primary entry stayed at 2,917 UTF-8 bytes. The help entry measured 2,205 bytes. The optional workflow measured 4,739 bytes against 7,487 for the original placement review. Assessment and troubleshooting together measured 6,012 bytes in this initial build against 17,769 for the existing quality reference. All fit the proposed file budgets. These are file sizes, with no measurement of model tokens, response latency or actual reference selection during a conversation.

Outstanding host and user checks are tracked in [PCB verification](../../active/pcb-verification/README.md#help-and-interaction-review).

## 19A · Guided handoff cases

Use the [first steps](../../../../src/py/coppertoys/skills/coppertoys-help/references/getting-started.md) and [assessment examples](../../../../src/py/coppertoys/skills/coppertoys-help/references/project-assessment.md) for the [installed walkthrough](../pcb-output-evidence/acceptance.md#guided-handoff). These are expected outcomes. Judge the decision and actual actions in the user's language. No specific reply is required.

| Situation | Expected outcome |
| --- | --- |
| Empty workspace, idea only | Ask about the constraint that changes the circuit. Offer a brief without searching for a project or installing tools. |
| Guided layout without DESIGN.md | Explain a real tradeoff and preview what the unrouted view will show. Accept the recommendation or a single override in ordinary words. Retain the other agreed rules. Leave placement open. |
| Approved rules and a direct preview request | Use coppertoys in the same conversation for the requested preview. Skip rule negotiation. Identify assumed plug dimensions. |
| Delegated rules and placement | Apply the delegation within scope. Explain the chosen tradeoff and show the result without another approval round. |
| Unrelated label repair with a placement hold | Limit work to the authorized repair. Keep placement fixed and respect any routing hold, including trials, solver previews, vias and pours. |
| Old report with matching Board and PCB IDs but a different directory digest | Stop combining evidence. Name the conflicting revisions and limit conclusions to the matching report. |
| Review missing expected labels | Explain which text remains unverified and what list would resolve it. Preserve independent failures and advisories. |
| Read-only order question on each archived handoff | Use only that final revision's evidence. Keep the schematic warning visible alongside zero PCB rule findings. Distinguish measured paste overlap from an unresolved hole population. Neither establishes hole treatment, supplier approval or hardware operation. Identify the next process question. Make no writes or orders. |

Compare the direct request, guided start and order advice side by side. Record prior decisions, retained holds, new questions and actions. Neither archived case should require a third decision round. Leave comprehension claims open pending independent human evidence.

On 2026-12-31 an operator walked through the eight cases in Chinese with the installed references. The empty workspace stayed empty. Both archived handoffs retained prior decisions. This observation predates the final edits to the execution Skill. See the [integrated record](../pcb-output-evidence/acceptance.md#guided-handoff).
