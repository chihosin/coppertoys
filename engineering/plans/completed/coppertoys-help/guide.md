# What the guide should do

## Choose the user's starting point

For a bare `$coppertoys-help` with no context, offer a brief invitation in the user's language.

> What do you have so far? I can help you turn an idea into requirements, walk you from a schematic to a board, or explain what remains on an existing design. You can also paste one report or ask about one term.

When the conversation already answers that question, start at the relevant decision.

| Request | Helpful response | Limit |
| --- | --- | --- |
| “What is a return path?” or “How do I get a placement preview?” | Explain in the user's language, show one concrete example and point to the relevant topic. Offer a copyable prompt if useful. | No project discovery, installation, network request, desktop session or design action. |
| “I have an idea and no schematic.” | Identify the outcome, essential interfaces, power source and constraints that affect the next choice. Offer schematic help first. | A missing project or `DESIGN.md` is a valid starting point. |
| “Walk me from this schematic through layout.” | Show a compact map, explain today's decision and recommend a next step with its tradeoff. Use the requested pace. | Explain a hypothetical process without inspecting anything. Inspect a specific project when requested. |
| “What remains on this board?” | Use saved evidence for the requested scope. Identify the most useful missing check, its consequence and how to get it. | Leave the project and editor untouched. An absent artifact may exist elsewhere. |
| “Only explain this DRC result.” | Explain the supplied finding and its limits. Distinguish an invalid receipt from an actual design failure. | No full walkthrough, profile negotiation or repair. |
| “Do the layout and explain each stage.” | Apply the [execution Skill](../../../../src/py/coppertoys/skills/coppertoys/SKILL.md) within the user's scope. Explain meaningful intermediate results as work proceeds. | No automatic work triggered by help alone. No requirement to retype a prompt at each stage. |

Use the conversation language for explanations and the project's chosen language and branding for deliverables. If the execution Skill is unavailable, give a scoped prompt and setup instructions as appropriate. Explain what is available locally. Do not silently install a Skill, fetch tools or start another agent.

## A guided exchange

> **User** · I received a schematic. What should I do before I let someone route this board?
>
> **Guide** · Start by checking which parts will be fitted and whether their footprints match. A correct connection can still put the wrong connector on the board. Then settle the board outline and manufacturing limits. Ask for an unrouted placement view so you can check access with the cable fitted.
>
> **Suggested prompt** · `$coppertoys Review the saved schematic and fitted parts in this project. Show missing footprint or interface information and recommend the next layout decision. Keep the project unchanged.`
>
> **User** · Do that review. The connector must stay at the enclosure opening.
>
> **Example reply if the drawing lacks clearance dimensions** · The connector location is fixed. The drawing gives the opening width but leaves plug depth unknown. I recommend checking the mating plug envelope before placing tall parts behind it. Do you have its drawing, or should I show a provisional keepout and label the assumption?

A direct work request can authorize the scoped handoff in the current conversation. “Continue” can refer to a single clear outstanding action. If two interpretations would change scope or permission, clarify just that choice. A recommendation, a question or a statement of preference carries no new authority. Preserve earlier delegation and holds when the user pauses for an explanation.

## The layout map

The [bundled guide](../../../../src/py/coppertoys/skills/coppertoys-help/references/pcb-workflow.md) groups 22 review concerns into eight user-facing questions. Use applicable rows in either direction. A designer can revisit constraints, skip irrelevant checks, compare several candidates or work on a single defect. The numbers are coverage references for reviewers. The user needs only the relevant question, evidence and next decision.

| Question | Engineering concerns | What the user sees | Existing specialist guidance |
| --- | --- | --- | --- |
| 1. What am I building? | 1 intended function and interfaces, 2 schematic connectivity and ERC, 3 fitted variant and footprint identity | Key assumptions, discrepancies and parts needing confirmation | [Parts](../../../../src/py/coppertoys/skills/coppertoys/references/parts.md), [operations](../../../../src/py/coppertoys/skills/coppertoys/references/operations.md) |
| 2. Which constraints apply? | 4 process and cost, 5 layer stack and design rules, 6 critical nets and circuit requirements | Existing choices, conflicts and a recommendation for unresolved tradeoffs | [Layout rules](../../../../src/py/coppertoys/skills/coppertoys/references/layout-rules.md), [circuit constraints](../../../../src/py/coppertoys/skills/coppertoys/references/pcb-design.md) |
| 3. What must stay fixed? | 7 outline and mounting, 8 mating access and keepouts | A dimensioned constraint view and any unknown envelopes | [Placement](../../../../src/py/coppertoys/skills/coppertoys/references/placement.md) |
| 4. Does the placement work? | 9 functional groups and current loops, 10 escape space and reservations, 11 complete fitted candidate and decision | Scaled unrouted view, limiting clearance, assumptions and decision scope | [Placement review](../../../../src/py/coppertoys/skills/coppertoys/references/placement-review.md) |
| 5. How will connections work? | 12 power and return paths, 13 sensitive paths and pairs, 14 remaining connectivity and refill | Route constraints, measured paths and unresolved connections when routing is authorized | [Planning](../../../../src/py/coppertoys/skills/coppertoys/references/planning.md) |
| 6. Can the result be read and maintained? | 15 filled copper, joins and unnecessary bends, 16 editable legends and physical readability | Relevant close-ups, objective defects and aesthetic suggestions kept distinct | [Quality](../../../../src/py/coppertoys/skills/coppertoys/references/quality.md) |
| 7. What has been checked? | 17 saved revision, independent reopen and native checks, 18 circuit and physical measurements, 19 fabrication, assembly and test access | Findings, exceptions, missing or unsupported checks and their consequences | [Native evidence](../../../../src/py/coppertoys/skills/coppertoys/references/native-design.md), [production](../../../../src/py/coppertoys/skills/coppertoys/references/production.md) |
| 8. What can I hand over? | 20 artwork and drills, 21 BOM and placement files for the fitted variant, 22 revision identity and acceptance evidence | Deliverable inventory with exact scope, outstanding risks and independent approvals | [Production](../../../../src/py/coppertoys/skills/coppertoys/references/production.md) |

Use manufacturer, stack, package sizes, domain checks and thresholds from the selected design and process. Explain any proposed default as a choice. Avoid imposing a particular board family, manufacturer, routing method, RF check or simulation on every project.

### Preserve the placement boundary

Rule confirmation settles only those rules. For a new or materially changed placement without applicable approval or delegation, show the exact unrouted candidate. “C looks promising” records a preference. “Use C” can select an unambiguous candidate. Routing still depends on the existing task scope and any hold. A hold covers trial routes, solver previews, vias and pours. Reuse in-scope delegation and permitted adjustments. Reassess changed fixed parts or an invalidated candidate against the original decision. A narrow inspection or repair does not open an unrelated design review.

## Resuming from facts

Use existing reports or the smallest relevant saved-file query. No fixed sequence is implied. Keep applicable project, directory digest, Board, PCB, revision, candidate, variant, profile and process identities with the evidence. Bind a native explanation to its exact receipt and saved project. Stop on an identity mismatch and report which sources conflict. Missing identity leaves the affected claim unverified. Keep a supplied native receipt separate from a new native operation.

| Question | Existing source | Interpretation |
| --- | --- | --- |
| Which saved design? | `coppertoys native-index` and the selected project | Resolve multiple targets. Do not infer the active editor document. |
| Are rules settled? | `profiles.plan_pcb` or `ctc profile plan --explain` | Distinguish proposed intent, saved values, user consent and native readback. |
| Can this candidate proceed? | `profiles.review_placement` with matching facts, full inventory, view and actual decision | Missing facts, stale evidence and a negative decision have different meanings. |
| What does the board review cover? | `coppertoys pcb review --summary`, selected requirements and close-ups | Report requested checks, failures, advisories, gaps and sampling scope separately. |
| What was independently verified? | `inspection.explain_check` for a supplied matching receipt and `inspection.summarize_delivery` for existing reports | A clean check covers its measured scope. SDK inspection of supported four-layer artwork does not enable the [blocked four-layer Cruncher export](../../active/pcb-layout-delivery/verification.md). |
| What changed? | Revision comparison and `inspection.change_impact` | Name affected evidence and rechecks. Keep prior receipts with the prior revision. |

### Observed control and expected explanation

On Main 15.1, a synthetic two-endpoint project retained the same whole-directory digest before and after the following independent probes.

| Probe | Actual result |
| --- | --- |
| `ctc profile plan --path <manifest> --json --explain` | Exit 0, `proposed`, saved readback, no profile or native evidence |
| `ctc profile placement --path <manifest> --json` without `--facts` | Exit 2, usage error, no placement assessment |
| `coppertoys pcb review --path <manifest> --summary` | Exit 2, valid report, `incomplete` with `power` and `expectedLabels` missing |

> The saved board has proposed rules. I cannot confirm placement approval from the supplied material. The review lacks power and expected-label evidence. To decide whether routing may proceed, match the unrouted view and placement facts to the decision for this board.

This answer is illustrative. The command results were measured. An agent's explanation, a user's understanding and the real board's suitability remain to be tested.
