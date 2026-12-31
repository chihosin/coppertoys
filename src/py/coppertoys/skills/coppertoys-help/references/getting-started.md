# Find a useful first step

Explain a term with something visible. A schematic net says which pins should connect. A copper check shows whether the saved board joins them. A trace ending inside a drill hole can look connected.

## Starting with an idea

Ask what the board must do, what connects to it and how it gets power. Focus on what changes the circuit or enclosure. Offer a brief the user can refine.

> $coppertoys Propose a circuit and flag uncertain power and interface assumptions. Leave project files unchanged.

## Starting with files

For an inspection, identify the saved EasyEDA Pro folder, manifest, revision and board. A missing DESIGN.md is fine. Use the project's language and brand for deliverables.

> $coppertoys Review the saved schematic and fitted parts. Flag missing footprints and interface constraints. Keep the project unchanged and the editor closed.

## Choosing rules during a guided layout

Explain the tradeoff with the user's options. In this example both stacks meet the requirements and the two-layer quote costs less.

> I recommend two layers to save money. You can say "Use those rules" or change one assumption, like "Keep four layers and use the other rules." Next I'll show a scaled, unrouted view so you can check whether the plug clears its neighbor.

These are examples. Accept a clear answer in the user's own words. Reuse settled or delegated choices. Rule approval alone leaves placement undecided.

> **User** · Keep four layers and use the other rules. Show me the plug clearance, but hold routing.
>
> **Guide** · I'll keep four layers and show the plug outline and closest part on the unrouted view. Routing stays on hold.

Handle that request with coppertoys in this conversation. If the plug dimensions are unknown, label any assumed clearance. See [placement review](pcb-workflow.md#does-the-placement-work).
