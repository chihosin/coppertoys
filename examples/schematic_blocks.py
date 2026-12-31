"""Print a read-only schematic preview of a synthetic output filter as SVG."""

from coppertoys.schematic_blocks import layout_blocks, render_blocks_svg
from coppertoys.terminals import resolve_terminals


def preview():
    components = []
    libraries = {}

    def add(ref, value, rows, rotation=0):
        index = len(components) + 1
        identity = {
            "lcsc": f"C{index}",
            "device": f"{index:032x}",
            "symbol": f"{index + 10:032x}",
            "footprint": f"{index + 20:032x}",
        }
        pins = {}
        symbols = []
        pads = []
        for n, (name, x, y, side, net) in enumerate(rows, 1):
            number = str(n)
            pad_id = f"pad{n}"
            pins[number] = {
                "name": name,
                "state": "connected",
                "net": net,
                "pad_ids": [pad_id],
                "source": "Synthetic filter",
            }
            symbols.append(
                {
                    "pinNumber": number,
                    "pinId": f"pin{n}",
                    "pinName": name,
                    "side": side,
                    "x": x,
                    "y": y,
                }
            )
            pads.append({"padNumber": number, "padId": pad_id})
        components.append(
            {
                **identity,
                "ref": ref,
                "value": value,
                "anchor": [200 * index, 0],
                "rotation": rotation,
                "pins": pins,
            }
        )
        libraries[ref] = {
            **identity,
            "bounds": [-28, -20, 28, 20],
            "pins": symbols,
            "pads": pads,
        }

    add(
        "U1",
        "Driver",
        [
            ("V+", -38, 10, "left", "VCC"),
            ("V-", -38, -10, "left", "GND"),
            ("OUT", 38, 0, "right", "DRIVE"),
        ],
    )
    add(
        "R1",
        "100 R",
        [
            ("1", -38, 0, "left", "DRIVE"),
            ("2", 38, 0, "right", "FILTERED_OUTPUT"),
        ],
    )
    add(
        "C1",
        "1 nF",
        [
            ("1", 38, 0, "right", "FILTERED_OUTPUT"),
            ("2", -38, 0, "left", "GND"),
        ],
        rotation=90,
    )
    add(
        "J1",
        "Header",
        [
            ("1", -38, 10, "left", "FILTERED_OUTPUT"),
            ("2", -38, -10, "left", "GND"),
            ("3", 38, 0, "right", "VCC"),
        ],
    )
    resolved = resolve_terminals(
        {"schema_version": 2, "components": components}, libraries
    )
    return layout_blocks(
        resolved,
        groups={
            "U1": "Driver",
            "R1": "Driver",
            "C1": "Output filter",
            "J1": "Output filter",
        },
        net_roles={"VCC": "supply", "GND": "ground"},
    )


if __name__ == "__main__":
    plan = preview()
    if plan["status"] != "preview":
        raise SystemExit((plan["unresolved"], plan["collisions"]))
    print(render_blocks_svg(plan))
