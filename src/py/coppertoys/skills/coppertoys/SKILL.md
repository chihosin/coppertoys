---
name: coppertoys
description: Review projects, design schematics and PCBs, place components, route traces, check RF and power paths, pour copper, run DRC and deliver Gerber, BOM and placement files in EasyEDA Pro and JLCEDA Pro. Supports .eprj3 folder projects, .epcb2 records and selected .eprj2 desktop operations.
---

# CopperToys

Choose the outcome the user wants now. For a how-to question, explain the relevant workflow without starting it. For inspection or review, stay read-only and identify the saved revision or candidate. The editor may contain unsaved changes. Distinguish offline, native and physical evidence.

## Choose an entry point by task

Open the guide for the current decision. Use additional sections when they affect the result. Keep methods, search strategies and scoring appropriate to the project.

| Request | Where to start |
| --- | --- |
| Read saved files, locate a session, render or export | [Saved files](references/operations.md#start-with-saved-files) or [desktop sessions](references/operations.md#locate-a-desktop-session). Verify session, project UUID, Board and PCB before `coppertoys snapshot`. |
| Create a schematic, start DESIGN.md or compare styles | [Design profiles](references/design-profiles.md#start-a-new-schematic) and [sheet creation](references/operations.md#build-a-single-sheet-circuit). Respect the project's language, branding and configuration before defaults. |
| Identify a part, pin or file record | [Library evidence](references/parts.md) or [EPRJ3 format](references/eprj3-format.md). Keep replacement separate from inspection. |
| Resolve manufacturing choices, stackup and design rules | [PCB rules](references/layout-rules.md). Reuse settled decisions. Use `ctc profile plan` to propose missing choices together before placement. |
| Design a board, place parts or revise a candidate | [Placement](references/placement.md). Consider product use, assembled access, visible labels and relevant [circuit constraints](references/pcb-design.md). |
| Assess a layout, show a preview or handle feedback | [Placement review](references/placement-review.md). Check the full fitted inventory and explain tradeoffs. Use `ctc profile placement` for scoped decisions. |
| Route or pour copper | [Local routing](references/planning.md) from the reviewed geometry. Use [external routing](references/external-routing.md) only for an explicitly selected engine or an existing job review. |
| Check copper, assembly or manufacturing outputs | [Quality measurements](references/quality.md) and [production evidence](references/production.md#inspect-final-geometry). Report gaps separately from passes. |
| Write scripts or edit native records | [SDK objects and recipes](references/sdk.md) and [native design](references/native-design.md). Use `coppertoys python script.py` with managed installations. |
| Set up tools or troubleshoot | [Environment and upgrades](references/operations.md#environment-and-upgrades) or [feedback](references/operations.md#offer-feedback-when-a-tool-falls-short). Publish only an explicitly approved draft. |

**Before routing a new or materially changed placement**, show the unrouted candidate and wait for acceptance or explicit delegation. A rule decision or preference cannot approve placement. A routing hold excludes trial routes, solver previews, vias and pours. Continue only within the user's scope. Reuse valid decisions for unchanged work.

## Verify on a copy

Preserve originals and user windows. Read saved files directly for offline inspection. Record the entire source directory digest before copying or editing. Limit native changes to fresh local `HALF_OFFLINE` copies. [Verify identity and reopen independently](references/operations.md#verify-on-a-copy). Stop on a path, project, session, Board, PCB or digest mismatch. Release only matching sessions you acquired.

## Temporary files

Keep temporary files outside projects and their parent directories. Use [one private task directory](references/operations.md#temporary-files) under `~/.cache/coppertoys/`. Preserve candidate evidence across turns.
