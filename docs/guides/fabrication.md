# Verify manufacturing files and assembly

Generate Gerbers and drill files for a saved board, then compare the files on disk with a second export. Keep the assembly list and the 3D preview handy for the final review.

## Export Gerbers and drills

[Confirm the board and revision](project.md) first. Run these commands in Bash for a single-board project. For a project with several boards, add `--board "$BOARD"` to both commands that run `ctc fab`. Choose a fresh output folder outside the project.

```sh
OUT="$(mktemp -d)"
ctc fab --path "$MANIFEST" --out "$OUT/films"
ctc fab --path "$MANIFEST" --out "$OUT/films" --verify
```

Open the report ending in `.fab-report.json` under `$OUT/films`. Check the project digest, Board UUID, layer order, variant and diagnostics. The `--verify` run uses the same inputs and options to compare every file, including the report.

If verification fails, keep the original export. Compare the input digest and options before generating a new set in a separate directory.

## 3D preview

For a single board, run the following command from the same terminal.

```sh
ctc glb "$MANIFEST" --texture-ppi 1016 --html -o "$OUT/model"
```

Open the generated HTML in a WebGL 2 browser. Rotate the board to check the bottom layer and mounting holes. [Orbit](../Orbit.md#rotate-the-board) shows a bare board because it has no component models.

For an assembled board, match the [bill of materials and placement table](../Assembly.md) to the intended variant. Check the [3D model sources](../SOLID.md#model-sources-and-assembly-plans) for each fitted part. A missing model can leave an installed component out of the preview.

## Before handoff

- Check plated and non-plated drills separately against the intended holes.
- Match the [native checks](inspection.md#native-operation-limits) to the revision you plan to order.
- Check fitted and unpopulated references against the [assembly variant](../Assembly.md). Use the [manufacturing checklist](https://github.com/chihosin/coppertoys/blob/main/docs/Fabrication.md) before approving production.
