# What each check proves

Two pads can share a net name even when a gap separates their traces. A schematic query can find both pads. A copper check can find the gap. Keep the two results separate when you review a board.

## Design intent and physical connections

- [Schematic connections](schematics.md) identify the pins that belong together and their assigned pads. A reused sheet can have several instances. The instance path tells you which one you traced.
- [Copper connectivity](inspection.md#check-copper-connectivity) follows conductive shapes, including saved fills and plated holes. If a pour has changed, the saved fill can be out of date.
- [Trace geometry](inspection.md#check-trace-geometry) measures angles between trace centerlines. Pad edges and nearby pours can change the shape of the exposed copper.

## Editor checks and exported files

EasyEDA Pro runs DRC against the rules in the open design. A clean result applies to those rules and that revision. After a layout change, [refill and reopen a copy](inspection.md#native-operation-limits) before checking the copper again.

[Export verification](fabrication.md) compares the files on disk with a fresh calculation. Even a matching set can belong to the wrong variant. Check the order against the intended board, stackup, drill types and fitted parts.

## Predictions and measurements

A [simulation](simulation.md) predicts behavior under specified loads and boundary conditions. Record those assumptions with the result. Use the predicted hotspot to choose a probe location, then check the temperature on hardware.

## When checks disagree

First compare the [folder digest and board identifiers](projects.md) for each result. If they match, look for the first difference along the signal path. Compare the schematic pin, assigned pad, copper after refill and exported layer in that order. Keep the discrepancy open until you can explain it.
