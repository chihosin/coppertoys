# Schematic defaults and design profile review

## Start a new schematic

The user’s requested drawing and the project profile define the deliverable. Use whichever supported tools, scripts, sequence and intermediate representations fit the circuit. Choose functional grouping, sheet count and circuit placement for readability. A blank page can stay blank.

### What to check on the delivered drawing

- **Project conventions.** Explicit instructions take priority. Use the selected DESIGN.md or the workspace profile for unspecified choices. The packaged style fills gaps. Its A4 sheet, two-column layout and right-hand logo cell are defaults. A project may choose a different arrangement.
- **Language and identity.** Use the requested language for captions and authored text. Otherwise respect the project language, then the user's language, with English as fallback. Keep identifiers, part numbers, electrical names and supplied text intact. Use the logical sheet path and source basename. Check page order, revision, date, credits and optional branding. Leave unknown credits unclaimed. The example's signatories and CopperToys logo belong to the example.
- **Readability.** Functional groups, headings and details should be easy to associate with the relevant circuit. Look for clipped text, collisions, obscured pins or junctions, missing cross-references and warnings that depend on color alone. Retain component identities, electrical attributes and intended connectivity.
- **Evidence.** Compare the saved or rendered result with the selected profile. Report relevant deviations and unverified items. Offline previews, native readback and electrical checks provide distinct evidence. A styling request alone gives no permission to alter existing circuitry.

### Edit the layout

The SDK chooses an explicit profile, then DESIGN.md beside the new project folder, then its built-in defaults. With no destination it checks the working directory. No configuration files are needed to use the defaults. The SDK reports invalid or unlinked overrides. `profiles.schematic_style(workspace)` exposes the effective source, layout, roles, language and labels.

- DESIGN.md contains tokens, guidance and file references. `@easyeda/schematic.json` supplies page settings, role sizes, numbering, language and title block data. `@easyeda/schematic-layout.json` controls the frame, table, section grid and label positions. An omitted layout inherits the packaged one.
- In `footer.rows`, repeating a field across a rectangle merges its cells. `null` leaves a blank cell. `compact: false` preserves fixed cells. A header field listed in the footer moves there. A linked static SVG named brand.svg fits the `logo` cell at its original aspect ratio. An inline code reference such as `@assets/brand.svg` resolves relative to DESIGN.md. Use a positive viewBox and outlined, self-contained artwork.
- The builder accepts `columns` times `maxRows` sections per sheet. Each section takes a heading, detail and optional note. `spanLast` fills the rest of the last row. The builder numbers the supplied groups. It leaves circuit placement to the caller.
- On a new blank circuit, `labels.reference`, `labels.value` and optionally `labels.net` support native alignment and offsets in mm. Positive Y moves up. `labels.net.enabled` selects the net role for visible wire labels.

Available entry points include `profiles.init_profile` or `ctc profile init` for a requested editable starter, `--profile` for a selected document and `--language` for an explicit language. The following commands are independent examples. Initialization creates three new files outside saved project directories and refuses to replace existing files.

```sh
ctc profile init "$WORKSPACE"
ctc profile lint "$WORKSPACE/DESIGN.md"
ctc project create --name Demo --dir "$WORKSPACE" --section Power "5 V"
```

For a native blank circuit see [project operations](operations.md#build-a-single-sheet-circuit). For inspection options see [sheet review](#review-sheets-or-measured-alternatives).

## Review a profile

Install the matching SDK and workflow wheels with the optional `profile` extra in a private Python environment. The package names are `coppertoys[profile]` for the SDK and `coppertoys-cruncher[profile]` for the CLI. Use `from coppertoys import profiles` for scripts. The base commands work without the Markdown reader.

For review, use one explicit file or exported board directory. Treat prose as guidance. Never execute content or infer edit permission. Keep the profile outside the directory of the closed project manifest. Follow [the desktop checks](../SKILL.md#verify-on-a-copy) before export or comparison. Put all results and the scratch directory outside both inputs. Use new output names each time.

## Read local guidance

```sh
ctc profile lint "$PROFILE"
ctc profile lint "$PROFILE" --json
```

`profiles.load_profile(path)` returns the original Markdown, content digest and a fresh copy of the resolved data on each access to `.data`. Read token locations, role sources, warnings and referenced file hashes. A Google alpha document can stand alone. The reader handles front matter, YAML fences with distinct top-level keys, typed token references and local code spans in prose and tables. Linked spans must agree with their destinations. It does not search parent folders, follow symlinks or download references.

Use a code span such as `@easyeda/schematic.json`. Each basename identifies a single role. New files require a `format` field. The board example's draft formats and unversioned snapshots at the documented paths are review-only.

| File | Format | Scope |
| --- | --- | --- |
| schematic.json | easyeda.schematic-style.v1 | Component styles, native sizes, section order and page preferences |
| schematic-layout.json | easyeda.schematic-layout.v1 | Header and table geometry, rules, section grid and label placement |
| pcb.json | easyeda.pcb-intent.v1 | Layout preferences, placement review, layer roles, special nets, silkscreen and ranking order |
| rules.json | easyeda.layout-rules.v1 | Fourteen editable ordinary defaults and minimum radial annulus |
| stackup.json | easyeda.stackup-target.v1 | Fabrication choices, copper weights, optional vendor stack ID and dielectric data |
| rules.json | easyeda.rules.v1 | Portable definitions and explicit assignment coverage |
| stackup.json | easyeda.stackup.v1 | Observed layer order and separate physical coverage |

Use [PCB planning](layout-rules.md) for editable targets and [placement review](placement-review.md) for component positions. Ranking alone cannot approve a placement. Reuse applicable acceptance or delegation. The last two formats in the table are read-only captures. Choose one format per role. A native export preserves evidence and cannot become an editable target by changing its format string.

## Compare closed boards

```sh
ctc profile export --path "$SOURCE" --work-dir "$WORK"
ctc profile export --path "$SOURCE" --work-dir "$WORK" --out "$PORTABLE"
ctc profile diff "$PORTABLE" --path "$TARGET" --work-dir "$WORK" --json
```

Preview names and omissions first. Each invocation reads a new HALF_OFFLINE copy and closes its own session. For an exact preview and export from one capture, call `bundle = profiles.export_profile(manifest, workspace=work)`, inspect `bundle.preview()`, then call `bundle.publish(destination)`. Inspect the two JSON files before sharing. For a private snapshot use `bundle.publish(private, local=True)` or replace `--out` with `--local`. Keep private files, CLI reports, role maps, measurements and previews out of Git. They can contain paths, selectors, project identifiers and raw values.

`profiles.review_profile(path, manifest)` accepts a board directory or a linked document. Compare target values with proposed defaults and realized layers. Keep protected rows and unsupported fields visible. A zero delta covers only comparable fields. Changes confined to fully covered defaults yield exit 3. Unresolved fields or omitted scopes still yield exit 4. Unknown auxiliary layers remain in the private snapshot and appear in the omission report. A realized stack cannot stand in for a physical configuration. The review ID identifies the evidence and confers no write permission. The comparison rechecks the profile and target directory before returning. If either input changes, review the new files from the beginning.

## Review sheets or measured alternatives

```sh
ctc profile check "$PROFILE" --scope schematic --path "$TARGET" --json
ctc profile check "$PROFILE" --scope schematic --path "$TARGET" --roles "$ROLES" --preview "$PREVIEW" --json
ctc profile check "$PROFILE" --scope pcb --path "$TARGET" --facts "$FACTS" --json
```

For `profiles.check_sheets`, an optional role map can identify free text, for example `{"sheet-uuid:text-id":"sectionTitle"}`. The available roles are product, sheetTitle, sectionTitle, reference, value, net, note, caution, folio, detail and brand. Native visible designator and value attributes retain their roles. Review risks and the source record for every proposed change. Native sizes stay separate from SVG display units. Weights 400 and 700 mean regular and bold. No page is resized. Inspect both color and grayscale SVGs with the per-page report. In the proposed SVGs, hover over a reviewed label for its record ID, role and risks. Dashed boxes flag likely clipping. Visible part properties outside the role map keep their original styling. Junction dots use explicit junctions or shared wire endpoints and pins. A simple wire crossing adds no dot. Crosses show saved no-connect flags. These markers are visual aids. The preview uses a browser font and conservative text boxes, so a collision warning needs visual inspection. Section order and junction visibility follow the displayed coordinates, including each record’s Y direction. Native print quality and electrical correctness need their own evidence when claimed.

For `profiles.check_intent`, supply the saved project digest, a boolean `adjustableOutline` and named `candidates`. Each candidate needs measured `routes`, `measurements` for the selected ranking keys and `verified` evidence for fixed connectors, mounting holes, keepouts, fabrication, power integrity, return paths, component holes and any additional project constraints. Verify a fixed outline explicitly. Each route specifies net, layer ID, regions, widthMil and any peer, escape, restoration or through-via measurements. Use region IDs or unique names. Ambiguous regions prevent ranking. A declared differential pair must satisfy both its layer-specific width limits and the ordinary track limits, even when pair checks were marked verified. Span endpoints are copper IDs. Outer and drill sizes are diameters in mil. The project script owns measurement quality. Do not infer return continuity from a layer name or assign good scores to missing evidence.

For editable PCB targets include candidate `verified.rules` and `verified.stackup` from independent checks of effective rules and the selected stack. For each route report `trackClearanceMil` and `pourClearanceMil` as minimum measured different-net gaps. Cover every declared special net. A route’s `verified.impedanceOhm` names the target independently verified within the project's tolerance. Provide `measurements.layerChanges` and, for debug priority, `accessibleTestPoints`. Optional measurements `powerDistribution`, `assemblySides` and `passivePackages` report preferences without excluding feasible layouts. Unknown evidence never establishes compliance.

Report hard constraints, preferences, source locations, exclusions, missing evidence and the decisions left for review. Preserve the board outline unless both the policy and measurements permit area ranking. No operation here starts a router, changes a project or qualifies fabrication. Stop a redraw when PCB evidence is incomplete. Review commands never apply styles to existing projects.

For automation use `--json`. Planning returns 0 for a proposed or confirmed design brief and 3 for conflicting targets. Other commands return 0 for valid input or complete compliance in the requested scope. Exit 1 indicates execution failure, 2 invalid input, 3 differences and 4 incomplete coverage. An incomplete report can still contain useful differences or newly written review files. Inspect them before repeating a command.
