# Check constraints before changing a layout

Start with the [schematic connections](schematics.md). On the A7680C Shield, the RF feed needs a continuous return path, while the antenna needs a copper keepout on all four layers. Compare the [routes and copper pours](../Simcom-A7680C-Shield.md#routing-around-the-antenna) before checking the filled board.

## Start with constraints

[Read the saved project](project.md) first. Match [schematic pins](../Schematic.md) to the physical pads, check the [footprints](../Library.md) and lock connectors, mounting holes and antenna clearance. On the [A7680C Shield](../Simcom-A7680C-Shield.md#from-schematic-to-placement), moving USB-C just 0.06 mm changed the board-edge margin.

## Inspect a net

Keep `MANIFEST` and `BOARD` from the [project index](project.md). In Bash, replace these values with a reference and net on your board. The script uses the SDK design dependencies.

```sh
export REF="U2"
export NET="RF_MAIN"
```

Save the following script as `inspect_net.py` outside the project. Run `coppertoys python inspect_net.py` to inspect the top layer and the rules for that net.

```python
from os import environ
from coppertoys import Project
from coppertoys.pcb import PCB

project = Project.read(environ["MANIFEST"])
pcb = PCB(project, environ["BOARD"])
ref, net = environ["REF"], environ["NET"]
print(pcb.inspect(refs=[ref], nets=[net], layers=[1]))
print(pcb.rules(net=net))
```

Check the Board and PCB identifiers in the first result. In the second, review `unresolved` before using any width or clearance. For rules that depend on a region or another net, supply the [rule scope](../PCB.md#rule-scope) explicitly.

## Read an Orbit pad

The animation uses the design API for pad and layer queries. Set `MANIFEST` to the generated [Orbit manifest](../Orbit.md#inspect-the-copper) and export it to the Python process. Save this example as `trace.py` and run `coppertoys python trace.py`.

```python
from os import environ
from coppertoys import EasyEDADesign

pcb = EasyEDADesign.from_file(environ["MANIFEST"]).pcb
print(pcb.pad("U1", "6").net.name)
print(pcb.copper_layers, len(pcb.segments))
```

Expect `CH06`, then `(1, 2) 152`. The two layer IDs describe the copper stack. The segment count covers the entire board.

## Preview a candidate

1. Keep connector positions, mounting holes and keepouts fixed. Plan the route and its return path on the actual stackup.
2. Compare the preview with the [saved revision](projects.md). Inspect each proposed change, including its layer and units. See [PCB edit previews](../PCB.md#before-editing).
3. If the source digest has changed, discard the preview and start again. Otherwise, use a [fresh copy for native checks](inspection.md#native-operation-limits) and verify the copper after refill.
