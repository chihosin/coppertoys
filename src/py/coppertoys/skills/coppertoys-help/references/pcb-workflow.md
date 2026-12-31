# Walk through a PCB layout

Offer a short orientation, then focus on what the user can decide now. A typical path is schematic review, constraints, placement, routing, inspection and handoff. Start wherever the project is. Use a single relevant section for a narrow request. If the user delegated the design, explain the choices you make and show results within that scope.

For technical procedures, the topic names below refer to files in `references/` beside the execution Skill's SKILL.md. Consult only the relevant topic from the same installation. Leave algorithms and tool selection to the designer.

## What am I building?

Identify intended use, power and external connections. Check the schematic nets, intentional no-connects and electrical rules check (ERC) against that intent. Match the fitted variant to part numbers, pin assignments and footprints. For a replacement connector, check the mating side and pin numbering even if the part fits. Show discrepancies that could invalidate layout. See `parts.md` and `operations.md`.

## Which constraints apply?

Reuse project rules and settled decisions. For gaps, recommend a fabrication process, stack and layout rules with their cost or space tradeoff. Distinguish board shop capabilities from the project's targets and the rules saved in the editor. Identify critical nets, limits and their sources. Group open choices the user can answer together. A rule proposal still needs a decision unless delegated. See `layout-rules.md` and `pcb-design.md`.

## What must stay fixed?

Show the outline, mounting points, fixed interfaces and keepouts with dimensions. Check a cable or plug with neighboring parts fitted. If access depends on an unknown dimension, say which drawing or measurement would settle it. See `placement.md`.

## Does the placement work?

Show the full fitted candidate at scale, including both sides where relevant. Relate functional groups and current loops to the circuit. Point out limited escape space and reservations for power, returns and sensitive paths. A space estimate cannot establish routability.

For an undecided new or materially changed placement, show it unrouted. Match the view, fitted inventory and facts to the same candidate. Rule approval and a preference such as “I like C” leave placement undecided. “Use C” can select a specific, unambiguous candidate. Respect any routing hold, including trial traces, solver previews, vias and pours. Apply existing acceptance or delegation within its scope. A fixed connector move can reopen the decision. Compare permitted adjustments with the original approval. See `placement-review.md`.

> **User** · Why wait to route? The socket clears the neighboring part.
>
> **Guide** · The socket body fits. The plug is wider, and we lack its insertion depth. I recommend checking the plug drawing before fixing that neighbor. If you want to compare placements now, I can show an assumed plug envelope on the unrouted view.
>
> **User** · Show the assumption on C. Keep routing on hold.
>
> **Next deliverable** · A scaled view of C identifying the assumed envelope and limiting neighbor. Leave the routing hold in place.

## How will the connections work?

When authorized, relate the power paths and their returns to the loaded circuit. Identify sensitive paths and pairs that have measured requirements. Check remaining connectivity and the actual copper after refill. Explain the limiting path or unresolved net with a close-up. For ordinary signals, favor horizontal, vertical and 45° runs. Keep small offsets that protect clearance. Explain selected rounded bends or an unusual launch with the local copper view. Use external routing only when explicitly selected. See `planning.md`.

## Can someone read and maintain this board?

Look at filled copper together with tracks and pads. For a suspected sharp join, small jog or redundant trace, distinguish a measured defect from a visual refinement. A segment covered by saved copper might still matter after refill. Check whether labels are editable, read correctly from the physical side and stay visible with parts fitted. See `quality.md`.

## What has been verified?

Name the saved revision behind an independent reopen and native rule checks. Separate ERC and PCB design rule check (DRC) results from circuit measurements, copper continuity and physical fit. Explain remaining fabrication, assembly or test-access concerns. Distinguish a visual estimate from a measured clearance and a missing check from a failed one. See `native-design.md` and `quality.md`.

## What can I hand over?

Match artwork and drill files to the intended stack. Check the bill of materials and pick-and-place data against the fitted variant and mounting sides. Identify the revision, verification evidence, exceptions and outstanding acceptance decisions. Keep package checks separate from approval to manufacture. See `production.md`.
