# PCB output evidence and guided handoff

The SDK implementation for 17A through 18B and the Help changes for 19A are complete. [Acceptance](acceptance.md) records the checks. [Desktop startup and interaction review](../../active/pcb-verification/README.md) remain open. Phase 18C gathered evidence only.

| Unit | Implementation decision | Regression |
| --- | --- | --- |
| 17A | Keep the raw mirror flag and profile assertion distinct from paired ink and absolute glyph evidence. Reject cropped, ambiguous or unmatched controls. | [Printed legends](../../../../tests/test_printed_legend.py) |
| 17B | Bind each paste face to the registered archive. Intersect windows with physical drill sweeps. Report uncertain windows and count each via once. | [Artwork](../../../../tests/test_artwork.py) and [layer registration](../../../../tests/test_four_layer_artwork.py) |
| 17C | Compare route multisets on the same project, Board and PCB. Preserve raw counts and compare native connectivity separately. | [Saved routes](../../../../tests/test_route_checks.py) and [reopen](../../../../tests/test_refill_session.py) |
| 18A | Keep row and location counts separate. A site links to the full report. The CLI requires both `--summary` and `--sites`. | [Board review](../../../../tests/test_board_review.py) |
| 18B | Recheck the selected location on bound copper. Draw two aligned native views and an optional registered film crop. Keep the top-view frame on both sides. | [Site inspection](../../../../tests/test_inspection_copper.py) |
| 19A | Reuse the two existing Skills. Preserve earlier decisions, delegated scope and placement holds. | [Guided cases](../coppertoys-help/acceptance.md) |

See the [inspection guide](../../../../docs/sdk/pcb-inspection.md) for inputs and outputs. [Phase 20](../pcb-routing-style/README.md) extends saved comparisons to signed arcs and adds routing examples to the same location viewer. Neither changes the editor's writing defaults or authorizes a repair.
