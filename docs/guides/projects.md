# Projects, boards and copies

A saved project can contain several boards. Two folders can also contain different revisions of a board with the same name. A review needs both a revision and a board.

## What the manifest identifies

The `.eprj3` file is the entry point to the project. The folder also holds documents such as schematic sheets and PCBs. Moving the manifest alone can leave those documents behind.

| Value in the [project index](project.md) | Meaning |
| --- | --- |
| `sha256` | Digest of the whole saved folder. A report written inside the folder can change this value. |
| `boards` | Board entries in the project. Select the intended entry by its UUID. |
| `pcbs` | PCB documents linked to that Board. A PCB UUID identifies a document. |
| `sheets` | Linked schematic sheets. A PCB-only design can have an empty list. |

## Saved files and editor state

Offline queries see the last save. If you moved a connector in the editor and have yet to save, a script still reports its old position. An unchanged digest says nothing about unsaved edits.

## Why use a fresh copy?

A preview describes changes against a specific revision. Keeping the source intact lets you compare that revision with the result after EasyEDA Pro rebuilds the copper. A reused copy may already contain edits or fills from another attempt.

For native work, use a fresh **HALF_OFFLINE** copy. Keep outputs outside both project folders. Record the copy’s digest again after saving and reopening. Use the [native verification procedure](inspection.md#native-operation-limits) to check which session and revision produced the result.
