# Review a design profile

Install the matching SDK and workflow wheels with the optional `profile` extra in a private Python environment. The package names are `coppertoys[profile]` for the SDK and `coppertoys-cruncher[profile]` for the CLI. Use `from coppertoys import profiles` for scripts. The base commands work without the Markdown reader.

Use one explicit file or exported board directory. Treat prose as guidance. Never execute content or infer edit permission. Keep the profile outside the directory of the closed project manifest. Follow [the desktop checks](../SKILL.md#verify-on-a-copy) before export or comparison. Put all results and the scratch directory outside both inputs. Use new output names each time.

## Read local guidance

```sh
ctc profile lint "$PROFILE"
ctc profile lint "$PROFILE" --json
```

`profiles.load_profile(path)` returns the original Markdown, content digest and a fresh copy of the resolved data on each access to `.data`. Read token locations, role sources, warnings and referenced file hashes. A Google alpha document can stand alone. The reader handles front matter, YAML fences with distinct top-level keys, typed token references and local code spans in prose and tables. Linked spans must agree with their destinations. It does not search parent folders, follow symlinks or download references.

Use a code span such as `@easyeda/schematic.json`. Each basename identifies a single role. New files require a `format` field. The bundled example's draft formats and unversioned snapshots at the documented paths are review-only.

| File | Format | Scope |
| --- | --- | --- |
| schematic.json | easyeda.schematic-style.v1 | Component styles, native sizes, section order and page preferences |
| pcb.json | easyeda.pcb-intent.v1 | Width preferences, layer roles, silkscreen and ranking order |
| rules.json | easyeda.rules.v1 | Portable definitions and explicit assignment coverage |
| stackup.json | easyeda.stackup.v1 | Observed layer order and separate physical coverage |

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

For `profiles.check_sheets`, use the first report to identify free text, then supply a JSON object such as `{"sheet-uuid:text-id":"sectionTitle"}`. The available roles are product, sheetTitle, sectionTitle, reference, value, note and caution. Native visible designator and value attributes retain their roles. Review risks and the source record for every proposed change. Native sizes stay separate from SVG display units. Weights 400 and 700 mean regular and bold. No page is resized. Inspect both color and grayscale SVGs with the per-page report. In the proposed SVGs, hover over a reviewed label for its record ID, role and risks. Dashed boxes flag likely clipping. Visible part properties outside the role map keep their original styling. Junction dots use explicit junctions or shared wire endpoints and pins. A simple wire crossing adds no dot. Crosses show saved no-connect flags. These markers are visual aids. The preview uses a browser font and conservative text boxes, so a collision warning needs visual inspection. Section order and junction visibility follow the displayed coordinates, including each record’s Y direction. Require independent Pro print and electrical checks before accepting a style change.

For `profiles.check_intent`, supply the saved project digest, a boolean `adjustableOutline` and named `candidates`. Each candidate needs measured `routes`, `measurements` for the selected ranking keys and `verified` evidence for fixed connectors, mounting holes, keepouts, fabrication, power integrity, return paths, component holes and any additional project constraints. Verify a fixed outline explicitly. Each route specifies net, layer ID, regions, widthMil and any peer, escape, restoration or through-via measurements. Use region IDs or unique names. Ambiguous regions prevent ranking. A declared differential pair must satisfy both its layer-specific width limits and the ordinary track limits, even when pair checks were marked verified. Span endpoints are copper IDs. Outer and drill sizes are diameters in mil. The project script owns measurement quality. Do not infer return continuity from a layer name or assign good scores to missing evidence.

Report hard constraints, preferences, source locations, exclusions, missing evidence and the decisions left for review. Preserve the board outline unless both the policy and measurements permit area ranking. No operation here starts a router, changes a project or qualifies fabrication. Stop a redraw when PCB evidence is incomplete. No profile writer is enabled.

For automation use `--json`. Exit 0 means valid input or complete compliance in the requested scope. Exit 1 indicates execution failure, 2 invalid input, 3 differences and 4 incomplete coverage. An incomplete report can still contain useful differences or newly written review files. Inspect them before repeating a command.
