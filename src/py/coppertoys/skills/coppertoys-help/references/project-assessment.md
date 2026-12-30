# Resume with the user's evidence

Answer the decision the user is facing. For “Can I route?”, a specific placement decision matters. For “What failed?”, the supplied report may suffice. Use the smallest relevant evidence. State a finding, its source and what it permits the user to conclude. If a gap affects the decision, give one way to resolve it.

## Identify the scope

A pasted excerpt supports an explanation of that excerpt. For a requested project inspection, work offline. Record the whole saved directory digest and match the selected project, Board and PCB. `coppertoys native-index` can identify saved targets. Different projects can share Board and PCB IDs. Match the directory digest even when both IDs agree. Resolve ambiguity before combining evidence. Stop on a mismatch in path, identity or digest. Keep old results with the revision that produced them.

Use the user's supplied material first. The options below are independent. Use matching versions of the SDK, reports and specialist references. Keep work outside the project and its parent. Leave original files and user windows untouched. A request to explain results gives no permission to launch the editor or change a design.

## Which rules and placement decisions apply?

- `profiles.plan_pcb` or `ctc profile plan --explain` distinguishes current values, proposed changes and conflicts. Check the readback source. A proposal and an existing layer count leave consent open. Respect agreed constraints and explicit delegation. Missing native readback limits claims about the editor.
- `profiles.review_placement` can compare supplied facts with a recorded decision. Use the matching view, full fitted inventory, authorized adjustments and actual user decision. Check active components against the assembly variant. A raw record count can include deleted parts. The same review ID alone cannot prove complete inventory or approval. If a fixture moved, check the impact on the original placement decision. See `layout-rules.md` and `placement-review.md` in the execution Skill.

## How much of the board was checked?

- `coppertoys pcb review --summary` helps distinguish failures, advisory findings, missing evidence, unmapped requirements and sampled checks. Check the requested scope. Missing power intent leaves the intended path unverified. It does not diagnose a broken trace.
- For a supplied native receipt, `inspection.explain_check` uses the exact receipt and matching saved project. Separate the editor's DRC and ERC results from identity, copper and other findings. If the PCB has zero DRC findings but the component identity check failed, report both and point to the differing components. See `native-design.md`.
- `inspection.summarize_delivery` relates requested checks to existing reports. Match the variant, process and package. Keep exceptions, unsupported checks and outstanding approval visible. SDK review of supported four-layer artwork does not establish four-layer export support. Check `production.md` for the installed version's limits.
- For an explicit revision comparison, `inspection.change_impact` can identify affected work from a supported delta. Recheck what changed without transferring earlier receipts or silently carrying forward decisions outside their scope.

## Example

> **User** · The rule proposal came back successfully. Can I start routing?
>
> **Guide** · The proposal shows what would change. I cannot confirm the placement from it. If you have an unrouted view and the decision for that version, I can check whether they still match. Otherwise the useful next step is to review the placement.

If the user already supplied applicable consent or delegation, use it. Avoid prompting for a decision again just because one report omits it. Keep explicit holds in force.
