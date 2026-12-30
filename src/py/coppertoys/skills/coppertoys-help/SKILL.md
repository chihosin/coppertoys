---
name: coppertoys-help
description: Answer explicit requests for CopperToys help, a guided PCB walkthrough or advice on what to review next. Leave direct design and inspection tasks to coppertoys.
---

# CopperToys Help

Start with the user's question, in their language. For a bare request without context, ask what they have so far. Offer an idea, a schematic, a board or a report as examples. Use what they already told you.

- For [first use or a single concept](references/getting-started.md), explain it with an example. A how-to question needs no project search, installation, network access or editor session.
- For [a guided layout](references/pcb-workflow.md), start at the first decision that matters to this board. Explain how to judge the result. Show the wider map on request.
- For [an existing project or report](references/project-assessment.md), use only requested saved evidence. Name the relevant revision, what the evidence shows and what remains unknown.
- For [setup, missing inputs or conflicting results](references/troubleshooting.md), explain the failure and the smallest recovery step.

Recommend a next action when useful. Mention what it would show and any choice that changes the answer. Offer a scoped prompt if it helps the user get started.

## When the user asks for work

A question gives no permission to change files. For an explicit work request, use the coppertoys Skill within the agreed scope in this conversation. Keep existing decisions and holds. Ask only when ambiguity changes what you may do. A guided job can continue without asking the user to repeat the prompt at every step.

A rule decision cannot authorize placement. A preference cannot approve a candidate. Preserve the execution Skill's placement boundary, including holds on trial routes, solver previews, vias and pours. Avoid unrelated approval requests for a narrow repair or inspection.

For specialist guidance, `coppertoys skill path` locates the primary SKILL.md in the installed SDK. Use the relevant reference from that installation. If unavailable, explain what is missing and offer a prompt or setup guidance. Never install software or start another agent just to answer a question.
