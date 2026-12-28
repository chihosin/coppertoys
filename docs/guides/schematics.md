# Trace a schematic net to PCB pads

Which pads belong to a signal on the schematic? On the [A7680C Shield](../Simcom-A7680C-Shield.md#where-does-the-field-concentrate), the RF feed starts at pin 32 of U2. You can trace the same relationship on a saved board with linked schematic sheets.

## Match a net to its pads

[Identify the board](project.md) and keep `MANIFEST` and `BOARD` set. Choose the exact net name from a linked schematic sheet. Orbit has no schematic. For PCB-only designs, [look up a pad directly](design.md#read-an-orbit-pad).

Replace the example name in Bash.

```sh
export NET="RF_MAIN"
```

Save this read-only example as `trace_pins.py` outside the project and run `coppertoys python trace_pins.py` in the same terminal.

```python
from os import environ
from coppertoys import EasyEDADesign

with EasyEDADesign.from_file(environ["MANIFEST"], board=environ["BOARD"]) as design:
    net = design.get_net(environ["NET"])
    if net is None:
        raise ValueError("Unknown schematic net")
    for link in design.connections():
        if link.net is net:
            print(link.occurrence.sheet_instance_path, link.terminal.designator,
                  link.terminal.pin, link.pcb_net_name)
            for pad in link.pads:
                print(pad.number, pad.local_id, pad.center)
```

## Read the results

The first line for each connection identifies the sheet instance, component, pin and PCB net. Each following line gives a pad number, local ID and center in millimeters. Keep the instance path when a sheet appears more than once. Multiple pads can share a number.

If you see `Unknown schematic net`, check the spelling and selected Board. If a pin has no pad rows, check its [footprint assignment](../Library.md) before changing the layout.

Once the assignments match, [check for a physical copper path](inspection.md#check-copper-connectivity). See the [schematic API](../Schematic.md) for pin groups and repeated sheets.
