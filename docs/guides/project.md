# Open a saved EasyEDA Pro project

Find the board, its PCB documents and linked sheets without launching the editor. Keep the [whole project folder](projects.md) together. These steps read the last saved revision.

## Identify the board

Open Bash outside the project folder. Replace the example path with the absolute path to your `.eprj3` manifest. Keep this terminal open for the next guide.

```sh
export MANIFEST="/path/to/project/board.eprj3"
coppertoys native-index --path "$MANIFEST"
```

1. Record `sha256` before copying anything. It identifies the contents of the whole folder.
2. Find the intended board in `boards`. Note its `uuid` and compare `pcbs` and `sheets` with the documents you expect.
3. Stop if the path, project, Board or PCB differs. Check the saved revision before continuing.

In Bash, set this variable to the Board UUID. The PCB document has its own identifier.

```sh
export BOARD="your-board-uuid"
```

## Read with Python

Save the snippet as `inspect_board.py` outside the project and run `coppertoys python inspect_board.py` in the same terminal.

```python
import os
from coppertoys import Project

project = Project.read(os.environ["MANIFEST"])
print(project.digest)
for board in project.boards.values():
    print(board.uuid)
```

The first line should match the directory digest above. The remaining lines list Board UUIDs. If the digest changed, rerun the index and find out which files changed before using the previous results.

If the board has linked sheets, [trace a signal to its pads](schematics.md). For a PCB-only project, [inspect the copper](inspection.md) or follow [Orbit channel 6](../Orbit.md#inspect-the-copper).
