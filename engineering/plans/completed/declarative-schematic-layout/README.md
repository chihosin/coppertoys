# Declarative schematic layout for new sheets

The [layout declaration](../../../../src/py/coppertoys/profiles/default/easyeda/schematic-layout.json) owns the default frame geometry. The [SDK guide](../../../../docs/sdk/mac-project.md#declarative-sheet-layout) describes editing, lookup and field units. The SDK resolves a draft once, saves its effective layout, and emits native frame attributes, strokes and artwork. Detached review can compare the selected declaration against a generated frame. The circuit bridge applies label settings only during initial placement on a blank sheet. This change leaves existing-project writers and redraw qualification unchanged.

## Local verification

- Run `bash tools/qualify.sh` from the repository root. The [layout tests](../../../../tests/test_schematic_layout.py) cover inheritance, invalid input, row and column spans, moved fields, alternate grid capacity and readback. The [bridge tests](../../../../tests/test_circuit_bridge.py) exercise label verification and target mismatch handling.
- The local Pro 4.1.140 comparison used disposable HALF_OFFLINE copies of an English A4 Orbit schematic. It used the LED example with a second connector, four functions and the same D1 designator clearance adjustment in both renders. The demonstration stopped before PCB import. No external project or production writer was qualified.
- Reopen each copy, run the schematic electrical check, read the native SVG and compare with the selected profile. The default had 45 matching text items and the [alternate](../../../../examples/design-profile/variants/left-logo/schematic-layout.json) had 54. Both had empty electrical-check and frame-finding lists. The four device selections, ten pin connections and ten named wire segments matched.
- Compare the A4 PDF render of the default with the previous table layout at 1270 pixels on the long edge. The PNG files matched byte for byte. The alternate used left-side artwork, two rows, five columns, reversed heading alignment and explicitly positioned wire labels.

## Review of the delivered drawing

The selected profile describes the saved drawing. The presets leave tool choice, task order, circuit placement and sheet grouping to the designer. Profile initialization is optional. The branded example carries fictional credits. The starter leaves them empty.

- Verified the same frame with different native primitive IDs and no generator metadata. A changed sheet number, caption or same-size brand file produced a finding. A rule through a heading produced a review warning even when it matched the layout declaration.
- Covered token-only and review-only profiles, disabled net labels, hidden folio separators, localized warnings on later sheets, standalone page previews and edits to visible template revision and company fields.
- Repeated detached checks on both saved Pro examples after the review changes. Both matched the counts above with no new findings. These checks used the existing saved copies. Other frame formats still need visual review.
