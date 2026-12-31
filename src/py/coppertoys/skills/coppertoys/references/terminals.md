# Check pin assignments before drawing a circuit

Use `coppertoys.terminals` offline. Native `circuit build` and `circuit check` accept v1 only.
Keep the original project unchanged. Never strip v2 fields to make a preview writable.

## Prepare a new design

1. Select one exact `matches` entry per reference from a saved `lib inspect` result. Check the LCSC number, device, symbol and footprint IDs.
2. List every symbol pin by number and name. Record all matching physical `padId` values, including repeated pad numbers.
3. Give each assignment a `source` such as a datasheet revision and table, a circuit requirement or an unresolved question.
4. Use `connected` with a named net, `nc` for an explicit no-connect, `mechanical` for a non-electrical terminal or `unverified` for a missing decision. Only `connected` accepts `net`.
5. List pads without a symbol pin in `pad_only`, keyed by local pad ID. Use the actual pad number, including an empty string for unnumbered mechanical pads. For an exposed pad, add `"role": "exposed"`. Follow the device datasheet. Never infer ground from a name.
6. Record each permanent internal short once in `shorts`. For a four-pin switch, group pins by pole. Keep the two poles separate. Check the contact drawing for the exact package.

This synthetic example has two devices on one signal. Each has two lands on pin 1 and one mechanical peg.

```python
from coppertoys.terminals import resolve_terminals

identity = {"lcsc": "C123", "device": "a"*32, "symbol": "b"*32, "footprint": "c"*32}
library = {
    **identity,
    "pins": [{"pinId": "a", "pinNumber": "1", "pinName": "A",
              "x": -30, "y": 0, "side": "left"}],
    "pads": [{"padId": "p1", "padNumber": "1"},
             {"padId": "p2", "padNumber": "1"},
             {"padId": "peg", "padNumber": ""}],
}
part = {
    **identity, "ref": "J1", "anchor": [100, 100], "rotation": 90,
    "pins": {"1": {"name": "A", "state": "connected", "net": "SIG",
                   "pad_ids": ["p1", "p2"], "source": "Diagram A"}},
    "pad_only": {"peg": {"number": "", "state": "mechanical", "source": "Drawing B"}},
}
second = {**part, "ref": "J2", "anchor": [300, 100]}
spec = {"schema_version": 2, "components": [part, second]}
plan = resolve_terminals(spec, {"J1": library, "J2": library})
assert plan["status"] == "verified" and not plan["native_verified"]
assert plan["wires"][0]["line"] == [100, 70, 100, 35]
```

Use `read_spec(path, allow_preview=True)` from `coppertoys.circuit` for JSON files. Keep the v1 identity fields and integer anchors.
Optional component fields include `group`, `value`, and counterclockwise `rotation` of 0, 90, 180 or 270 degrees.
For a switch, one short can look like `{"pins": ["1", "2"], "source": "Drawing A, pole 1"}`.
Place each short in the component's `shorts` array. Conflicting assignments on one pole raise `INVALID_CIRCUIT_SPEC`.

Coordinates use 0.01 inch units with Y up. Supply measured local symbol body bounds as `library["bounds"] = [xmin, ymin, xmax, ymax]` when available.
The plan rotates the bounds, endpoints and outward directions into sheet coordinates.
Check `diagnostics` for unresolved assignments, single poles, nets without symbol pins and stub collisions.
Each repeated pad number and each permanently shorted group counts as one pole.

## Check a saved design

Check owner IDs in the PCB records and schematic attributes. A conflicting or empty ID can invalidate the match.

Read the closed project with `Project.read(manifest)` to record the directory digest.
For discovery, inspect `Schematic(project, board_uuid).graph()` from `coppertoys.schematic`.
Check each pin's `nc`, `nc_source`, instance, owner and pads. A missing wire alone cannot establish NC.

Compare the complete plan with `audit_terminals(plan, Schematic(project, board_uuid))` from `coppertoys.terminals`.
Review the returned groups, pads, digest and diagnostics. The audit requires unique references, exact pin IDs and locations, explicit NC for unused symbol pins, exact net names and matching PCB pad ownership.
Use the occurrence graph for reused references or aliases. Compare revisions separately with `coppertoys.profiles.equivalence.compare_circuit`.

A verified preview covers the supplied evidence only. The saved audit checks terminal groups, without requiring the original wire shape.
Verify sourcing, actual copper and native ERC independently. Follow the [native verification workflow](native-design.md) on a fresh copy before delivery.
