# Check copper and trace geometry

Use layer drawings to locate a problem and the SDK to check the saved copper. A board can have a continuous path and still have a sharp branch. Review the findings separately.

## Review a saved board

[Set the manifest path and Board UUID](project.md) in Bash. For a single-board project, use the commands below to check library assets and draw each nonempty layer. Keep all output outside the project folder.

```sh
OUT="$(mktemp -d)"
ctc health --path "$MANIFEST"
ctc pcb-svg --path "$MANIFEST" --views layers --out "$OUT/drawings"
```

For [Orbit](../Orbit.md#inspect-the-copper), open `layers/TOP.svg` and `layers/BOTTOM.svg` under the drawings directory. The board has no schematic. Skip the next command.

For projects with linked schematic sheets, generate the combined review in the same terminal.

```sh
ctc design --path "$MANIFEST" --out "$OUT/review"
```

## Check copper connectivity

Save this script as `check_copper.py` outside the project. Run `coppertoys python check_copper.py` in the same terminal with the SDK design dependencies installed.

```python
from os import environ
from coppertoys import Project
from coppertoys.copper import CopperBoard

project = Project.read(environ["MANIFEST"])
board = CopperBoard.from_project(project, environ["BOARD"])
print(project.digest)
audit = board.audit()
for key in ("shorts", "disconnected", "open_ends", "isolated_fills"):
    print(key, len(audit[key]))
```

Match the first line to the digest you recorded. Investigate any shorts, disconnected nets, open track ends or isolated fills. Use `board.audit_findings()` to locate individual findings. If the board has linked sheets, check the [schematic assignments](schematics.md) even when all four counts are zero.

## Check trace geometry

Append these lines to the same script and run it again. Setting `shorter_than=0` leaves short segments out of the review. The angle check still covers branches and crossings.

```python
from coppertoys import quality

profile = quality.routing_profile(board.traces, shorter_than=0)
for row in profile["acute_junctions"]:
    print(row["net"], row["layer"], row["xy"], row["angle"], row["primitive_ids"])
```

Each row identifies a pair of trace directions less than 90° apart on the same net and layer. Use the coordinates and track IDs to inspect the junction on the layer drawing. Look at nearby pads and fills before deciding whether to reroute.

![STATUS junction before and after rerouting](../images/a7680c-shield-junction.png)

Both designs passed editor DRC. A centerline check found a 45° branch. Adding a 0.88 mm vertical segment increased the smallest angle to 90°. See the [full review](../Simcom-A7680C-Shield.md#a-junction-that-passed-drc).

## Native operation limits

Record the entire project directory digest. Use a fresh **HALF_OFFLINE** copy for native edits. Stop on any path, project, session, Board, PCB or digest mismatch. Leave originals, online projects and user windows untouched.

Refill copper, save, reopen and run the editor DRC on the copy. Independently check actual fills for shorts, disconnected nets, open ends and isolated islands. Keep the [native verification records](https://github.com/chihosin/coppertoys/blob/main/docs/GettingStarted.md#native-operation-limits) with the reviewed revision.

When the checks agree, [verify the exported files](fabrication.md). If they disagree, [compare the revision and the signal path](verification.md#when-checks-disagree). Use [RF and thermal analysis](simulation.md) for questions about fields or heat.

## Additional checks on Main

Check the [installed channel](start.md#updates) first. In Main, `quality.pad_notches` checks acute notches where a track meets a pad. Review exposed edges after drilling and copper fill separately from the centerline angles above. See the [inspection recipes](../sdk/pcb-inspection.md) and [geometry checks](../../src/py/coppertoys/skills/coppertoys/references/quality.md).

For a PCB-only mounting hole, Main can verify a named mechanical exception with `native-check --mechanical H1`. The check requires an unconnected mechanical hole. See the [native verification workflow](https://github.com/chihosin/coppertoys/blob/main/docs/NativeDesign.md#3-publish-a-copy-refill-and-reopen) for session ownership, refilling a staged copy and independent readback.
