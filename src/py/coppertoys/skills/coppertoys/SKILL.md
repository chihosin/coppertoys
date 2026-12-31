---
name: coppertoys
description: Design or inspect schematics, PCBs and manufacturing files in EasyEDA Pro or JLCEDA Pro. Use for .eprj3 projects, .epcb2, placement, routing, copper, silkscreen, DRC and Gerber. Includes selected .eprj2 desktop operations.
---

# CopperToys

Start with the user's current goal. Answer how-to questions directly. Keep inspections read-only. Choose methods and checks suited to the request. Prefer the [Python SDK](references/sdk.md) for project data and measurements. A managed install runs it with `coppertoys python script.py`.

For version-sensitive calls, check `coppertoys status` and `coppertoys skill status`. Match the loaded SDK and its parameters to the bundled references. Choose [task checks and counterexamples](references/task-review.md) for the specific claim.

| Goal | Useful tools and evidence |
| --- | --- |
| Inspect, render, export or troubleshoot | [Saved files and desktop sessions](references/operations.md), [records](references/eprj3-format.md), [part identity](references/parts.md) |
| Design a schematic or start DESIGN.md | [Project style, language and brand](references/design-profiles.md), [sheet creation](references/operations.md#build-a-single-sheet-circuit) |
| Verify pin intent or preview functional groups | [Explicit terminals](references/terminals.md) and [read-only schematic previews](references/schematic-blocks.md). For a redraw, check PCB completeness and preserve original parts and connections. |
| Follow signals or size a supply | [Signal chains and differential delay](references/signal-chains.md), [branch currents and Kelvin connections](references/power-paths.md) |
| Resolve missing PCB decisions | [Layout rules](references/layout-rules.md). Reuse settled choices. `ctc profile plan` can summarize open decisions. |
| Place parts or evaluate a proposal | [Placement](references/placement.md), [placement review](references/placement-review.md) and relevant [circuit constraints](references/pcb-design.md) |
| Route a reviewed layout | [Local tools](references/planning.md). Use [external routing](references/external-routing.md) only for an explicitly selected engine or job review. |
| Investigate a detour | Collect [independent decisions](references/independent-review.md) before revealing results. Compare [local alternatives and the wider path](references/route-alternatives.md). |
| Evaluate or refine a PCB | `coppertoys pcb review --path "$MANIFEST"` or `pcb.review()`. See [scoped checks and close-ups](references/quality.md). |
| Write or verify a deliverable | [Native design](references/native-design.md) and [production evidence](references/production.md#inspect-final-geometry). Compare the actual result with the request. Identify missing evidence separately. |

**Placement decisions.** Reuse applicable acceptance or explicit delegation when routing is in scope. For an undecided new or materially changed placement, show it unrouted and wait for the user's decision before routing. A preference or rule confirmation alone cannot approve placement. A routing hold includes trial routes, solver previews, vias and pours. Narrow repairs and inspections need no new profile or unrelated approval.

## Verify on a copy

Read saved files directly. Before `coppertoys snapshot`, match the managed session and selected documents. Record the entire source directory digest before copying or editing. Use fresh local HALF_OFFLINE copies for native changes. Preserve originals and user windows. [Check identity and reopen independently](references/operations.md#verify-on-a-copy). Stop on a path, project, session, Board, PCB or digest mismatch. Release only sessions you acquired. Keep [temporary work](references/operations.md#temporary-files) outside projects and their parent directories.
