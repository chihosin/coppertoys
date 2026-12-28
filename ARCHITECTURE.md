# Project data flow

Maintain the SDK and workflows against [real PCB tasks](CONTRIBUTING.md#pcb-maintenance). The [technical positioning](engineering/plans/completed/technical-positioning/README.md) records the design decisions, verification results and limits of native verification.

EasyEDAProject records the source. EasyEDADesign binds boards, sheets, nets and candidate changes. EasyEDAPcb resolves footprints and conductors on that candidate. Native verification creates a new directory. Bind the directory digest, session and films after an independent reopen. See [public objects and verification](src/py/coppertoys/skills/coppertoys/references/sdk.md).

## Reading, editing and verification

A folder project contains a manifest and related files. Python [Project](src/py/coppertoys/eprj3.py) hashes the directory, then parses documents and records in source order. The index preserves record locations, duplicate definitions and instance paths. Queries read saved state. The native client maintains its own session and editor state.

The [connectivity graph](src/py/coppertoys/schematic_graph.py) handles sheets, reused instances and pin groups. The [copper model](src/py/coppertoys/copper.py) covers pads, tracks, vias and saved fills. Check schematic grouping and physical connectivity separately against Pro readback. Project scripts choose candidates and scoring rules. The SDK supplies coordinates, geometry and evidence.

Bind edits to a baseline digest, preview actions and write a separate copy. Preserve unknown records and fields outside the authorized scope. [Client](src/py/coppertoys/client.py) and [Bridge](src/py/coppertoys/bridge) manage Pro interactions. The PCB binding checks launch identity against the current source. Other unsaved sheets remain unverified. Reopen in Pro before accepting native results.

## Entry points

| Entry point | Responsibility | Runtime |
|---|---|---|
| [coppertoys](src/py/coppertoys/_cli.py) | Project access, design primitives, native operations and evidence | Base Python install for saved projects. Pro for native operations |
| [ctc](packages/coppertoys_cruncher/src/py/coppertoys_cruncher/_cli.py) | Project workflows, review, assembly, rendering, export and verification | Python SDK |
| [ctc parts](packages/coppertoys_cruncher/src/py/coppertoys_cruncher/parts.py) | Fetch official library data and review embedded device identity, pins, pads and model bindings | SDK Pro library inspection and saved-report comparison |
| [coppertoys-openems](packages/coppertoys_openems/README.md) | Physical copper extraction, solver execution and offline reports | MIT adapter. A registered or explicitly selected external Python interpreter runs its self-contained worker with native openEMS and CSXCAD bindings |
| [coppertoys-kitherm](packages/coppertoys_kitherm/README.md) | Convert SDK copper and component data into portable thermal projects and optionally solve before publication | Independent GPL-3.0-or-later package with private KiTherm modules, SDK design extra and NumPy. The solver extra supplies SciPy and Gmsh |

## Contracts and evidence

TypeSpec defines [index v1](contracts/README.md). Review packages, variants and fabrication receipts have separate schemas and versions. A production package binds the design digest, native check digest, actual exports and assembly choices. Digests establish file identity. Parse geometry, layer order, holes, references and mounting sides independently. Compute pre-drill geometry and post-drill conductive area separately.

[SDK wheel tests](tests/wheel.sh) and [downstream wheel tests](packages/coppertoys_cruncher/tests/wheel.sh) cover the installed SDK and workflows. Check generated outputs independently and compare saved data with native editor readback and manufacturing exports. See [contributing](CONTRIBUTING.md).
