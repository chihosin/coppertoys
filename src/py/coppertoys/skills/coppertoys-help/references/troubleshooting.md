# Explain a blocked step

Look at the operation, its result and its diagnostic together. An exit code alone cannot tell the user whether the board has a fault.

| Observation | Meaning and next step |
| --- | --- |
| `ctc profile plan --explain` exits 0 with `proposed` | The comparison succeeded. Explain the proposed changes and the decision still needed, if any. |
| `ctc profile placement` exits 2 requesting `--facts` | No assessment ran. Use the facts for the displayed placement if available. A screenshot alone cannot establish the complete fitted poses. |
| `coppertoys pcb review --summary` exits 2 with a valid `incomplete` report | Read the missing and failed checks separately. For example, absent `expectedLabels` leaves the expected pin text unspecified. A mismatch needs actual evidence. |
| Receipt, board or variant differs | Stop combining the results. Identify the mismatch and request the matching saved evidence or explain only the supplied excerpt. |
| A check is unsupported or the editor is unavailable | State the limit. Offer the relevant offline check and describe what it cannot establish. Avoid treating an unavailable check as a pass. |

## When a Skill or command is missing

For setup questions, offer the relevant command without running it. `coppertoys skill path --name coppertoys-help` locates bundled help. `coppertoys skill status --name coppertoys-help` checks the default link. Repeat the user's original `--agent` or `--dir` on status and installation when applicable. If the name option is unrecognized, check the selected CopperToys installation and version.

The command `coppertoys skill install` links both Skills for the next session. Adding `--name coppertoys` or `--name coppertoys-help` selects a single Skill. A conflict means the user should inspect the existing destination. Leave it untouched. After returning from a primary-only release, enable help again if desired.

If Cruncher (`ctc`) is missing, a supplied report may be enough. When a matching SDK can answer an authorized inspection, use the relevant [saved evidence option](project-assessment.md). Otherwise explain which capability is missing and give a scoped prompt for when it becomes available.
