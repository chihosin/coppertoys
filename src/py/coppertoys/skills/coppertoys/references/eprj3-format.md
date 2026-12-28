# Understand and inspect EPRJ3 records

Use the Python SDK for supported reads and edits and the local EasyEDA Pro API for native operations. This guide explains the saved format and how to investigate an unfamiliar field without guessing. Consult the official [folder project specification](https://github.com/easyeda/easyeda-eprj3-format), [V3 file format overview](https://github.com/easyeda/easyeda-client-cli/blob/5452c638fca802ea29e27277479a56d869feb10a/easyeda-format.md) and [primitive and document definitions](https://easyeda.github.io/easyeda-format-skill/) as reference documentation. Check the definitions against the installed Pro version and the actual saved record. Use the supported native APIs when a record cannot be interpreted safely.

## Project folder and scopes

- The single `.eprj3` file is a JSON manifest, not the entire design. Keep its parent directory intact. The `profile` associates board, schematic, sheet and PCB UUIDs with their owners. Titles and filenames are labels and may differ from those identifiers.
- A normal saved folder contains schematic source (`.esch2`), PCB source (`.epcb2`), configuration (`.ecfg`), and sometimes instance data (`.eins`), assembly variants, panel files and resources. `Project.read(manifest)` inventories every file and resolves the supported record streams. Keep all other files intact even if their contents are unfamiliar. A valid manifest alone cannot prove all sheets or copper exist.
- The compressed `.epro2` archive and SQLite `.eprj2` database have distinct entry points. Use the installed editor for database operations and work on an independent verified folder copy for direct SDK edits.

## Record stream and identity

A saved stream is composed of line records with a JSON header and a JSON body separated by `||`, typically followed by `|` and a line ending. The header describes record type, local identifier and sometimes a revision ticket. For example, this synthetic line illustrates the envelope only:

```text
{"type":"EXAMPLE","id":"local-1","ticket":1}||{"example":true}|
```

This line illustrates the record envelope only. Use the SDK stream parser so quoted delimiter characters cannot be mistaken for structure. Saved projects supported here use `DOCHEAD` records with a document UUID and `docType`; `META` supplies document metadata and associations. In the SDK, `Atom.location()` exposes file, document, line, type and ID. Treat the document UUID and record identity together as the source address. Some local IDs (for example `NET` and `PAD_NET`) are serialized composite keys; decode them as JSON rather than splitting text.

Native V3 log semantics use revision tickets and document client metadata to resolve competing updates. Deletions can appear as empty record bodies or document deletion records. The SDK's `Stream.parse` reads the saved stream, preserves original bytes and locations, handles empty-body deletions and detects conflicting or duplicate definitions. It is a reader for supported saved snapshots, not a general log merge implementation. Never fabricate revision tickets, client IDs or a replacement record sequence in an attempt to resolve ambiguous history.

## Units, transforms and layers

| Context | Convention |
| --- | --- |
| Raw PCB and footprint geometry | mil; commonly Y up |
| Raw schematic and symbol geometry | units of 10 mil |
| SDK design and PCB coordinates | millimetres, Y down |
| SDK symbol SVG output | 0.01-inch units, Y down |

Convert lengths once at the appropriate API boundary (1 mil = 0.0254 mm; 10 mil = 0.254 mm). For raw PCB coordinates in a common origin, `(x, y)` maps to `(x * 0.0254, -y * 0.0254)` in SDK millimetres. Distinguish the saved document origin from a normalized editor canvas origin. Native angles are counterclockwise degrees; mirroring, footprint placement, individual pad rotation and local shape coordinates must be composed using the SDK transform. Verify the actual returned frame before applying an offset.

Use actual layer declarations to resolve copper stack order and side; layer IDs are identifiers rather than a physical ordering. On ordinary Pro boards, top and bottom copper commonly use IDs 1 and 2. Use SDK pad and film readers for multi-layer lands, plated and non-plated drills, slots, masks, paste and outlines. A rectangular pad corner parameter is relative to the shorter side; do not interpret it as an absolute radius. See [footprints and pads](sdk.md) and [native design](native-design.md).

## Document relationships and electrical meaning

| Records | Interpretation and checks |
| --- | --- |
| `DOCHEAD`, `META` | Document scope, owner associations and source/library identity. Distinguish local document UUID from original library source and revision. |
| `COMPONENT`, `ATTR` | The instance ID and attribute `parentId` bind a placed object to properties. Verify effective instance overrides before using a definition-level value. |
| `DEVICE`, `SYMBOL`, `FOOTPRINT`, `PIN`, `PAD` | A device links symbol and footprint definitions. Symbol pin identity and physical pad identity are different; check their numbers, names and instance-specific mapping, including multiple pads with the same number. |
| `INSTANCE`, schematic wiring and labels | Resolve sheet instances and terminal associations with the SDK schematic graph. Reused sheet definitions and local nets must retain instance paths, even when the visible labels are identical. |
| `NET`, `PAD_NET` | `NET` declares board network settings. The composite `PAD_NET` key identifies a component, pin and local pad; its body carries the board network assignment. Compare actual terminal membership rather than only net names. |
| `LINE`, `ARC`, `VIA`, `POLY`, `REGION` | Physical geometry and constraints. Resolve width, layer, angle, drill span, outline closure and path semantics before evaluating distances or editing. A declared net does not establish connectivity. |
| `POUR`, `POURED` | Pour intent versus actual fill cache. Link fills to the corresponding live pour. Orphaned or unavailable fills provide no reliable evidence of conductivity; refill and reopen a verified copy. |
| `BLOB` and linked resources | Opaque or embedded content can be shared across documents and files. Resolve through the project resource index, retain reference identities and hashes, and reject conflicting definitions. |

Use the official library API and [parts review](parts.md) for new device data. Keep imported model bindings, transforms and external resource metadata distinct from proof of model availability or physical fit. The [SDK recipes](sdk.md) describe public design objects and how to compare their output.

## Inspect first, edit through supported paths

1. Inventory the complete source directory with `coppertoys native-index --path "$MANIFEST"`. For a project script, load `Project.read()` and `EasyEDADesign` with an explicit board when necessary. Check saved versus native readback and preserve raw source locations.
2. For an unfamiliar record, inspect the exact document, header, body, units, owner links and adjacent declarations; consult the official format references. Compare a minimal supported Pro-generated file with a controlled edit on a disposable copy. Preserve unknown fields, record order, opaque bytes and repeated definitions outside the requested edit. If semantics remain unresolved, report the missing coverage.
3. Use the [SDK edit recipes](sdk.md) to fork a clean candidate, select objects by identity, authorize the intended changes and check the preview against the original digest. The transaction layer patches supported saved snapshots and rejects changed record identity, duplicates, stale inputs and unexpected staged files. Do not use a generic JSON formatter, concatenate guessed records or edit an editor-owned project on disk.
4. Use [native operations](operations.md) for supported writes, library import and synchronization. Check the document format on the separate closed copy, and verify native results after refill, save and independent reopen. Read inner diagnostics as well as process exit status. A matching format check cannot establish correct wiring, physical connectivity, thermal behavior or manufacturing output. For example, index parsing has succeeded for drafts that Pro rejected for missing PCB preference or display fields and dangling BLOB references. Validate these fields against the matching native format rather than inventing defaults.

The saved project index contract describes normalized SDK JSON rather than raw native records. In the source checkout, consult `contracts/README.md`, `ARCHITECTURE.md` and `docs/sdk/support.md` for interface contracts and coverage. The official references above remain usable from an installed Skill.
