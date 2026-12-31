# Preview schematic blocks

Run `python examples/schematic_blocks.py > "$OUT/filter.svg"` from a checkout
with the SDK installed. Choose an output directory outside the project. Open
the SVG and follow DRIVE between U1 and R1. FILTERED_OUTPUT appears at three
ports across two blocks. C1 uses a rotated symbol.

## New circuit

1. Resolve a circuit v2 spec against the selected library records. Include
   each symbol's local body `bounds` as `[xmin, ymin, xmax, ymax]`. Use
   schematic units of 0.254 mm with Y up. The resolver applies rotation and
   translation to these bounds and each pin.
2. Assign each component a functional `group`. The `groups` argument
   overrides component groups by reference. Ungrouped parts share the
   Circuit block. Set `net_roles` only from confirmed electrical evidence.
   Roles are `signal` by default, `supply`, or `ground`.
3. Inspect the result and save the SVG outside the project.

```python
from coppertoys.schematic_blocks import layout_blocks, render_blocks_svg
from coppertoys.terminals import resolve_terminals

resolved = resolve_terminals(spec, libraries)
plan = layout_blocks(
    resolved,
    groups={"U1": "Driver", "R1": "Driver", "C1": "Output", "J1": "Output"},
    net_roles={"VCC": "supply", "GND": "ground"},
)
print(plan["status"], plan["unresolved"])
for collision in plan["collisions"]:
    print([plan["items"][i] for i in collision["items"]])
(out / "blocks.svg").write_text(render_blocks_svg(plan), encoding="utf-8")
```

## Read-only review

- Compare `components` with the resolved input. Anchors, bounds and pin
  positions move together. Rectangles show symbol envelopes. The preview
  omits internal artwork and estimates text widths with a monospace font.
- Inspect the named ports. The planner tries a straight wire for two
  facing pins on the same signal in one block. Shared nets, signals with
  extra pad endpoints and obstructed paths keep their labels. Only
  explicitly assigned supplies and grounds get symbols.
- Check `source_diagnostics` for original stub collisions. The preview
  recomputes collisions after placement. `audit_blocks(plan)` checks the
  drawing items for overlapping bodies, text and strokes. It excludes
  intended pin contacts. Tight pin spacing can leave collisions marked
  in red. Missing geometry and unresolved terminal evidence also keep
  the preview `unverified`.
- Treat `preview` as a drawing for review. Check connectivity, ERC and
  native appearance separately. The planner never opens Pro.

## Existing schematic redraw

Check PCB completeness first. Stop if it is incomplete. Bind each source
reference to its sheet instance. Use one unambiguous circuit map per preview.
Keep source net labels and ports until their exact identities are known.
Never remove nearby marks based on distance. Compare component identities,
pin assignments, net names, cross-sheet links and PCB connections before
and after any separately authorized redraw. Use a fresh HALF_OFFLINE copy
for native checks. Deliver only the preview until you verify the reopened
project in Pro.
