# Creating, editing and reopening projects

Create a single-board draft with [EasyEDAProject](../../src/py/coppertoys/easyeda_project.py). Let `write_project()` create the project directory under an existing parent. Drafts live in process-managed temporary directories. Reopen the returned `project_file` to keep using saved results.

```python
from pathlib import Path
from coppertoys import EasyEDAProject, EasyEDADesign

p = EasyEDAProject.create("demo", Path("demo-output"))
p.add_variant("factory", "Assembly catalog entry")
p.set_text_variable("MODEL", "Probe")
main = p.add_schematic(sheet_name="Main", revision="A", company="Example")
board = p.add_pcb()
main.set_title("Rev", "B")
files = p.write_project()

with EasyEDADesign.from_file(files.project_file) as d:
    assert d.pcb.uuid == board.uuid
    assert d.top_schematic.title_block.rev == "B"
    assert d.project.get_variant("factory").description == "Assembly catalog entry"
    assert d.text_variables["MODEL"] == "Probe"
```

## New schematic styles

`EasyEDAProject.create("Demo", workspace / "Demo")` looks for `workspace / "DESIGN.md"` on the first `add_schematic()`. With no destination it checks the working directory. An explicit `design_profile=path` takes priority. The draft reuses the resolved style on subsequent pages. Supplying `page_size` overrides the paper for that page. New A0 through A5 sheets use landscape orientation.

Use the user's drawing language for new schematic text. Set `language="en"` or another language tag on `EasyEDAProject.create` or `create_circuit_project` to override the project for one new design. Use `profiles.init_profile(workspace, language="en")` to save a preference. The SDK defaults to the linked schematic JSON's `language`, then English. It never guesses from the computer locale. The builder localizes fixed labels and recognizes the selected warning prefix. Callers supply titles, notes and other text in the desired language. Identifiers and user strings remain unchanged.

Built-in captions cover English, simplified and traditional Chinese, Japanese, Korean, French, German, Spanish, Portuguese and Italian. For another language, add a `translations` object to the schematic JSON keyed by language tag. Each entry can override `sheet`, `file`, `document`, `drawnBy`, `date`, `checkedBy`, `approvedBy` and `caution`. Use the base language for regional variants. Unsupported captions fall back to English. Inspect the resolved labels through `profiles.schematic_style(workspace).labels`.

The single-line header shows the product, title, optional technical topic, revision, paper and current page out of the total. Use `comments` for footer references and `company` for the signature. Each optional section is a pair of title and key detail, with an optional third field for a short note. The default layout fits up to four sections in reading order. The last odd section spans both columns. Numbers update across pages as the draft changes. With no sections supplied, the circuit area stays clear. The builder draws headings and rules. Callers choose the circuit coordinates. The SVG grid is a preview aid and adds no electrical geometry.

The footer table groups the logical sheet path, .esch2 basename and software versions on the left. The remaining columns group document number, date and company, followed by the drawing credits. Short columns can share space. The optional logo occupies a full-height cell on the right. Project defaults live in `titleBlock` in easyeda/schematic.json. Each explicit argument overrides just one field. Pass an empty string to clear an inherited credit. Use `sheet.title_block` to read the saved fields.

| Profile key | Python argument | Starter behavior |
| --- | --- | --- |
| revision | revision | Initial issue A |
| date | date | `auto` uses the local creation date in YYYY-MM-DD format |
| company | company | Hidden until supplied |
| drawnBy | drawn_by | Dash until supplied |
| checkedBy | checked_by | Omitted until supplied |
| approvedBy | approved_by | Omitted until supplied |
| documentNumber | document_number | Omitted until supplied |

The native command reads the product and version from the selected Pro executable. The offline builder lists CopperToys and accepts an optional `editor` string for a known external tool. Do not infer signatures or an editor installation from the project path.

The [built-in starter](../../src/py/coppertoys/profiles/default/DESIGN.md) works in the base SDK. No files are created to select it. Install the `profile` extra to read a project profile. The ordinary profile reader validates the entire document and all declared references. During creation only, named colors, typography and component fields override matching defaults. The linked v1 schematic file can override page preferences, numbering and role mappings. Unsupported sizes, colors, weights, drafts and missing declared files stop creation. The project keeps resolved native text fields in its CopperToys metadata. No input path, PCB rules or layer stack is imported.

```python
from pathlib import Path
from coppertoys import EasyEDAProject, profiles

workspace = Path("controller")
document = profiles.init_profile(workspace)
style = profiles.schematic_style(workspace)
assert style.source == document.resolve()
assert style.roles["reference"]["fontWeight"]
project = EasyEDAProject.create("Controller", workspace / "Controller")
page = project.add_schematic(
    sheet_name="Power", revision="A", topic="USB / DC", company="Lab",
    drawn_by="Example team", document_number="PWR-001",
    sections=[("Input", "J1", "USB supply"), ("Output", "3.3 V")],
)
project.add_pcb()
project.write_project()
(workspace / "power.svg").write_text(page.draw_page().svg, encoding="utf-8")
```

By default `profiles.init_profile` creates three editable files without replacing existing files. Use a workspace outside any EPRJ3 directory. The [branded example](../../examples/design-profile/DESIGN.md) also shows synthetic board settings for explicit review.

### Declarative sheet layout

Link `@easyeda/schematic-layout.json` from DESIGN.md. The JSON format is `easyeda.schematic-layout.v1`. Inspect the resolved template with `profiles.schematic_style(workspace).layout`. Older profiles without a layout inherit the [packaged layout](../../src/py/coppertoys/profiles/default/easyeda/schematic-layout.json). Objects override individual properties. Arrays replace entire arrays. Invalid declarations stop loading. The first page freezes the style for that draft. Editing a profile has no effect on saved projects.

The [full example](../../examples/design-profile/easyeda/schematic-layout.json) and [left-logo variant](../../examples/design-profile/variants/left-logo/schematic-layout.json) use the same token and schematic files. For a smaller change, this complete layout override moves the footer to the lower right and uses a single column of functions.

```json
{
  "format": "easyeda.schematic-layout.v1",
  "footer": {
    "widthPercent": 75,
    "align": "right",
    "compact": false,
    "columns": [0, 2, 1],
    "rows": [
      ["logo", "sheetPath", "date"],
      ["logo", "file", "drawnBy"]
    ]
  },
  "sections": { "columns": 1, "maxRows": 3 }
}
```

| Setting | How it works |
| --- | --- |
| `border` and each `rule` | Use a role name from schematic.json or a six-digit hex color. Widths are in native units of 0.254 mm. Zero hides a rule. The outer paper border needs a positive width. |
| `header`, `footer` | Set opposite `edge` values of `top` and `bottom`. Use `align` of `left`, `center` or `right` and `widthPercent` of the area inside the page margins. |
| `header.fields` | Align each field independently. `offsetEm` is measured inward from the edge or rightward from the center. Product, title and topic use the product size. The remaining fields use the folio size. `insetEm` and `ruleGapEm` use the largest heading size. `productGapEm` maintains title clearance. List suppressed fields in `header.hidden`. |
| `footer.columns` | One nonnegative weight per column. Each column first gets room for its contents. Positive weights divide the remaining width. Zero keeps a column at its measured width. |
| `footer.rows` | A matrix of up to 12 rows and 12 columns. Repeat one field across a rectangle to merge cells. Use `null` for empty cells. A header field assigned here moves into the table. Omitted footer values remain in metadata. |
| `footer.compact` | Collapse missing optional fields and combine short columns for simple stacks with an optional full-height logo. Set false for a fixed matrix. Other merged rectangles keep their exact cells. |
| `footer.fieldAlign` | Map individual field names to left, center or right. Captions stay on the left. The logo defaults to center. |
| `footer.logo` | Constrain aspect-preserving artwork by `maxWidthMm`, `maxHeightMm`, `maxWidthPercent` of table width and available cell height. The mark requires a linked brand.svg. |
| `sections` | Set `columns` and `maxRows` from 1 to 4. Functions fill rows from left to right. `spanLast` extends the last function to the right edge. Set heading, detail and note alignments independently. The heading and detail must use different anchors. Vertical gaps use the section heading size. `noteLines` offsets notes from the row bottom. |
| `comments` | Set alignment and `lineHeightEm`. Comment spacing and table padding and height use the largest applicable text size. Positions snap to the preferred grid. |
| `labels` | Use `reference`, `value` and `net` for new native circuit builds. Each supports `align`, `dxMm` and `dyMm` relative to the original position, with positive Y up. Use `native` or combine LEFT, CENTER or RIGHT with TOP, MIDDLE or BOTTOM, such as `CENTER_BOTTOM`. Enable `net.enabled` to apply the net role. Defaults preserve native net appearance. |

Use `sheetPath`, `file`, `software`, `documentNumber`, `date`, `company`, `drawnBy`, `checkedBy`, `approvedBy` and `logo` as footer fields. The movable header fields are `product`, `title`, `topic`, `revision`, `size` and `page`. Separators disappear when an adjoining field is hidden or moved.

`ctc profile lint` validates declarations and linked assets. To review a saved drawing, `profiles.check_sheets` recognizes a single native frame by its `Product`, `Title` and `Size` attributes. It compares page identity, captions, field positions, strokes and embedded artwork with the selected profile, including inherited defaults. It does not require a generator marker or particular primitive IDs. A review-only style can still supply text roles when the full layout cannot be evaluated. In that case the report marks the frame as unverified.

Text overlapping a rule can trigger a visual review even when the drawing follows the declaration. Preview boxes are estimates. Check the rendered sheet at print size for readability. Detached review does not modify the circuit or verify Pro rendering.

### Brand mark

Opt in with one inline code reference in DESIGN.md. The following Markdown selects a logo in a local subfolder.

```markdown
Brand mark `@assets/brand.svg`
```

The basename must be `brand.svg`. Use a path relative to the document, without parent traversal, symlinks, remote URLs or fragments. An unreferenced file has no effect. The [example](../../examples/design-profile/DESIGN.md) includes a [CopperToys print logo](../../examples/design-profile/brand.svg). The starter has no active reference.

Use an SVG of at most 1 MiB with a positive viewBox. Use paths, polygons, polylines, rectangles, circles, ellipses, lines, groups, simple fills and strokes, and geometric transforms. Outline text, expand references and remove active content, external assets, effects, gradients and responsive styles. Invalid marks stop profile loading. `ctc profile lint` reports the selected path and content digest. Creation embeds a static copy in the frame on every new sheet. Changing the file later affects future projects only. The company field and brand graphic are independent.

## PCB targets before placement

Use `profiles.init_profile(workspace, pcb=True, layers=4, priority="compact")` for a combined starter. For an existing project use `profiles.plan_pcb(manifest)` to preview, or pass `destination=new_folder` to save a separate draft. The source is an explicit `profile=` Markdown file, the sibling `<manifest-stem>.design/DESIGN.md`, or the workspace DESIGN.md, in order. The built-in targets fill gaps. Selecting `native=True` reads Pro defaults on a disposable HALF_OFFLINE copy. Compare `current`, `protected` and `changes`. Read `pending` and `conflicts` before deciding. `nativeConflicts` flag dimensions that need a Pro rule change before use. Keep `nativeEvidence` private. The generated Markdown snapshot summarizes the comparison and open questions. A matching `approved=review_id` records an explicit decision in a new output. Readback mode, board identity, project digest, proposed settings and observed rules are part of the review. No planning call edits a project.

- `easyeda/pcb.json` holds layer roles, assembly and copper preferences, silkscreen, optional ordinary width preferences, special nets and ranking. `compact` favors smaller area only for adjustable outlines. `debug` rewards accessible test points. An explicit `rankFeasibleLayoutsBy` overrides the priority's ranking. Both prioritize feasibility.
- `easyeda/rules.json` supplies all fourteen `LayoutRules` defaults in mil and the minimum radial ring. The ordinary width policy inherits preferred and minimum widths unless explicitly provided. Existing selectors and component holes need separate checks.
- `easyeda/stackup.json` describes manufacturing intent. Layer count comes from `copperOz`. Optional `stackId` and `dielectrics` entries with `thicknessMm` and `er` describe the chosen vendor stack. JLC process violations are conflicts. Coupon preferences raise pricing questions and never invalidate a feasible layout. Verify eligibility and physical stack separately.

See the [editable example](../../examples/design-profile/variants/compact-pcb/DESIGN.md), [confirmation workflow](../../src/py/coppertoys/skills/coppertoys/references/layout-rules.md) and [candidate measurements](../../src/py/coppertoys/skills/coppertoys/references/design-profiles.md#review-sheets-or-measured-alternatives).

## Placement before routing

For new or materially changed placements, reuse applicable acceptance or explicit delegation. Otherwise show the unrouted candidate and wait before routing. The optional profile commands track these decisions. A linked `pcb.json` can declare `placementReview` alone for a placement comparison. Changing routing reminders leaves new rule and placement decisions intact. Older records remain valid against their exact original inputs. The [placement example](../../src/py/coppertoys/skills/coppertoys/references/layout-rules.md#record-the-reviewed-positions) documents the project-script inputs. Call `profiles.review_placement(manifest, facts, profile=path)` with the original target, outline and all poses. `placementReview.fixedRefs` in pcb.json declares required fixed references. Optional `adjustableMm` in the candidate sets radial displacement limits for named parts. Other positions, all rotations and mounted sides stay fixed.

The placement review ID binds the candidate to the board and PCB targets separately from rule confirmation. Pass that ID via `approved=` after acceptance or `delegated=` for explicit user delegation, with `destination=` set to a new private profile directory. The resulting `placementReview.decision` includes real coordinates. Compare later candidates against that profile and check `requiresPlacementReview`. A change beyond agreed limits returns `pending` with reasons. The CLI returns 4 for a pending placement and 0 for a matching decision. These results concern user intent only. Verify completeness, mechanical fit, electrical behavior and any native edits independently.

## Project and design interfaces

For historical script names and their SDK equivalents, see the [interface matrix](api.csv).

| CopperToys interface | SDK behavior and migration notes |
|---|---|
| `EasyEDAProject`, `create`, `from_file` | Direct construction accepts a loaded Project and member paths. Use create for new projects. Open existing projects from a directory manifest or a uniquely traceable member. Pass None for directory in create to supply a new directory later in write_project. |
| project_path, directory, name | Source manifest, source directory and manifest filename stem. Adding or removing draft members switches to a fresh private directory and updates top-level handles. See EasyEDAProjectFiles for output paths. |
| add_pcb, pcb | Creates the first double-sided draft board with copper layers, dielectric and default mask and paste rules. The 1.6 mm stack with 35 µm of copper per side is a starting point. Board SDK metadata stores paper size. Duplicate additions fail. |
| add_schematic, schematic | Adds an independent native root sheet with landscape A0 through A5 paper and up to nine comments. schematic retains the first sheet. Use the return value for new sheets. Multiple roots follow zIndex order. |
| board_design_settings, net_settings | Returns independent copies of native rules and per-net records, or None without a board. These derived properties are read-only. |
| set_path, bus_aliases | Edit JSON metadata via dotted field paths. System identity, configuration, board SDK fields and native topology are protected. Bus aliases come from schematic.bus_aliases. After trimming whitespace, the last duplicate wins. Aliases alone cannot establish connectivity. |
| text_variables, set_text_variable, remove_text_variable | Manifest variables include @Project Name. Use exact_source_text_variables for exact strings. Edit native title block variables with set_variables on the corresponding sheet. |
| variants, iter_variants, get_variant, add_variant, rename_variant, remove_variant | Manage the schematic.variants catalog. Independent list views distinguish absent descriptions from empty strings. Renaming leaves symbols, footprints and external assembly configurations unchanged. Select production assembly separately per the [assembly guide](../Assembly.md). |
| `EasyEDADesign`, `project`, `project_path`, `pcb_path`, `schematics` | Accepts a project, native path or standalone sheet list. Bound designs derive paths and sheets from the project and reject foreign sheets and manually injected netlist caches. |
| from_file, from_project_file, from_pcb_file, from_schematic_file | The three specialized loaders check file extensions. For multiple boards or PCBs, pass UUIDs via the board and pcb keywords of from_file. |
| add_schematic, remove_schematic | Standalone designs add and remove by identity. New drafts can detach and reattach the same unedited sheet at the end. Saved projects reject direct hierarchy edits. |
| iter_schematics, objects, top_schematic, pcb | Iterate sheets by definition. objects returns a live read-only collection. Missing boards or schematics yield None. |
| iter_schematic_instances, schematic_instances, schematic_instances_for, find_schematic_instances | Native designs expand instance paths and overrides. Standalone designs expand sub_schematics from the first sheet, retaining repeated instances separately. |
| child_schematic_instances, parent_schematic_instance | Navigate by instance or path. Prefer full instance paths for duplicate names. |
| to_netlist, refresh_netlist, to_netlist_and_graph, get_component, get_net | Compile from a bound native project. Standalone sheet lists support traversal only. Electrical compilation requires the project. Return types use the EasyEDA prefix. |
| save_json | Creates a JSON file outside the source directory. Rejects overwrites and writes into the source directory. See fields below. |

## Editing limits

`save_json` and `to_json` export the current candidate as `coppertoys.design.a0`. The nested schematic hierarchy uses `coppertoys.schematic_hierarchy.a0`. Use `to_netlist_json()` for a separate `coppertoys.netlist.a0` report.

- `sheets` takes title, company, revision and date from each instance's title block. Missing blocks yield empty strings. `sheet_path` retains sheet paths.
- `variants` lists project catalog names and existing descriptions only. Parse external assembly configurations separately.
- `options` preserves the Pro settings actually used to compute the connectivity graph. Interpret them as Pro settings only.
- `net_name_to_classes` indexes only explicit `net_class` assignments in the logical netlist. An empty dictionary indicates no declarations. See `board_design_settings` for PCB `NET_CLASS` and physical routing rules.

Finish adding and removing draft boards and sheets before editing records. For existing manifests, use `EasyEDAProject.from_file(path)`, metadata methods and `write_project(new_directory)` to write a separate copy. Existing targets, targets within the source directory, digest drift and conflicts between manifest and board properties block publication. Use [EasyEDADesign.save_copy](../../src/py/coppertoys/easyeda_design.py) for managed board and sheet writes separately from existing manifest edits.

`raw`, `get_path` and `to_json` return independent data. The SDK can reread the variant catalog, text variables and bus aliases. Desktop retention of extra keys cannot establish native assembly, title block substitution or bus compilation behavior. Passing native DRC on a new empty board gives no production assurance for subsequent circuits.

Run `python -m pytest -q tests/sdk_parity/mac_project tests/sdk_parity/project_api` at the repository root to cover creation, readback, directory isolation, rollback, sheet restoration and manifest variants.

## Creating a circuit project in the editor

Use a fresh project name with `coppertoys.circuit.create_circuit_project(client, name, directory=workspace)` in a controlled HALF_OFFLINE environment. The SDK creates the styled schematic. Pro creates the linked PCB on a fresh copy. The SDK checks the board, unchanged sheet files and resulting PCB, publishes a new folder and verifies the identities through two independent opens. Without a workspace, Pro supplies the local projects folder. Building a blank circuit applies the saved reference and value styles to newly placed visible attributes and verifies them after reopening. Existing component labels are left alone.

Continue writing only when status is target and both project path and target match. Copying a directory can cause client reassignment of the project ID. Reread and validate the copy's target identity. Using the old directory's target on a copy produces TARGET_MISMATCH. Retain that error to diagnose accidental cross-project writes.
