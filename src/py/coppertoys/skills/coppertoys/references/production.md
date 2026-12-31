# From project copy to manufacturing review

## Select the correct candidate object

Identify the function's input type first. High-level `EasyEDADesign` contains the project, sheets and `pcb`. Isolate branches with `fork()` and inspect `preview()` after changes. Board-level `coppertoys.design.Design` holds only the PCB and embedded definitions. It lacks a `pcb` property. Read saved records for the selected board with `read_documents` and compare before and after with `candidate.changes`. Each type requires its own functions.

For a board-level `Design` with active pour boundaries, use a fresh directory for native verification. This also handles orphaned POURED records left before you added the first boundary.

```python
from coppertoys.candidate import save_candidate
from coppertoys.native import verify_refill_bundle

with client.task() as task:
    path = save_candidate(
        task, manifest, destination, board,
        expected_digest=project.digest, repour=True,
    )
receipt = verify_refill_bundle(destination, expected_digest=project.digest)
```

The default save rejects stale copper. With `repour=True`, the SDK clears cached fills only in the staged copy, checks geometry and rebuilds copper in `project/`. On Pro 4.1.140 it verifies the owned `HALF_OFFLINE` session for the save and a separate one for readback. The desktop can stay `ONLINE`. Legacy clients need a connected `HALF_OFFLINE` bridge. An unverified session blocks the success receipt. Check `failure.json` if staging has started.

Identify fixed components, DNP and references authorized to move at the higher level. DNP retains copper pads. Check IDs, nets, widths, layers and locks for every connected primitive. When only straight traces with one endpoint at the pad center are permitted, the following function returns a new branch while preserving the input. Offsets, clearances and widths use mm with Y down and counterclockwise angles. Recheck authorization on every call.

```python
from coppertoys.candidate import changes
from coppertoys.design import Design
from coppertoys.native import read_documents


def translated(pcb_file, ref, dy, movable, fixed, nets, approved):
    base = Design(read_documents(pcb_file))
    if ref in fixed or ref not in movable or set(fixed) & set(movable):
        raise ValueError("Check component permissions")
    if base.attached(ref) != set(approved):
        raise ValueError("Check incident IDs")
    x, y, angle = base.pose(ref)
    trial = base.reconnected(
        ref, (x, y + dy, angle), movable=movable,
        allowed_nets=nets, primitives=approved,
    )
    if trial.via_keepouts():
        raise ValueError("Via in prohibited region")
    return trial, changes(base, trial)
```

`reconnected` preserves trace IDs, widths, layers and remote endpoints. Arcs, vias, cross-pad contact, ambiguous anchors or off-center traces cause failure. When rerouting, follow the [routing recipe](sdk.md) to remove and rebuild individual segments. Moving a candidate invalidates old pours. Check traces first, then save, repour and reopen in a fresh HALF_OFFLINE directory.

## Distinguish saved data from live evidence

`CopperBoard.from_project(project)` reads the disk cache. For a matching `native-check/2` record, pass `evidence`. Record `board.evidence`. Inspect shorts, disconnected, open_ends and minimum in `audit()`. Incomplete paths lack comparable lengths. Total net length includes branches. Differential checks require two explicit start and end pad pairs and a caller-supplied tolerance in mm.

```python
from coppertoys.copper import CopperBoard
from coppertoys.measurements import differential_pair
from coppertoys.geometry import reference_details


def inspect_pair(project, positive, negative, limit, signal, ground, layers, proof=None):
    board = CopperBoard.from_project(project, evidence=proof)
    pair = differential_pair(board, positive, negative, tolerance=limit)
    traces = [t for t in board.traces if t.net == signal]
    if not traces:
        raise ValueError("No such routed signal")
    coverage = reference_details(board, traces, ground, reference_layers=layers)
    return board.evidence, board.audit(), pair, coverage
```

Represent each endpoint as a pair of strings. Map signal layers to reference layers explicitly. Verify the stackup source for vertical via lengths. Report length lacking reference copper, trace spacing and length mismatch separately. Equal length alone cannot establish impedance or return quality.

## Export by variant

Provide a complete assembly plan. Key `name` identifies the variant. `parts` maps references to `fit` and `lcsc`. Check omitted, manual, mechanical and BOM exclusion properties. Explain quantity differences per reference. Export to a fresh directory outside the project.

```python
from coppertoys import EasyEDAPcb


def artifacts(manifest, plan, folder):
    fab = EasyEDAPcb(manifest).fab(variant=plan)
    folder.mkdir(exist_ok=False)
    report = {}
    for key, product in [
        ("bom", fab.to_bom()), ("pnp", fab.to_pnp(units="mm")),
        ("copper", fab.to_gerbers(profile_cutouts=True)),
        ("drill", fab.to_nc_drill()),
    ]:
        product.write(folder)
        report[key] = (product.status, product.omitted,
                       {f: product[f].count for f in product})
    return report
```

Inspect diagnostics and omissions per file. Keep saved-state exports separate from Pro output. Run `delivery.review` to verify native records, Gerber, drills and assembly tables for the same revision. Check ERC, part numbers and physical board requirements separately. Matching artwork establishes only agreement with that revision's geometry.

## Verify with the installed SDK alone

Repour, save and independently reopen a fresh copy. Pass the artwork directory bound to the reopening record to the checker. All paths must refer to one revision. An initial save report cannot replace reopening evidence.

```sh
python -IB -m coppertoys.inspection "$MANIFEST" "$CHECK" "$FILMS" > "$REPORT"
```

Add --minimum-gap-mm, --dnp for each omitted part and --mechanical for each mechanical part as applicable. For differential checks pass --pair with four REF.PIN values in positive start, positive end, negative start and negative end order, followed by --tolerance-mm. For full-width reference checks pass --signal, --reference-net and --reference-layer for each signal layer, for example 1:2. Repeat --signal for multiple nets. For Python see the coppertoys.inspection.inspect_design signature. Check failed, missing, warnings and individual objects. Status 1 indicates failure and 2 indicates missing evidence or invalid arguments. Status 0 still requires assembly, warning and project constraint review.

For independent reopening acceptance add `--saved "$SAVED"` or `saved=Path(saved_path)`. SAVED is the raw JSON returned by `examine(..., repour=True)`. Inspect reopen.sessions, rebuilt and delta. Defaults verify only the reopening record and artwork, leaving session independence unverified. Keep the pre-repour Project object and use pcb.verify_refill to check unauthorized changes too.

Add `--artwork` or `artwork=True` for strict two-layer review of copper, outline, masks, paste and drills. For two positive inner `SIGNAL` layers and through drills, also set `--allow-four-layer` or `allow_four_layer=True`. If the four-layer board has silk strings, supply `--silk-font` and `--minimum-silk-iou` together. Verify the physical order against the native stack and Gerber headers. Map G1 and G2 by position, even when the saved layer IDs skip numbers. Stop on unsupported planes, ambiguous spans or unexpected files.

Check `artwork_sha256` for the selected native files. Keep any failed report and inspect each layer with `delivery.review`. Review `reference_obstacles` for foreign conductors and holes over reference gaps. Clearances and blank areas may have no direct overlaps. Still check `reference`.

For assembly plans pass --variant factory.json alongside --dnp and --mechanical. Check variant.groups, missing_both, supplier_differences and non_smt_paste. Paste records cover numbered single-layer pads. Confirm openings individually for manual and omitted parts. Check mounting slots and custom footprint graphics separately. Never automatically mask paste or override native BOM from these results.

With a complete plan, inspection treats numbered single-layer pads on declared DNP and mechanical parts as intentional omissions. For example, use `--variant factory.json --dnp R2 --mechanical TP1`. Each side's `stencil.omitted` lists these targets. Paste on them appears in `unexpected` and fails inspection. Missing apertures on fitted pads and shared windows still fail. Without a plan, all targets require paste.

To locate paste over via drills, add `paste_drills=True` to `delivery.review` with the same check, films, variant, DNP and mechanical selections. Read `result["layers"][side]["paste_drills"]` for each outer face. Compare `affected` with `checked` and `eligible`. Check `unresolved` and `uncertain_windows` even when a drill already overlaps a different window. Count each affected drill once per face. Resolve conflicting Gerber transforms before interpreting either side. Missing or misaligned paste leaves the count unknown. Keep the separate `stencil` discrepancies.

Use `advisory` to locate positive overlaps by saved via ID, Excellon operation and axis endpoints in board mm, Y down. Each via counts once per face. Check `unassigned` for hits outside numbered lands and `excluded` for other holes. In `lands`, repeated pad numbers use a `#local_id` suffix. Compare `covered_mm2` with `area_mm2` and inspect the window IDs. Confirm hole treatment with the assembler even when the mask covers the via or the overlap count is zero. Geometry alone cannot approve or rule out the process.

On strict artwork failure, check side and type in film_conflicts. silk_mask_hits gives bounds, xy in board mm and area_mm2 for each overlap with an opening. Fix conflicts even with zero native DRC findings and recheck using a fresh project and artwork. Also inspect copper point_contacts.

## Inspect final geometry

Use `inspection.inspect_process(manifest, check, films, profile=profile, variant=variant)` on a verified export. Use an assembly plan with a named variant and a fit decision for every reference. Check registration of the full profile and both masks. Supply the process identity, service, revision, source, stack, finish, mask, milling method and selected limits. Review same-net gaps, necks, fragments, plated slots, rings, mask dams, legend and board edges. Keep every failed and unresolved item. Use `delivery.orientation_review` with registered real legend, drawings and normalized placement maps. Follow [the inspection recipes](https://github.com/chihosin/coppertoys/blob/main/docs/sdk/pcb-inspection.md).

Compare tool diameter, plating and both slot endpoints. Extents alone cannot verify a slot. Native acceptance and strict delivery require clean shorts, disconnected, open_ends, isolated_fills, point_contacts and inside_drill. A historical success needs a matching current readback. Retain failed receipts and rerun native-check on the verified copy after correcting defects.

## Explain the handoff

Use `inspection.inspect_legend` for an independent list of expected board strings, actual ink and physical reading direction. Give each layer and text occurrence, the exact supported font and an agreed minimum IoU. A symmetric label can match without proving direction. Do not substitute another font for a native default. Compare `profiles.compare_process` with measured process limits when the designer supplies a service and variant.

For a [compact report](https://github.com/chihosin/coppertoys/blob/main/docs/sdk/application-check.md#summarize-delivery-evidence), pass the requested families and existing reports to `inspection.summarize_delivery`. Keep each original report, failed and unresolved findings, exceptions and review items. Use the original variant path when joining the assembly and process evidence. Check the named source at each example pointer. A changed variant, font, process or board can invalidate prior findings even when package bytes look the same. Four-layer review is available in the SDK. Four-layer Cruncher publication and verification remain disabled pending independent qualification.
