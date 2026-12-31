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
  key-parameter:
    textColor: "{colors.secondary}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.emphasis}"
  caution:
    textColor: "{colors.warning}"
    backgroundColor: "{colors.paper}"
    typography: "{typography.regular}"
---

# CopperToys hardware design

## Overview

You can trace a signal across sheets by its net name. The designator beside each connector or test point matches the marking on the board.

This controller board favors a continuous return path over a smaller outline. The example uses synthetic dimensions and has no approved fabrication stackup.

### Profile files

A reusable profile keeps this document and its six files together in Git. Each reference resolves relative to this document.

| File | What it defines |
| --- | --- |
| [`@brand.svg`](brand.svg) | Optional CopperToys mark at the right edge of the schematic footer |
| [`@easyeda/schematic.json`](easyeda/schematic.json) | Sheet geometry, section numbers, and native text sizes |
| [`@easyeda/schematic-layout.json`](easyeda/schematic-layout.json) | Frame, footer cells, section grid and native label placement |
| [`@easyeda/pcb.json`](easyeda/pcb.json) | Layer roles, routing preferences, layout priorities, and silkscreen |
| [`@easyeda/rules.json`](easyeda/rules.json) | Sample EasyEDA Pro rule definitions and assignments |
| [`@easyeda/stackup.json`](easyeda/stackup.json) | Sample physical layer order and thicknesses in mil |

New schematic projects can use the sheet style and brand mark. The three board files are for review only. The rule and stackup samples show the structure of data read from EasyEDA Pro. Neither sample has passed a native import test.

### Brand mark

The example uses the print version of the horizontal CopperToys logo. Replace brand.svg with your own outlined artwork or change both paths in the table to a subfolder containing brand.svg. Remove the row to omit the mark. New sheets embed the artwork in the configured logo cell and reserve space for the credits.

## Colors

Deep blue identifies the product and component designators. Teal marks sheet titles and functional sections. Blue-gray separates values and notes from designators. Brick red marks cautions.

Every caution starts with the selected language’s warning word (`CAUTION` in English) so the warning survives grayscale printing. Wires, junctions, and symbol pins keep their native appearance.

## Typography

Product names, headings, and designators use bold text. Values and notes use regular text. Each text role in `schematic.json` links a component style to an EasyEDA `fontSize` value.

The silkscreen uses JetBrains Mono Bold for the model, revision, and pin labels. Bottom labels read left to right when you face the bottom of the board.

## Layout

### Layout configuration

The linked schematic-layout.json defines the frame and annotation placement. These notes describe the supplied preset. Project overrides take precedence. Layout settings describe the finished drawing and leave the choice of design tools and workflow open.

Keep colors and weights in the tokens above. Use schematic.json for native font sizes, title block data, page margins, language and numbering. Use the layout file for line styles, header anchors, footer cells, logo dimensions, functional sections and label offsets. Keep identifiers and electrical names unchanged.

### Schematic sheets

The preset uses A4 landscape. A styling change preserves each existing sheet's size, identifier and position in the document.

The default header puts the product and sheet title on the left, a short technical topic in the center and the revision, paper size and page count on the right. A deep blue rule separates it from the circuit. Cross-sheet notes sit above a compact title block with thin blue-gray rules.

### Drawing identification

The drawing identifies each sheet by its logical path and .esch2 basename. Never print an absolute workstation path. The default footer groups sheet identity and software versions, document details and drawing credits in separate columns. Short columns can share space. The optional logo occupies a full-height cell on the right. Offline creation records the generator alone unless the caller supplies an editor.

Set project values in the titleBlock object in schematic.json. Each page may override them. The auto date records the local creation day. The revision identifies the design issue independently of the software version. Use a dash for an unidentified drafter. Show checking and approval credits only when supplied. A printed name does not certify a review.

This example uses fictional credits and document number CT-SCH-001. Replace the sample names or clear the fields before using the profile for a real project.

### Functional sections

The default grid fits up to four optional functions in two columns. A teal heading, right-aligned key parameter and fine underline identify each group. The last group spans a partially filled row. The circuit determines which groups belong together and how much space each needs. Keep the drawing grid in the viewer, outside the circuit geometry.

Section numbers continue across sheets in reading order. A section starts with a number and a function, such as `03 Input protection`. The key parameter for that section, `5 V`, aligns with the right edge. Whitespace separates adjacent circuits.

Keep related circuitry easy to trace, for example a regulator and its feedback loop. Pin numbers and junctions stay clear of text.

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

This example selects `orthogonal-45` for [route review](../../docs/sdk/pcb-inspection.md#review-directions-and-rounded-bends). Keep a short step when the direct connection would be oblique. Use `routingPreferences.netStyles` for named routes with agreed rounded transitions. Check both members of a declared pair.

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

Use the user's requested drawing language for sheet titles, section headings, notes, warnings and captions. Keep the project's chosen language unless the user overrides it. For a new project without a language preference, follow the user's language. Fall back to English when no preference is available. CopperToys defaults and examples use English. Part numbers, designators, and net names keep their original spelling. Each cross-sheet note names the destination sheet, designator, and pin.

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
