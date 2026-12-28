# Python SDK and command reference

GitHub reference pages track Main. Check your [installed channel and version](start.md#updates) before using a new function or option.

## Python SDK

| Entry point | Purpose | Details |
| --- | --- | --- |
| `Project.read` | Read the saved directory and its Board entries | [Read with Python](project.md#read-with-python) |
| `EasyEDADesign.from_file` | Open a design for queries and proposed changes | [Schematic connections](schematics.md) · [Design workflow](../NativeDesign.md) |
| `PCB.inspect` and `PCB.rules` | Look up footprints, traces and rule definitions | [Layout queries](design.md#inspect-a-net) · [Rule scope](../PCB.md#rule-scope) |
| `CopperBoard.audit` | Check connectivity in the saved copper | [Copper checks](inspection.md#check-copper-connectivity) |
| `quality.routing_profile` | Measure segments and junction angles | [Trace geometry](inspection.md#check-trace-geometry) |

See the full [API inventory](../sdk/api.csv), [supported interfaces](../sdk/support.md) and [compatibility notes](../sdk/compatibility.md). For component data, see [schematics](../Schematic.md) and [libraries](../Library.md).

## Command line

Use `coppertoys` for [project queries](project.md), native operations and [agent setup](agent.md). Use `ctc` for drawings and exports.

Check the installed versions and list the commands available in your installation.

```sh
coppertoys status
coppertoys --help
ctc --version
coppertoys-kitherm --help
coppertoys-openems --help
```

- [Cruncher](../../packages/coppertoys_cruncher/README.md) exports drawings, assembly data, films and 3D models.
- [KiTherm](../../packages/coppertoys_kitherm/README.md) converts copper to a thermal model and solves temperature fields on supported platforms.
- [openEMS adapter](../../packages/coppertoys_openems/README.md) prepares transmission lines and field plots with a separate solver.

## Troubleshooting

| Symptom | Check first |
| --- | --- |
| A recent edit is missing | [Saved files and editor state](projects.md#saved-files-and-editor-state) |
| A pin has no matching pad | [Sheet instance and footprint assignment](schematics.md#read-the-results) |
| A rule has no usable limit | [Rule scope and unresolved selectors](../PCB.md#rule-scope) |
| A part is missing in the 3D view | [Model sources and assembly plans](../SOLID.md#model-sources-and-assembly-plans) |
