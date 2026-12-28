---
version: alpha
name: CopperToys
description: Design conventions for schematics and a four-layer controller board.
omitted: [motion, rounded, spacing]
colors:
  paper: "#FFFFFF"
  primary: "#153C55"
  accent: "#006E78"
  secondary: "#486479"
  warning: "#933E2B"
typography:
  emphasis:
    fontWeight: 700
  regular:
    fontWeight: 400
components:
  product:
    textColor: "{colors.primary}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.emphasis}"
  sheet-title:
    textColor: "{colors.accent}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.emphasis}"
  section-heading:
    textColor: "{colors.accent}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.emphasis}"
  designator:
    textColor: "{colors.primary}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.emphasis}"
  value:
    textColor: "{colors.secondary}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.regular}"
  annotation:
    textColor: "{colors.secondary}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.regular}"
  caution:
    textColor: "{colors.warning}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.emphasis}"
---

# CopperToys hardware design

## Overview

You can trace a signal across sheets by its net name. The designator beside each connector or test point matches the marking on the board.

This controller board favors a continuous return path over a smaller outline. The example uses synthetic dimensions and has no approved fabrication stackup.

### Profile files

A reusable profile keeps this document and its four files together in Git. Each reference resolves relative to this document.

| File | What it defines |
| --- | --- |
| [`@easyeda/schematic.json`](easyeda/schematic.json) | Sheet geometry, section numbers, and native text sizes |
| [`@easyeda/pcb.json`](easyeda/pcb.json) | Layer roles, routing preferences, layout priorities, and silkscreen |
| [`@easyeda/rules.json`](easyeda/rules.json) | Sample EasyEDA Pro rule definitions and assignments |
| [`@easyeda/stackup.json`](easyeda/stackup.json) | Sample physical layer order and thicknesses in mil |

These files are for review only. The rule and stackup samples show the structure of data read from EasyEDA Pro. Neither sample has passed a native import test.

## Colors

Deep blue identifies the product and component designators. Teal marks sheet titles and functional sections. Blue-gray separates values and notes from designators. Brick red marks cautions.

Every caution starts with `CAUTION` so the warning survives grayscale printing. Wires, junctions, and symbol pins keep their native appearance.

## Typography

Product names, headings, and designators use bold text. Values and notes use regular text. Each text role in `schematic.json` links a component style to an EasyEDA `fontSize` value.

The silkscreen uses JetBrains Mono Bold for the model, revision, and pin labels. Bottom labels read left to right when you face the bottom of the board.

## Layout

### Schematic sheets

New A4 sheets have the long edge at the top. A style change preserves each sheet's size, identifier, and position in the document.

The header places the product and sheet title on the left. The revision, paper size, and page number sit on the right. A thin rule separates the header from the circuit.

Section numbers continue across sheets in reading order. A section starts with a number and a function, such as `03 Input protection`. The key parameter for that section, `5 V`, aligns with the right edge. Whitespace separates adjacent circuits.

A regulator and its feedback loop share one section. If the loop crosses a column boundary, the section spans both columns. Pin numbers and junctions stay clear of text.

### Board layout

Fixed connectors, mounting holes, keepouts, and the approved outline take precedence over area savings. The input capacitor sits beside the regulator's supply and return pins. The feedback trace stays clear of the switching loop.

| Copper layer | Intended use |
| --- | --- |
| L1 | Components and signals |
| L2 | Continuous ground reference for L1 |
| L3 | Power distribution and selected signals |
| L4 | Signals with a verified return path |

A layer name cannot establish a return path. For example, a split in the L3 copper can interrupt the return path for a trace on L4.

### Routing choices

The effective rule for the target net, layer, and region sets the permitted range. The example below applies to ordinary signals within that range.

| Width in this example | Meaning |
| --- | --- |
| 10 mil | Preferred width in open space |
| 8 mil | Default width in the editor |
| 6 mil | Local escape between pads where clearance permits |
| 4 mil | Rule minimum |

A trace that leaves a narrow pad gap returns to the preferred width once space permits. The default through via has a 20 mil outer diameter and a 12 mil drill. Component holes follow the footprint.

Power nets, differential pairs, impedance targets, and matched lengths require project rules. Missing requirements leave the affected routes open for review.

### Choosing a layout

Only candidates that meet the electrical, mechanical, and fabrication requirements qualify for comparison. A break in a required reference plane disqualifies a route.

Compare feasible layouts in this order. The first difference decides the result.

1. Less trace length without reference copper on noncritical signals.
2. Less ordinary signal length below the preferred width.
3. Fewer signal layer changes.
4. Less board area when the outline can change.

An unknown measurement leaves the comparison open. A fixed outline removes area from the comparison.

## Voice & Content Strategy

Sheet titles and engineering notes use Simplified Chinese. Part numbers, designators, and net names keep their original spelling. Each cross-sheet note names the destination sheet, designator, and pin.

A jumper note gives the factory setting and the effect of moving the jumper. A caution identifies the condition and its consequence.

## Components

### Designators and values

A resistor shows its designator and resistance. An integrated circuit shows its designator and part number. When two identical labels overlap, one stays visible. Both electrical attributes remain intact.

### Connectors and arrays

The pin 1 mark remains visible after assembly. An array index follows the physical board view. The caption names the viewing side, the connector orientation, and the first designator.

## Do's and Don'ts

### Review criteria

A schematic redraw preserves the device, symbol, footprint, electrical attributes, pin assignments, and unconnected pins. The PCB files remain byte-for-byte identical. The native PDF shows no clipped text or overlapping labels.

A PCB rule change requires a separate project copy. After you reopen the copy in a new session, the effective rules and stackup must match the approved changes.

The review separates new findings from existing ones. It covers the electrical checks on each sheet and the design rule checks on the board.

### Exceptions

| Situation | Required outcome |
| --- | --- |
| A label covers a junction | Move the label. Preserve the wire and its endpoints. |
| A redraw changes a net name, pin group, or no-connect marker | Reject the redraw. Identify the affected sheet and pin. |
| A target uses a different stackup | Report the mismatch before applying width or impedance rules. |
| A rule refers to a net or region on the source board | Confirm the target assignment. Preserve unrelated target rules. |
| A rule file contains an empty assignment list | Keep the target assignments unless the change explicitly calls for their removal. |
| An editor check is incomplete | Report the affected sheet or board. Leave the check unresolved. |
