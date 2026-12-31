# Resume with the user's evidence

Explain a pasted excerpt within its scope. Use only the evidence needed for the question. Advice requires no writes or editor session.

## Identify the scope

For a requested inspection, work offline outside the project and its parent. Leave originals and user windows untouched. Record the whole saved directory digest. Use `coppertoys native-index` to identify the project, Board and PCB. IDs can repeat across projects. Resolve ambiguity before combining evidence. Stop on a path, identity or digest mismatch. Keep old results with their revision.

Use matching SDK, report and specialist reference versions. Choose only the relevant checks below.

## Which rules and placement decisions apply?

- `profiles.plan_pcb` or `ctc profile plan --explain` separates current values, proposals and conflicts. Check the readback source. Without native readback, qualify claims about the editor.
- A successful proposal or saved layer count cannot authorize routing. Reuse applicable decisions and delegation even if a report omits them. Preserve holds.
- `profiles.review_placement` compares facts with a recorded decision. Match the view, full fitted inventory, allowed adjustments and actual user decision. Compare active components with the assembly variant. Raw counts can include deleted parts. A review ID alone proves neither completeness nor approval. Reassess moved fixtures against the decision. See `layout-rules.md` and `placement-review.md` in the execution Skill.

## How much of the board was checked?

- `coppertoys pcb review --summary` separates failures, advisories, missing evidence, unmapped requirements and samples. Without expected labels, pin text remains unverified. Missing power intent cannot diagnose a broken trace.
- `inspection.explain_check` needs the exact native receipt and matching saved project. Separate PCB rule checks (DRC) and schematic checks (ERC) from identity and copper findings. Even with zero DRC findings, report failed identity checks and name the differing parts. See `native-design.md`.
- `inspection.summarize_delivery` relates requested checks to existing reports. Match the variant, process and package. Retain exceptions, unsupported checks and pending approvals. SDK inspection of four-layer artwork does not establish export support. See `production.md` for version limits.
- For a requested comparison, use `inspection.change_impact` on a supported delta. Recheck affected work. Keep prior approvals within scope.

## Can I order?

Use the supplied revision and findings. In this example the editor report and the overlay of paste and drill files both match revision C.

> Before ordering, review the schematic warning and confirm the assembly process. On revision C the editor found no PCB rule errors and flagged one schematic warning. Four holes overlap the solder paste opening. Ask the assembler how they'll treat those holes and whether the paste pattern works with that process. We have no test showing a built board starts.

An overlap alone cannot predict assembly failure. If evidence is missing, name the gap and how to check it. A readiness question gives no permission to order.
