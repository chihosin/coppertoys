# Projects, sheet instances and schematic properties

The [Python workflow](README.md) provides these commands. The `design` command generates [review drawings and connectivity indexes](Design.md). Use Python for project creation, instance edits and comparison with Pro netlists.

## Create a project

Create a styled blank project offline in an existing workspace. It uses the CopperToys schematic defaults unless the workspace contains DESIGN.md. Pass `--profile FILE` to choose a different profile. The optional initialization command creates DESIGN.md, easyeda/schematic.json and easyeda/schematic-layout.json without replacing existing files.

```sh
ctc profile init "$ROOT"
ctc project create --name Controller --dir "$ROOT" --rev A --drawn-by "Example team" --document-number PWR-001 --sheet-name Power --topic DC --section Input J1 --section Output 3V3
```

Use `ctc profile init --language en` to save a drawing language. Pass `--language` to `ctc project create` or `coppertoys circuit create` to override it for a new project. Default captions are English. Supply titles and notes in the user's language. The SDK preserves input text and localizes the generated labels.

Blank projects support `--drawn-by`, `--checked-by`, `--approved-by`, `--document-number`, `--date`, `--company` and `--rev` in both offline and native mode. Omitted fields inherit the [profile defaults](../../docs/sdk/mac-project.md#new-schematic-styles). The starter uses revision A and the creation date. Omit unconfirmed checking and approval credits. The footer shows the logical sheet path, source basename and software version automatically.

The default layout accepts up to four `--section TITLE DETAIL` pairs to add numbered headings with right-aligned details. The [layout file](../../docs/sdk/mac-project.md#declarative-sheet-layout) controls the header, footer, section grid and native labels. The default uses two open columns and a full-width last section for an odd count. With no section titles, the circuit area stays blank.

For a native project, connect to a [HALF_OFFLINE workstation](Desktop.md) and choose an unused name. The SDK supplies the same [schematic style](../../docs/sdk/mac-project.md#new-schematic-styles) and Pro supplies the linked PCB. Without `--dir`, the command checks the working directory for DESIGN.md and uses Pro's project root for output.

```sh
ctc project create --name LedReview --client "$PRO"
```

Alternatively, copy a saved template offline. Set `ROOT` to an existing parent outside the project and `SHA` to the template directory digest. Output goes to `$ROOT/LedCopy/LedCopy.eprj3`. The copy preserves document UUIDs and the run record indicates `native_reopen=false`.

```sh
ctc project create --name LedCopy --template "$PROJECT" --digest "$SHA" --dir "$ROOT"
```

## Reuse title block settings

`ctc project create --emit-config create.jsonc` creates an example configuration outside the project. Supplying only `name` requires no title block. Editing titles or text variables requires an editable title block on every sheet.

```json
{
  "schema": "easyeda.project-create.v1",
  "name": "LedPilot",
  "company": "Example",
  "revision": "A",
  "date": "2026-12-15",
  "comments": ["Review", "Prototype"],
  "text_variables": {"Build": "42"}
}
```

```sh
ctc project create --config create.jsonc --template "$PROJECT" --digest "$SHA" --dir "$ROOT"
```

Names start with an ASCII letter or digit and may then include underscores and hyphens. Metadata, up to four comments and variable values must be strings. Omitted fields retain existing values. `company` and `revision` correspond to `CompanyName` and `Revision` and leave original frame names `Comp` and `Rev` unchanged.

Configuration accepts UTF-8 JSONC, line and block comments and trailing commas. Unknown keys, duplicate keys and duplicate variables such as `Build` and `@Build` raise errors. Configuration mode still requires an explicit template, digest and parent directory and excludes client, name and metadata options.

## Trace connections and instances

```sh
ctc project vars --path "$PROJECT" --board "$BOARD"
ctc sch graph --path "$PROJECT" --board "$BOARD"
ctc sch graph --path "$PROJECT" --board "$BOARD" --against "$CHECK"
```

Find instance paths and variable definition sources in `instances`. Graph results list pin groups, buses, coordinates and PCB mappings. `CHECK` must be a [native-check report](../../docs/native.md) matching the current project digest. Unresolved diagnostics, stale reports or netlist differences fail the command. `--out FILE` saves a new report. For modules awaiting placement on the parent board, skip pad checks with `--schematic-only` and query by the module's own Board UUID.

## Preview and publish

Copy the target path from `instances[].instance` to `INSTANCE`. Single-quote literal paths containing dollar signs. Replace R1 with an actual reference on that instance.

```sh
ctc sch props --path "$PROJECT" --instance "$INSTANCE" --refs R1 --hide Description
ctc project vars --path "$PROJECT" --instance "$INSTANCE" --title rev=2 --dry-run
```

Edit variables or properties with `--set KEY=VALUE` or `--delete KEY`. `sch props` can check old values with `--expected KEY=OLD`. Assign preview `baseline` to `SHA`, append `--digest "$SHA" --apply sch-copy --client "$PRO"` to the original command and remove `--dry-run`. Publication requires one Board and one PCB. The tool checks a baseline copy, opens the candidate copy twice and compares DRC and Pro pin groups. On failure, inspect the retained working directory and session first. See [PCB operations](PCB.md) for bidirectional property synchronization.
