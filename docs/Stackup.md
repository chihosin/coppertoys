# Verify multilayer stackups, through holes and reference copper

For saved multilayer through-hole boards, follow the [native workflow](NativeDesign.md) to refill, save, close and independently reopen a controlled copy. Obtain the `native-check/2` receipt and raw `native-films/2` export for the same revision. Never infer physical order from inner layer IDs.

## Check copper against Pro readback

Install `coppertoys[design,films]`. Export manifest path, Board UUID and check path as `MANIFEST`, `BOARD` and `CHECK`. The example selects the layer below the top as reference and uses `REFERENCE` as the reference net. Confirm this matches the intended return path first.

```python
import json
from os import environ
from pathlib import Path
from coppertoys import Project
from coppertoys.copper import CopperBoard
from coppertoys.geometry import reference_coverage
from coppertoys.measurements import metal

project = Project.read(environ["MANIFEST"])
proof = json.loads(Path(environ["CHECK"]).read_bytes())
native = proof["report"]
if native["project_sha256"] != project.digest:
    raise ValueError("Project and receipt revisions differ")
board = CopperBoard.from_project(project, environ["BOARD"], evidence=proof)
print(board.layers, board.stackup.dielectric_mm)
print(board.audit())
top, ref = board.layers[:2]
net = environ["REFERENCE"]
print(metal(board, net, ref).area)
traces = [t for t in board.traces if t.layer == top and t.net != net]
print(reference_coverage(board, traces, net, reference_layers={top: ref}))
```

`from_project` checks board and PCB identity, placement, pads, traces and fills. Specify a reference for each signal layer under test. Splits, foreign nets, openings or drills may cause gaps. Areas use mm² and distances mm. Projection alone cannot establish impedance, return quality or signal integrity.

## Saved copper and host readback

Omit `evidence` when saved `LAYER_PHYS` and associated `POURED` are complete. To use only the dielectric thickness from Pro, continue the example with disk geometry.

```python
from coppertoys.design import Design

pcb = project.board(environ["BOARD"]).pcb
if native["pcb"] != pcb.uuid:
    raise ValueError("PCB mismatch")
docs = project.streams[pcb.atoms[0].path].documents()
saved = CopperBoard.from_saved(Design(docs, stackup=native["stackup"]))
print(saved.audit())
```

This approach cannot confirm that tracks match the editor. Isolated fills remain in source records but contribute no effective metal. Missing fills on active zones stop calculation. Only explicit refill requests make the Pro adapter process poured layers in stack order.

## Read native Gerbers layer by layer

Set `FILMS` to the raw export directory. Supply comma-separated references for `DNP` and `MECHANICAL` according to actual assembly decisions. Use empty strings for empty sets. Continue the previous example.

```python
from coppertoys.delivery import review

def refs(key):
    return [v.strip() for v in environ[key].split(",") if v.strip()]

result = review(project.manifest, Path(environ["CHECK"]), Path(environ["FILMS"]),
                dnp=refs("DNP"), mechanical=refs("MECHANICAL"))
for side, row in result["layers"].items():
    print(side, row["copper_missing_mm2"], row["copper_extra_mm2"],
          row["missing_pads"], row["missing_traces"], row["missing_vias"])
print(result["drills"], result["assembly"])
```

Outer keys are `top` and `bottom`. For stack order 1, 15, 16, 2, inner files G1 and G2 map to `inner_15` and `inner_16` respectively. Check native order, Gerber settings, file numbering and headers. Resolve dark and clear polarities before comparing pre-drill fills, traces, layer-specific pads and retained rings at 0.003 mm registration tolerance. Matching unplated hole shapes on pre-drill films do not establish finished continuity. Check drill tables, outer `silk_mask_overlap`, assembly differences and source format errors separately.

The SDK can check a four-layer stack with two positive inner signal layers and through drills. For physical order 1, 19, 15, 2, G1 must represent layer 19 and G2 must represent layer 15. Swapped images, unsupported planes and unresolved drill spans block strict review.

[Production packaging](Fabrication.md#select-the-stack-and-check-printed-text) still accepts two layers only. Both `ctc export` and `ctc export --verify` reject `--allow-four-layer` pending independent qualification, even after a successful SDK review.

## Coverage

- Count only enabled TOP, SIGNAL, PLANE and BOTTOM layers. Require positive thicknesses, dielectric between copper layers and strictly increasing copper indices. Disk records alone cannot order equal `zIndex` values. If dielectric shares the next copper index, independent `getStackup` readback can resolve ties when copper and dielectric alternate and saved positions and thicknesses agree. Thickness precision is 0.001 mil with 0.0005 mil rounding tolerance.
- Clip metal to the outline and subtract through holes, slots and unplated mounting holes. Only plated barrels join layers. Removing a land on one layer leaves drill span unchanged.
- Coverage includes through holes, positive solid fills and explicit lines. Blind and buried vias, implicit negative planes, multi-board writes and electrical testing of physical boards remain outside scope.

## Trace local return paths

Use [the inspection guide](sdk/pcb-inspection.md) to select pad occurrences, supply domains, reference layers and fitted links. `quality.bypass_paths` measures local routes before the first layer transition. A globally connected plane can join a nearer via without a local surface route. Review the returned via IDs and plane names. Use `quality.emc_review` to examine coverage, explicitly identified transitions, perimeter stitching, projected loops and cable filters. Confirm each reference region and switch state independently.
