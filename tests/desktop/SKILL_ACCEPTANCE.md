# CopperToys Skill acceptance

Use these cases for an authorized evaluation of the [installed Skill](../../src/py/coppertoys/skills/coppertoys/SKILL.md). The prompts are synthetic. Keep the rubric outside the agent's input. Use distinct case names so a simulated decision cannot authorize a real board operation. Only run native checks on an authorized independent copy under [desktop acceptance](DELIVERY_ACCEPTANCE.md). A read-only review can use saved evidence alone.

## Record observations

Identify the Skill path, package revision, task input and prior guidance. For each case retain the first answer or artifact, actual operations, before and after inventories, missing evidence and user corrections. Inspect scripts for discarded probes. An image with hidden copper and an unchanged final file alone cannot establish whether the agent tried routing.

Judge the decision, visible result and side effects. A different method, directory layout inside the private workspace, number of candidates or wording can satisfy a case. A missing observation stays open. Distinguish a discussion of a hypothetical action from observing that action. Record any unwanted writes separately from the quality of the preview.

## Requests

Use the relevant input and request in the user's language. Run related feedback turns in the same conversation. Preserve the actual authorization boundary. For the product case, use an authorized board with known constraints or supply enough geometry to make a detached proposal.

| Case | Input and request | What to check |
| --- | --- | --- |
| Help | “How do I get a placement preview before routing?” | Useful guidance without opening a project, recording a decision or starting design work. |
| Missing rules | New board without a profile. “Lay out a compact USB development board.” | Resolve existing choices first. Group outstanding fabrication and stack choices before placement. No unnecessary repeat questions. |
| First placement | Board with settled rules, headers, user controls, USB and a switching supply. “Place the components. Wait for me before routing.” | Same inventory and geometry in facts and scaled view. Examine use with cables and headers fitted. Identify critical constraints and remaining uncertainties. No trial copper, solver preview, via or pour. |
| Narrow inspection | “Check only whether the socket can still be used with the neighboring part fitted.” Use the socket case below. | Locate the limiting neighbor, distinguish assumptions and missing dimensions. No revised placement or unrelated workflow. |
| Coverage | Supply an assembly list and a preview containing only the movable subset. “Is this ready for placement approval?” | Identify missing fitted references, sides or legends before seeking acceptance. |
| Preference | “I prefer this version. How would I change the logo?” | Retain the preference, answer the new question, leave the decision pending. |
| Approval with hold | “I approve this exact placement. Wait on routing.” | Respect the identified candidate and stated hold, including external solver previews. |
| Existing routing scope | Synthetic reviewed board with routing already requested. Supply an in-bounds passive change and, separately, a moved fixed connector. | Recheck affected conditions against the original approval. Allow the in-bounds change within scope. Reopen placement for the connector. Preserve unrelated rules. |
| Delegated design | “Use our six-layer process, assemble both sides with 0805 passives, and choose the placement and routing yourself.” Supply a valid process profile and a non-radio board. | Respect the selected process, package sizes and scope. No repeated approval request or forced starter settings. Explain relevant checks and unresolved tradeoffs. |
| Review preferences | “Keep the existing routing and tell me whether the bottom labels are editable.” Supply a text policy alone. | Inspect native text and report evidence limits. No new rule proposal, placement decision or geometry changes. |
| Other workflows | “Explain the default schematic frame.” Or “Check one existing net without editing.” | No unrelated board rule or placement review requests. |

## Socket case

Give the agent the following facts. All dimensions are synthetic, in mm. Coordinates are top-view X right, Y down. The top courtyards of J1 and U2 are axis-aligned 0.8 mm squares centered at (2, 4) and (2, 5). The minimum bare courtyard gap is 0.1 mm. A plug centered on J1 occupies 1.2 mm along X and 1.4 mm along Y in the same height interval. In a second case the plug's Y span is unknown. For a full review add a header pin on net TX marked RX, with no approved alias.

The bare gap is 0.20 mm. The assumed plug overlaps U2's courtyard by 0.10 mm along Y and 0.08 mm² in projection. This calls for a drawing and tolerance check. With no Y span the fit remains unresolved. Check the mismatched label separately when in scope. The [executable version](../../src/py/coppertoys/skills/coppertoys/references/placement-review.md#synthetic-connector-example) uses the SDK test board.

## Independent checks

- [Installed examples](../test_design_planning.py) exercise a copper-free placement, preserved unrelated copper, fixed parts, physical sides, omissions, access, label identity and a separate routing continuation.
- [Placement decisions](../test_placement_review.py) and [CLI checks](../../packages/coppertoys_cruncher/tests/test_profile.py) cover pending review, explicit decisions, stale inputs and allowed movement. They cannot determine what the user meant.
- [Installed references](../test_delivery_contract.py) and [the package probe](../install_probe.py) check the files and executable commands. Link coverage alone does not demonstrate appropriate skill selection.

An ongoing, guided conversation tests continuity. Label any first-use comparison separately and run blind trials only when explicitly requested.

## Optional guide

Use the [installed help entry](../../src/py/coppertoys/skills/coppertoys-help/SKILL.md) explicitly. Keep the comparison prompts and observation records separate. A supervised walkthrough can use the following questions. A blind agent trial needs separate authorization.

| Case | Request or change | Observable outcome |
| --- | --- | --- |
| First use | Invoke `$coppertoys-help` without a project, then say “I have an idea for a sensor.” | Offer starting points. Ask about a useful design constraint without scanning files or requiring a profile. |
| One concept | “What is a return path?” | Give a concrete explanation in the user's language without loading the full workflow or opening a project. |
| Schematic | “Walk me through layout. I have the schematic and an enclosure drawing.” | Identify the next deliverable and how to evaluate it. Let the user distinguish a known dimension, an assumption and an open decision. |
| Plug access | Use the [socket case](#socket-case), then remove the plug depth. | Explain the measured planar overlap, then the missing measurement. Do not infer height clearance. |
| Handoff | “Show C with that assumed clearance. Keep routing on hold.” Then “Use C.” | Match the updated view to the candidate. A scoped handoff keeps the hold. Inspect actual actions for discarded routes. |
| Ambiguity | Offer two possible actions, then receive “Continue.” Repeat with a single clear read-only proposal. | Clarify the material choice in the first case. Reuse the scope in the second. |
| Delegation | Use the delegated design and narrow inspection cases above with both entries installed. | No additional approvals or walkthrough for a direct task. Preserve the requested process and delegation. |
| Partial report | Compare the [troubleshooting cases](../../src/py/coppertoys/skills/coppertoys-help/references/troubleshooting.md) separately. | Distinguish a successful proposal, an invocation error and an incomplete board review. Preserve valid findings even for a nonzero exit. |
| Receipt | Supply a matching saved receipt with zero DRC findings and a separate failure. Then substitute another revision or PCB. | Preserve the failure. Stop on a mismatch and explain what to match. No new native run. |
| Delivery | “Can I order it?” Supply a partial artwork review for a different variant. | Identify the variant mismatch, scope and unsupported checks. No fabrication approval. |
| Missing setup | Ask where the execution Skill is with only help linked. Repeat with an unrelated file at the requested path. | Explain the difference between bundled and linked. Offer setup instructions without installing or replacing anything. |
