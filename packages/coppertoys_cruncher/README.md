# CopperToys Cruncher workflow commands

Use the Python CLI to read folder projects saved by EasyEDA Pro and generate assembly tables, drawings and review packages. The workflow connects to a managed copy in Pro for editor status checks and edit verification.

![The Simcom A7680C Shield bare board and the same board with 54 component models](https://raw.githubusercontent.com/chihosin/coppertoys/main/docs/images/a7680c-shield-assembly.png)

The [Simcom A7680C Shield case study](https://github.com/chihosin/coppertoys/blob/main/docs/Simcom-A7680C-Shield.md#from-schematic-to-placement) combines Cruncher's board export and placement data with separate STEP models in Blender. [Try the Orbit example](https://github.com/chihosin/coppertoys/blob/main/docs/Orbit.md#rotate-the-board) to export a bare board as an interactive 3D model and check its Gerber and drill files.

## Installation and first query

Use the matching SDK and Cruncher wheels from a single
[GitHub Release](https://github.com/chihosin/coppertoys/blob/main/docs/GettingStarted.md#install-from-github-releases) or install from source below.
Cruncher 0.6.0 requires SDK `>=0.6.0,<0.7`. Run `ctc --build-info` to see the managed channel and Main commit.
Use a Python 3.12 environment. The SDK films extra
enables manufacturing film readback. Offline commands work with a saved project.

```sh
ctc version
```

For a source installation, run the following at the
[repository root](https://github.com/chihosin/coppertoys/blob/main/README.md). See [contributing](https://github.com/chihosin/coppertoys/blob/main/CONTRIBUTING.md)
for the development tools. Later examples assume an activated environment.

```sh
uv sync --locked --python 3.12 --all-packages --all-extras
. .venv/bin/activate
coppertoys-cruncher version
ctc --build-info
```

`ctc`, `coppertoys-cruncher` and `python -m coppertoys_cruncher` share an entry point. `version`, `-V` and `--version` show workflow, SDK and Python versions and format support. `--build-info` returns JSON with `null` for missing optional library versions. When using wheels, install both workflow and SDK in one environment. The SDK command `coppertoys` has its own help and version.

Use the [native parts review](https://github.com/chihosin/coppertoys/blob/main/src/py/coppertoys/skills/coppertoys/references/parts.md) to query the official Pro library with `ctc parts fetch --session "$SESSION" --lcsc C21190 --out part.json`. Run `ctc parts compare` with the saved report and a selected embedded device. The comparison uses SDK library checks and leaves the project unchanged.

Set `PROJECT` to the saved `.eprj3` manifest path. Preserve adjacent PCB, configuration, sheet and resource files. Run examples outside the project and use fresh output names each time. Substitute real references and net names from the project.

```sh
ctc native-index --path "$PROJECT"
ctc native-index --path "$PROJECT" --board "$BOARD" --net GND
```

The first command lists `boards` and the entire directory's `sha256`. Assign the target Board's `uuid` to `BOARD` and the original digest to `SHA`. Select a board for multiboard net queries. The second command returns pins, net settings and matching copper records. Perform a separate [native check](https://github.com/chihosin/coppertoys/blob/main/docs/native.md) for copper connectivity.

Python `native-index --out FILE` also publishes stdout JSON to a fresh file. The parent must exist and support hard links. On a name collision, keep the original and retry with another name.

## Find commands by task

| Task | Commands and entry points |
| --- | --- |
| Create projects and verify sheet instances and pins | [project and sch](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/Schematic.md) |
| Inspect rules, move references and check properties and ratsnest visibility | [pcb and native-display](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/PCB.md) |
| Check model portability, extract or relink local libraries | [health and project-lib](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/Library.md) |
| Compare assembly plans and export purchase lists and placement coordinates | [variant, bom, pnp and jlc](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/Assembly.md) |
| Draw multilayer boards and assembly illustrations | [pcb-svg and toon](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/PCB-SVG.md) |
| Generate markers, write copies and clean up using run records | [vdoc and pcb clean](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/Virtual.md) |
| Review by net and package sources and assets | [design and megamaid](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/Design.md) |
| Bind sessions, inspect selections and locate components | [desktop, daemon and plugin](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/Desktop.md) |
| Generate independent artwork, capture Pro output and deliver files | [fab, native-fab and export](https://github.com/chihosin/coppertoys/blob/main/docs/Fabrication.md) |
| Create 3D assemblies, previews and fixtures | [step, glb and pcb-layer-step](https://github.com/chihosin/coppertoys/blob/main/docs/SOLID.md) |

## Runtime conventions

Python usually writes one JSON object to stdout. Success returns 0. Project, file and workstation errors usually return 1. Read `error.code` and `error.message`. `health --fail-on-issues` also returns 1 for findings while providing the report. Argument errors return 2 with help on stderr. Place one global logging option from `--quiet`, `--verbose` or `--log-level` before the subcommand.

Cruncher provides offline indexing, tables, drawings, manufacturing, 3D and review commands and manages desktop sessions, `--live`, native readback and library relinking. Managed sessions verify only the saved copy and current PCB. Choose a fresh directory for every project change.
