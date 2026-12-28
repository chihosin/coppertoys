# CopperToys documentation

[Project home](../README.md) · [Linux and macOS](GettingStarted.md#linux-and-macos) · [Windows x64](GettingStarted.md#windows-x64) · [Examples](../examples/README.md) · [Contributing](../CONTRIBUTING.md)

[Upgrade or remove the tools](GettingStarted.md#updates-and-removal) · [Set up EasyEDA Pro and openEMS](GettingStarted.md#optional-native-tools) · [Give feedback](GettingStarted.md#give-feedback)

## Work on a board

Start with the [task guide](guides/index.md) or use the table below to jump from a procedure to its API and file formats. The website also has [English](https://coppertoys.chihosin.ink/docs/) and [Simplified Chinese](https://coppertoys.chihosin.ink/zh-cn/docs/) editions.

| Task | Walkthrough | Technical reference |
| --- | --- | --- |
| Identify a saved revision | [Open a project](guides/project.md) | [Project index](native.md) |
| Review a net with a coding agent | [Check the agent's answer](guides/agent.md) | [Bundled Skill](../src/py/coppertoys/skills/coppertoys/SKILL.md) |
| Find the pads assigned to a signal | [Trace a schematic net](guides/schematics.md) | [Sheets and pins](Schematic.md) |
| Check constraints before an edit | [Inspect the layout](guides/design.md) | [PCB queries and edits](PCB.md) |
| Locate a break or a sharp junction | [Inspect copper and traces](guides/inspection.md) | [Stackup and connectivity](Stackup.md) |
| Compare layout options | [RF and thermal analysis](guides/simulation.md) | [openEMS](../packages/coppertoys_openems/README.md) · [KiTherm](../packages/coppertoys_kitherm/README.md) |
| Check an order | [Verify manufacturing files](guides/fabrication.md) | [Fabrication](Fabrication.md) · [Assembly](Assembly.md) |

Before editing, read [Projects, boards and copies](guides/projects.md). If the schematic, copper or exported files disagree, see [What each check proves](guides/verification.md).

## Start with a result

| I want to… | First step | What I get |
| --- | --- | --- |
| See a four-layer LTE shield | [Explore the Simcom A7680C Shield](Simcom-A7680C-Shield.md) | Assembly renders, copper layers, junction checks and a thermal comparison |
| Inspect an RF feed and USB pair | [Explore the Shield simulations](Simcom-A7680C-Shield.md#rf-feed-and-usb) | Electric field maps, mesh sensitivity and four-port results |
| Try a complete PCB example | [Build Orbit](Orbit.md) | Copper and silkscreen drawings, a 3D viewer and an optional thermal study |
| Check a circuit before layout | [Run the LED check](../examples/README.md#check-the-led-circuit) | A comparison of pin assignments and layout constraints |

## Design and edit

Start with the [Python design workflow](NativeDesign.md). It explains how to inspect the saved state, create a candidate and review changes before writing a copy.

- [Read schematics](Schematic.md) and [follow nets to PCB pads](../examples/README.md#trace-schematic-terminals-to-board-pads).
- [Inspect footprints and local libraries](Library.md) or [compare a supplier part](../src/py/coppertoys/skills/coppertoys/references/parts.md).
- [Reuse layout rules](../examples/README.md#reuse-layout-rules-before-placement), [plan placements and routes](../src/py/coppertoys/skills/coppertoys/references/planning.md) and [preview PCB edits](PCB.md).
- [Read the stackup and check copper](Stackup.md). Use [managed desktop sessions](../packages/coppertoys_cruncher/Desktop.md) for native refill, DRC and readback on a copy.

## Review and deliver

| Output | Guide |
| --- | --- |
| Drawings, inspection reports and review packages | [Cruncher commands](../packages/coppertoys_cruncher/README.md) · [Layer rendering](FabView.md) |
| Component lists, placement and assembly variants | [Assembly](Assembly.md) |
| Gerbers, drills, IPC-2581 and production checks | [Fabrication](Fabrication.md) |
| STEP assemblies, fixtures and interactive GLB models | [3D export](SOLID.md) |
| S-parameters, field maps, differential ports and layout comparisons | [Experimental openEMS adapter](../packages/coppertoys_openems/README.md) |
| Thermal models, mesh and voxel solvers | [KiTherm](../packages/coppertoys_kitherm/README.md) · [Worked example](Orbit.md#which-part-gets-hottest) |

## Reference

- [SDK and CLI lookup](guides/reference.md) · [Troubleshooting](guides/reference.md#troubleshooting)
- [Python recipes](../src/py/coppertoys/skills/coppertoys/references/sdk.md) · [Supported interfaces](sdk/support.md) · [Compatibility](sdk/compatibility.md) · [Python scripts and state](GettingStarted.md#python-scripts-and-state)
- [Saved project index and edits](native.md) · [Project index format](../contracts/README.md) · [EPRJ3 format and safe editing](../src/py/coppertoys/skills/coppertoys/references/eprj3-format.md)
- [Architecture](../ARCHITECTURE.md) · [Desktop acceptance](../tests/desktop/DELIVERY_ACCEPTANCE.md) · [Release procedure](../RELEASING.md) · [Changelog](../CHANGELOG.md)
