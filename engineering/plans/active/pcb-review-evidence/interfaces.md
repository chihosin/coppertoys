# Interface decisions for PCB review

[Implementation plan](README.md) · [Prototype evidence](evidence.md)

The approved interfaces are implemented through 9B. JSON excerpts show selected fields. See the [acceptance record](acceptance.md) for observed results. The [existing SDK](../../../../ARCHITECTURE.md) owns project identity, measurements and comparisons. Cruncher presents SDK results. A project supplies its acceptance criteria, board-specific exceptions and design decisions.

These views need no changes to [index v1](../../../../contracts/README.md) or the editor bridge. If a shared protocol must change, start in [TypeSpec](../../../../src/tsp/main.tsp). Regenerate the contracts and test existing readers before proceeding.

## Review summary

The [review API](../../../../src/py/coppertoys/review.py) already returns requested checks, policy, failures, missing evidence and advisories. [Copper coverage](../../../../src/py/coppertoys/_copper_review.py) already counts traces by layer and net. [Routing checks](../../../../src/py/coppertoys/_routing_review.py) retain object IDs and coordinates. [Local views](../../../../src/py/coppertoys/_review_view.py) can render the same area with and without pours.

The gap is the work a reader must do to connect these facts. In the blind review, counts reached the report while several affected objects did not.

| Option | Compatibility and context | Implementation and maintenance |
| --- | --- | --- |
| Counts alone | Smallest result. Loses object identity, units and location. | Low initial cost. Every caller rebuilds the lookup. |
| Append a summary to each full result | More bytes and new default keys. Strict consumers can break. | One projection, two copies of each selected fact. |
| **Offer a separate summary** | Existing output stays intact. Detail remains available. | One SDK projection and a CLI flag. Test mappings when a check changes. |
| Change every measurement to a new finding format | Forces migration of scripts and consumers. | Highest cost. Reconsider only if several checks lack the same essential fact. |

Use the same projection for a Python caller and the CLI. Keep the existing [PCB method](../../../../src/py/coppertoys/easyeda_pcb.py) and its pending-edit restrictions.

```python
from coppertoys.review import summarize_review

report = pcb.review(checks=["routing", "copper"])
brief = summarize_review(report, examples_per_check=1)
```

The CLI equivalent is `coppertoys pcb review --path "$MANIFEST" --only routing --only copper --summary`.

Excerpt using the Orbit observations. The angle is rounded for display.

```json
{
  "groups": {
    "acute_junctions": {
      "count": 20, "unresolved": 0, "groups": 1, "group_count": 20,
      "examples": [{
        "pointer": "/checks/routing/acute_junctions/0",
        "net": "GND", "layer": 2, "xy": [-1.3716, 0.180575],
        "primitive_ids": ["id105", "id354"], "angle": 82.5
      }]
    }
  }
}
```

- Keep the original status, evidence kind, requested scope, policy, profile digest, failures, advisories and missing evidence. Retain available project, Board and PCB identifiers. An in-memory draft has no new saved revision. A pointer resolves only within its source report.
- Count findings by check, physical layer and net. Use a known region when provided. Never merge nearby but unrelated objects by distance alone. For coverage use the existing denominator. Preserve the distinction between centerline angles and actual copper corners.
- Select one example from the largest group by default. Break ties by layer, net and object identity. Additional examples visit other groups first. Show total and omitted counts. Label a representative example as such. Frequency says nothing about electrical risk.
- Preserve all failure and missing categories even at a zero example limit. Include unresolved reasons, bounded examples and a way to locate detail. Treat unknown check shapes as unmapped with a reference to the full result. Never infer a pass. Reject invalid limits and a summary passed as a full report.
- Use mm for board coordinates and degrees for angles. Keep original IDs and units in detail. Provide `layer`, `xy` and optional `net` for `quality.review_svg`. Preserve a source reference when a location is unknown. Do not inline SVG, rerun geometry or generate files.
- Bind short reason and follow-up codes to the measurement. A fully covered trace merits a refill and continuity check **if changed**. A jog may protect clearance. A graphic count cannot identify letters. Disabling a reminder changes the advisory, never the measured facts or failure list.

A [pour attachment](../../../../src/py/coppertoys/_review_checks.py) describes the local fill. Preserve the observed attachment, rule setting, spoke count, layer and separate tracks. A local attachment mismatch can be advisory even when its inner measurement says `failed`. Only the connectivity audit establishes an open net. Never infer which attachment style the designer wanted from a net name.

## Rule comparison

A user can confirm a target while the editor still rejects it. Prefer independent facts derived from the current reports.

| Choice | What callers receive | Compatibility and cost |
| --- | --- | --- |
| One status per rule | One short answer, with conflicts or consent hidden | Cheap rendering. Callers reconstruct the missing dimension. |
| Persist a second rule history | Full snapshots on every change | New schema, duplicated state and invalidation on every edit. |
| **Explain existing comparisons on demand** | One row per target or scoped difference | Reuse decision IDs and cached contexts. Test the mapping at each source. |

| Question | Existing owner | Proposed addition |
| --- | --- | --- |
| Where did this target come from? | [Selection and proposal](../../../../src/py/coppertoys/profiles/planning.py) | Record origin as each value is resolved. Equal numbers cannot establish origin. |
| What did the user decide? | Rule review ID and [placement decision](../../../../src/py/coppertoys/profiles/placement.py) | Keep separate. An absent decision stays open. |
| What does the editor allow? | [Default readback](../../../../src/py/coppertoys/profiles/review.py), [saved selectors](../../../../src/py/coppertoys/pcb_rules.py), [native rules](../../../../src/py/coppertoys/electrical.py) | Name the scope, readback source, units and unresolved overrides. |
| What does a candidate do? | [Intent comparison](../../../../src/py/coppertoys/profiles/intent.py) and [size checks](../../../../src/py/coppertoys/route_checks.py) | Associate submitted measurements with the existing context and observed bounds. Keep the evidence grade. |

Offer `profiles.plan_pcb(..., explain=True)` and `profiles.check_intent(..., explain=True)` as keyword options. Cruncher can render these additions in text or JSON with `ctc profile plan --explain` and `ctc profile check --scope pcb --explain` alongside their existing arguments. Both options default to false. Reject the PCB option for schematic checks.

A synthetic proposal demonstrates the fields. The fixture supplies a simulated native readback.

```json
{
  "status": "confirmed",
  "requiresNativeChanges": true,
  "comparison": [{
    "field": "via_outer_mil", "origin": "profile", "scope": "board_defaults",
    "unit": "mil", "target": 15, "readback": "native",
    "current": 20, "minimum": 16, "relation": "below_minimum"
  }]
}
```

Preserve profile discovery and starter inheritance. An invalid selected profile remains an error. Expose field origins for project targets, starter values, explicit options and derived choices. Keep changes, protected scopes, pending items and native conflicts distinct. Derive structured differences at the existing comparison sites. Never parse warning prose. Preserve the existing handling of lower and upper limits, including their different effects on approval.

The comparison covers track width, through-via outer diameter and drill diameter. A mixed clearance table can leave the default set incomplete. Independently readable sizes have `partial: true`. Inspect their relations even if the legacy `nativeConflicts` list is empty. These observations leave approval IDs unchanged. Also expose existing stack and clearance differences with their actual scope. An unread default is unknown. A different legal default is a difference. A value outside the applicable limits is a conflict. A selected default does not establish the effective value inside a region.

For 8B, add compact references under each candidate. In the synthetic region test the same 6 mil escape passes a 4 mil minimum outside the region and violates an 8 mil minimum inside it.

```json
{
  "candidate": "A", "route": 0, "context": 0, "field": "widthMil",
  "observed": 6, "unit": "mil", "minimum": 8,
  "source": "submitted_facts", "rule_source": "saved", "relation": "below_minimum"
}
```

Reference the report's existing `rules` table. A pair comparison uses `rules[context].pairs[pair]` for its declared members and selected rule. A submitted peer may differ from the other member of the pair. Resolve net, peer, layer and region together. Show missing scope when resolution fails. Use the existing conversions for saved radii, native diameters and mixed units. Keep `electrical.route_sizes` and `route_checks.plan_size_conflicts` within their net-wide scope. Use `pcb_rules.inspect_rules` for saved scoped resolution. Preserve `compare_rules` for revision comparisons. Check pressure on output by grouping repeated comparisons with counts and representative route indices. User-supplied verification flags remain assertions. Only separately bound measurements support claims about a finished board.

Keep explanations outside profile files, `decision_targets`, approval IDs and the [placement baseline](../../../../src/py/coppertoys/profiles/placement.py). Preserve legacy decisions, adjustment bounds and routing holds. No new writer or automatic profile initialization. Leave the [separate layout rules workflow](../../../../src/py/coppertoys/layout_rules.py) and its approval ID untouched. The [profile application plan](../design-profile-v2/README.md) retains its own qualification requirements.

## Verification outcomes

The [native checker](../../../../src/py/coppertoys/native.py) already separates editor data, electrical comparison and copper audit in a sealed receipt. A single aggregate status hides their different outcomes. A new receipt schema would also require changes to [delivery](../../../../src/py/coppertoys/delivery.py). Use a derived breakdown and preserve the receipt.

The existing [inspection adapter](../../../../src/py/coppertoys/inspection.py) already classifies receipt results in `inspect_native`. Preserve its public mutation contract and reuse its decisions. Keep the full `inspect_design` path for film bundles.

Use `inspection.explain_check(path, project)` as a small receipt-only view over `native.read_check` and `inspect_native`. For a fresh check, `coppertoys native-check --path "$COPY" --out "$CHECK" --explain` returns the normal summary with an additional breakdown on stdout. The Python equivalent is `native.check_project(client, path, out, explain=True)`. It checks the written receipt against the digest of this invocation before returning an explanation. Import it only when requested. The default checker must keep its current dependencies. Do not change the bytes written to the receipt or require a second native invocation.

| Evidence | Interpretation |
| --- | --- |
| Completed check with an explicit predicate | Pass or fail that predicate. Use `drc_passed`, per-sheet ERC rules, connection differences and `copper_issues`. Preserve warnings. |
| Geometric screen or preference | Measured, with optional advisories. A zero count alone grants no approval. |
| Partial or missing evidence | Incomplete, with the reason and the missing input. Preserve coexisting findings. |
| Explicitly inapplicable | State why the check cannot apply. An unrequested check is absent. An empty eligible set alone proves no pass. |
| Execution or identity error | Keep the error code. Reject mismatched inputs. No substitute success report. |

Retain the [review CLI](../../../../src/py/coppertoys/routing_cli.py) codes of 0 for measured or advisory results, 2 for incomplete checks and 3 for failures. Keep 1 for operational errors. A completed native check keeps 0 for passing or warning results and 3 for failures. Cruncher profile commands keep [their own exit codes](../../../../packages/coppertoys_cruncher/src/py/coppertoys_cruncher/profile.py), including 4 for incomplete or pending results.

For a synthetic one-page board, the optional breakdown might include the following independent results.

```json
{
  "status": "failed",
  "breakdown": {
    "drc": {"outcome": "pass", "violations": 0},
    "erc": [{"sheet": "sheet-a", "outcome": "pass", "findings": 0}],
    "connections": {"outcome": "pass", "differences": 0},
    "geometry": {"failures": ["inside_drill"], "missing": []}
  }
}
```

A saved review can have a physical failure **and** missing power rules. A valid failed receipt can show zero DRC violations and two traces inside drill holes. Both remain visible. A raw `examine` report can support the scoped review under existing checks. Only a validated receipt supports this replay. Never join results across different targets or revisions.

## Desktop failures

The [CLI](../../../../src/py/coppertoys/_cli.py) acquires a task client. [Client.task](../../../../src/py/coppertoys/client.py) tracks pending sessions. [TaskDesktop](../../../../src/py/coppertoys/_server.py) can borrow an existing bridge or attempt a private launch on macOS. [Desktop.call](../../../../src/py/coppertoys/_desktop.py) propagates the editor error. The same error can arise on different paths.

Prefer stage information on the existing error over a new daemon, unconditional retry or process-wide lock. Report only observed facts. Preserve existing consistency diagnostics and the primary exception through cleanup. Keep client paths, project contents, session IDs and endpoints out of portable summaries.

```json
{
  "error": {
    "code": "BRIDGE_NOT_READY",
    "diagnostics": {
      "stage": "open", "bridge": "borrowed", "attempts": 1,
      "session_acquired": false, "cleanup": "no_owned_session"
    }
  }
}
```

Unknown ownership remains unknown. Distinguish preflight, launch, open, mode and identity checks, invocation, consistency, close and cleanup when observable. Keep the native CLI error envelope and Cruncher's existing failure shape. Preserve the client-specific code in both. An unreturned session ID does not prove that the editor created no resources.

| Option | Operational cost | Decision |
| --- | --- | --- |
| Add observed facts to a failure | Small error payload, no extra calls | Start here. Leave successful responses alone. |
| Retry every failed open | Can repeat an open after an ambiguous response | Reject. Ownership must be settled first. |
| Serialize all operations | Blocks independent work and adds recovery state | Reject. Limit any coordination to a demonstrated shared resource. |

Only consider scheduling changes after [controlled reproduction](evidence.md#desktop-matrix-d). If the cause lies in Pro, document the limitation and a safe manual recovery. Retain cross-platform behavior when private launch support is unavailable.
