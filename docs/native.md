# Read EPRJ3 projects and toggle net display

Run from the [repository root](../README.md). Point `MANIFEST` to the saved `.eprj3` manifest. Keep PCB, schematic, configuration and assets alongside it. Copy the full folder to retain all documents. Queries reflect disk state and exclude unsaved editor changes.

```sh
uv sync --locked --python 3.12 --all-packages --all-extras
.venv/bin/coppertoys --version
.venv/bin/coppertoys native-index --path "$MANIFEST"
```

## Select a board and query a net

Read `sha256` and Board UUID from the summary. Set `BOARD` to that UUID and `NET` to the original net name. Queries require one unambiguous board linked to exactly one PCB. Omit `--board` on single-board projects. Saved project queries work without opening Pro.

```sh
.venv/bin/coppertoys native-index --path "$MANIFEST" --board "$BOARD" --net "$NET"
.venv/bin/ctc native-index --path "$MANIFEST" --board "$BOARD" --net "$NET"
```

Both entry points follow the [index contract](../contracts/README.md). Success returns 0. Project or file errors return 1 with JSON and usage errors return 2. The digest covers every file. `settings` preserves raw net fields. `pins` lists every physical pad per pin. `copper` lists addresses matching `netName`. Verify continuity against [copper, drills and layer connections](Stackup.md).

## Preview edits in Python

The example uses exported `MANIFEST` and `NET`. Check the current value and record address first. `Project.edit` accepts only boolean `NET.retLine` in single-board, single-PCB projects. Preview leaves the source untouched.

```python
from os import environ
from coppertoys import Project

project = Project.read(environ["MANIFEST"])
pcb = project.board().pcb
name = environ["NET"]
print(pcb.connections(name))
record = pcb.net(name)
old = record.body["retLine"]
edit = project.edit(expected_digest=project.digest)
edit.set(record, "retLine", expected=old, value=not old)
print(edit.preview())
```

`edit.updates()` returns changed file bytes. Pass a `Client` instance to `edit.write_copy(destination, client=client)` for official format validation. Writing a copy and verifying it by reopening in Pro are separate steps. See the [workflow CLI](../packages/coppertoys_cruncher/README.md) for automated verification.

## Write a separate copy with the CLI

Close the target project. Set `CLIENT` to the Pro executable and `DIGEST` to the directory digest. Use `--expected on` when the current value is true, and `--expected off` when it is false. The examples assume a true value. `--expected` specifies the original value to invert. Run the first command and check source address, old value and new value before running the second.

```sh
.venv/bin/ctc native-display --path "$MANIFEST" --net "$NET" --digest "$DIGEST" --expected on
.venv/bin/ctc native-display --path "$MANIFEST" --net "$NET" --digest "$DIGEST" --expected on --client "$CLIENT" --apply "$NEW_DIR"
```

`NEW_DIR` must be a new path outside the project under an existing parent, without `..`. The program rechecks source, change scope and copy, rejecting stale digests, mismatched old values, duplicate identities and links. `manifest` returns the absolute copy manifest path with the original filename.

To undo, read the copy's digest and current value and toggle into another new directory. Validate format with official tooling and reopen the copy in Pro before acceptance. The SDK edit transaction supports `preview()`, `updates()` and `write_copy(destination, client=client)`.

## Source records and query limits

Python `Project.streams` stores streams by relative path. `Stream.encode()` preserves unchanged bytes, deletion markers and line endings. Document UUID, type, native ID and line number identify each record. Unknown fields can survive unchanged. Verify geometry and rule interpretation separately.

See [PCB checks](PCB.md), [schematic connectivity](Schematic.md), [libraries and revisions](Library.md) and [native design](NativeDesign.md).
