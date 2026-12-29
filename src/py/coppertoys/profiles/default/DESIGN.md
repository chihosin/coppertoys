---
{
  "version": "alpha",
  "name": "CopperToys",
  "description": "Schematic conventions for new EasyEDA Pro projects.",
  "omitted": [
    "motion",
    "rounded",
    "spacing"
  ],
  "colors": {
    "paper": "#FFFFFF",
    "primary": "#153C55",
    "accent": "#006E78",
    "secondary": "#486479",
    "warning": "#933E2B"
  },
  "typography": {
    "emphasis": {
      "fontWeight": 700
    },
    "regular": {
      "fontWeight": 400
    }
  },
  "components": {
    "product": {
      "textColor": "{colors.primary}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.emphasis}"
    },
    "sheet-title": {
      "textColor": "{colors.accent}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.emphasis}"
    },
    "section-heading": {
      "textColor": "{colors.accent}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.emphasis}"
    },
    "designator": {
      "textColor": "{colors.primary}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.emphasis}"
    },
    "value": {
      "textColor": "{colors.secondary}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.regular}"
    },
    "annotation": {
      "textColor": "{colors.secondary}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.regular}"
    },
    "caution": {
      "textColor": "{colors.warning}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.regular}"
    },
    "key-parameter": {
      "textColor": "{colors.secondary}",
      "backgroundColor": "{colors.paper}",
      "typography": "{typography.emphasis}"
    }
  }
}
---

# CopperToys schematic design

## Overview

Use [`@easyeda/schematic.json`](easyeda/schematic.json) for new page geometry, section numbering and native text sizes. Use [`@easyeda/schematic-layout.json`](easyeda/schematic-layout.json) for frame geometry, field placement, merged cells, section layout and label alignment. Keep all three files together. Edit the colors, typography and component styles above to customize this project.

### Optional brand mark

Place a static SVG named brand.svg in this folder or one of its subfolders. To enable the mark, copy the following line out of the example block and adjust the relative path. Removing the line leaves the footer unbranded.

```markdown
Brand mark [`@assets/brand.svg`](assets/brand.svg)
```

Use a positive viewBox and convert lettering to paths. The print version must be self-contained. New sheets embed the mark in the configured logo cell and keep its aspect ratio. The organization name remains a separate field.

## Colors

Deep blue identifies the product and component designators. Teal marks sheet titles and functional sections. Blue-gray separates values and notes from designators. Brick red marks cautions.

Every caution starts with the selected language’s warning word (`CAUTION` in English) so the warning survives grayscale printing. Wires, junctions, and symbol pins keep their native appearance.

## Typography

Product names, headings, and designators use bold text. Values and notes use regular text. Each text role in `schematic.json` links a component style to an EasyEDA `fontSize` value.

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

The starter uses revision A. Leave drawnBy, checkedBy, approvedBy, documentNumber and company empty until the project supplies them.

### Functional sections

The default grid fits up to four optional functions in two columns. A teal heading, right-aligned key parameter and fine underline identify each group. The last group spans a partially filled row. The circuit determines which groups belong together and how much space each needs. Keep the drawing grid in the viewer, outside the circuit geometry.

Section numbers continue across sheets in reading order. A section starts with a number and a function, such as `03 Input protection`. The key parameter for that section, `5 V`, aligns with the right edge. Whitespace separates adjacent circuits.

Keep related circuitry easy to trace, for example a regulator and its feedback loop. Pin numbers and junctions stay clear of text.

## Voice & Content Strategy

Use the user's requested drawing language for sheet titles, section headings, notes, warnings and captions. Keep the project's chosen language unless the user overrides it. For a new project without a language preference, follow the user's language. Fall back to English when no preference is available. CopperToys defaults and examples use English. Part numbers, designators, and net names keep their original spelling. Each cross-sheet note names the destination sheet, designator, and pin.

A jumper note gives the factory setting and the effect of moving the jumper. A caution identifies the condition and its consequence.

## Components

### Designators and values

A resistor shows its designator and resistance. An integrated circuit shows its designator and part number. When two identical labels overlap, one stays visible. Both electrical attributes remain intact.

## Do's and Don'ts

Keep labels clear of junctions and pins. Preserve device identities, electrical properties and connections. The drawing should be legible in color and grayscale at its intended print size.
