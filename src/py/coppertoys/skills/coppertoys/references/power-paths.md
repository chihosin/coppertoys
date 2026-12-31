# Check branch current and Kelvin routing

Use `coppertoys.power_paths` with the design extra. Run
`python examples/power_paths.py` in a checkout for a synthetic fixture.
Its feed and sense tracks meet at the shunt pad. The assumed peak loop
drop is 40 mV. Replace all fixture limits with your project evidence.

## Declare each path

Bind each branch to one operating condition. Use a new ID for every
branch and condition. Declare the trunk current separately. The SDK
does not infer loads, simultaneous currents, or polarity from names.

| Field | Meaning |
| --- | --- |
| `id`, `condition`, `load` | Unique branch ID, operating case, and load identifier. |
| `role`, `net`, `endpoints` | One of `trunk`, `load`, `return`, `force`, or `sense`. Supply the exact net and two unique `(ref, pin)` pairs of strings. |
| `rms_a`, `peak_a` | Positive current magnitudes in amperes. Peak must cover RMS. |
| `widths` | One record per traversed layer with `layer`, `width_mm`, `min_copper_mm`, `rms_a`, `peak_a`, and `source`. |
| `vias` | One record per traversed barrel with primitive `id`, `drill_mm`, `diameter_mm`, `rms_a`, `peak_a`, and `source`. Add `resistance_mohm` for a drop estimate. |
| `return_id` | Optional return branch for a trunk, load, or force path. It must use a different net and the same load, condition, and currents. |
| `drop` | Optional feed budget with `resistivity_ohm_mm`, `max_peak_mv`, and `source`. Requires `return_id`. |

Use qualification currents that cover both branch currents. Cite the
applicable process, temperature and pulse conditions in each source.
Verify the minimum finished copper with the fabricator. The saved stack
gives design thickness only.

## Reserve space before routing

Pass a qualified feed and return into the existing two-track demand.
Supply the layer, clearance to each side, gap, and cut in board millimetres.

```python
from coppertoys import planning
from coppertoys.power_paths import evaluate_power_paths, power_channel

section = power_channel(feed, back, layer=layer, outer_mm=guards, gap_mm=gap)
section.update(id="bus", cut_mm=cut)
openings = planning.measure_channels(design, sections=[section], rules=rules)
```

The helper rejects missing or insufficient qualifications. Each cut measures
a single opening. Inspect bends, escapes, layer changes, and return continuity
separately.

## Check drilled copper

Use a physical `CopperBoard` with a verified stackup. Supply one Kelvin
assignment per side of the shunt. Each names the force and sense branch IDs
and their exact pins on the same shunt.

```python
checks = [{"force": feed["id"], "sense": sense["id"],
           "force_pin": ("RS", "1"), "sense_pin": ("RS", "1")}]
report = evaluate_power_paths(board, [feed, sense, back], kelvin=checks)
for row in report["failed"] + report["unresolved"]:
    print(row)
```

A shared pin allows contact inside its land. Separate shunt pins require
separate board connections. Verify pin roles and package internals against
the datasheet. A `sense` branch alone requests no Kelvin check.

Inspect `segments`, `necks`, `vias`, `component_vias`, and `other_copper`.
Declare all paths in each connected component for the same condition.
Supported paths form a tree of distinct tracks and barrels joined at
declared pads. Pours, ambiguous IDs, shared trunks without pad boundaries,
and parallel via banks leave allocation unresolved. The SDK never divides
current by the number of vias.

Each layer change requires a complete annular ring on the entry and
exit layers. If a cutout or another drill clips a ring, the branch
stays unresolved and the SDK omits the loop drop estimate.

An optional `via_length` in mm changes path selection only. It cannot
supply a missing copper thickness.

The peak estimate sums resistivity times length over cross-sectional
area on both paths and adds the supplied barrel resistances. It uses the
smaller of the declared minimum and stack thickness. It excludes pad links,
contact losses, components, and transient inductance. A `measured` row
covers only the requested checks. It cannot establish temperature rise or
certify current capacity.
