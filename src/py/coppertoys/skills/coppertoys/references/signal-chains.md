# Check a signal across series devices

1. Read the schematic and component pin tables. Write the expected endpoints and nets before inspecting the routed board.
2. List both lanes in source-to-receiver order. Use explicit polarity. An active-low name such as `BOOT_N` gives no evidence of a differential pair.
3. Split the path at each series device. Keep each net separate. Check the fitted variant and the device's internal function independently.
4. Supply only limits with a project source. Review the measured sections, violations, and missing evidence separately.

Save a request like this as `signals.json`. The fixture uses two series resistors and illustrative limits in mm.

```json
{
  "chains": [{
    "id": "data",
    "kind": "differential",
    "source": "Pin table A and routing budget B",
    "strength": "required",
    "sections": [
      {
        "nets": {"positive": "P", "negative": "N"},
        "roles": {
          "positive_start": "U1.1", "positive_end": "R1.1",
          "negative_start": "U1.2", "negative_end": "R2.1"
        }
      },
      {
        "through": {"positive": "R1", "negative": "R2"},
        "nets": {"positive": "P2", "negative": "N2"},
        "roles": {
          "positive_start": "R1.2", "positive_end": "U2.1",
          "negative_start": "R2.2", "negative_end": "U2.2"
        }
      }
    ],
    "limits": {"section_skew_mm": 0.1, "total_skew_mm": 0.01, "same_sequence": true}
  }]
}
```

In a checkout, run `python examples/signal_chains.py "$MANIFEST" signals.json --board "$BOARD"`. Add `--variant` for a complete assembly plan, `--profile` for DESIGN.md, or `--check` for a matching native-check/2 receipt. Use a verified stackup. For the installed SDK, run the equivalent Python call.

```python
from pathlib import Path
from coppertoys import Project
from coppertoys.eprj3 import decode
from coppertoys.signal_chains import measure_signal_chains

report = measure_signal_chains(
    Project.read(manifest), **decode(Path("signals.json").read_bytes()),
    board=board, profile=profile, variant=variant, evidence=check,
)
print(report["status"], report["failed"], report["advisory"], report["unresolved"])
```

Omit unused keyword arguments. Pass the decoded assembly plan as `variant`. Without a plan the check uses saved fit data. A fitted link establishes the expected component identity only. The check never infers conduction through a package.

## Bind endpoints

Use a unique `REF.PIN` or a selector such as `{"instance":"sch_$top","component":"load","pin":"1","footprint":"load","pad":"P"}`. The pad is the local pad ID. Check standalone PCB pads on each net, including disconnected pads. An unexpected pad keeps that section unresolved. Inspect resolved identities, saved net names, and schematic aliases under each section's `endpoints`. Differential sections require matching PCB pair declarations or a compatible explicit profile.

For a single path use `"kind":"path"`, `"nets":{"path":"CLK"}`, and `"roles":{"start":"U1.1","end":"R1.1"}`. Add `"through":{"path":"R1"}` to the next section. Select the other pin and pad on the same instance.

Declare expected taps on a section with `"branches":{"path":["TP1.1"]}`. Inspect `declared`, `unexpected`, missing endpoint reasons, and `off_path` copper IDs. A declaration cannot establish a unique physical route. Branched sections remain unresolved, including disconnected extra pads.

## Read the measurements

Use `evaluated` to find each chain by ID. Section IDs count from one. Check `failed` for required violations, `advisory` for preferred violations, and `unresolved` for missing evidence. One chain can have both violations and gaps.

- Length includes pad-center links and physical layer separation at each via. The check omits package travel. `length_mm` limits the longest lane.
- Signed skew is positive length minus negative length. Apply absolute maxima with `section_skew_mm`, `running_skew_mm`, and `total_skew_mm`. A later cancellation preserves earlier violations.
- Inspect `geometry` for each lane's ordered `sequence`, via depths, and transition coordinates. Set `same_sequence` to true to require matching layer order.
- `stagger_mm` limits the absolute projection of the positive via minus the negative via along their common incoming direction. It requires matching layer sequences. Nonparallel or missing approaches leave that comparison unresolved. `station_skew_mm` compares planar distance traveled before each via, including earlier detours.
- To require one common layer across all sections of several chains, add a top-level `groups` list. Each entry names a distinct check, for example `{"id":"bus","source":"Routing plan","strength":"preferred","members":["clk","data"]}`. Omit groups when no such constraint applies.

## Model delay only with explicit assumptions

Add a `delay` object to a chain. Give a `source`, positive effective `layer_ps_per_mm` rates keyed by layer ID strings, and a positive `via_ps_per_mm` rate for paths with transitions. Supply `package_ps` by `REF.PIN` for every endpoint, including both pins of each series device. Allocate package delay once across its pins. Explicit zeros need a source.

The model sums planar length times each layer rate, physical via depth times the via rate, and pin delays. Use `delay_ps` and `skew_ps` under `limits` for absolute maxima. Missing inputs leave geometry visible and modeled delay unresolved. These estimates do not verify impedance, return paths, coupling, or measured electrical timing.
