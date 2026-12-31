# Collect independent route decisions

Use an offline review when an engineer needs to judge a local detour before seeing any algorithm output. Keep the packet, HTML, returned JSON, and interpretation in a private directory outside the repository. The page embeds the supplied board drawings.

## Freeze the evidence

1. Record the entire project directory digest. Match the Board, PCB, and any saved check to that revision. Stop on a mismatch.
2. Select the exact ordered lines between fixed endpoints A and B. Put any longer path in `context`. Choose the case order independently of rankings. Keep predictions and comparison results out of every field, including names and free text.
3. Use top-view millimetres with Y increasing downwards. Keep numeric layer IDs and physical stack order. Include only boards used in the review.

For saved projects, use `coppertoys.review_inputs.prepare_review(sources)`. In a checkout, run `python examples/independent_review.py selections.json NEW_DIRECTORY`. Paths resolve relative to the selections file. An example selection follows.

```json
{
  "sample": {
    "manifest": "copy/board.eprj3",
    "windows": [
      {"primitive_ids": ["first", "middle", "last"], "spacing": [0.1, 0.1, 0.12]}
    ]
  }
}
```

Use real, consecutive primitive IDs in `quality.routing_jogs` order and the applicable track, pad and via spacings in mm. Set `board` for a specific Board UUID and `check` for a matching native receipt. Windows can include neutral `constraints` and a boolean `special`. The SDK rechecks every project and receipt after preparing the batch. A corrected drawing can change the batch ID. Keep each return with the original packet. Share only `review.html` with the authorized reviewer. Keep the frozen packet to run `python examples/independent_review.py NEW_DIRECTORY/packet.json RETURNED.json --reconcile`.

The following functions take a project-keyed `boards` mapping, ordered `cases`, and a fresh output directory path. The SDK checks the supplied drawings against the case lines. The caller verifies those drawings against the original source.

```python
import json
from pathlib import Path

from coppertoys.independent_review import (
    build_review_packet,
    reconcile_review,
    render_review_html,
)


def prepare(boards, cases, output):
    packet = build_review_packet(boards, cases)
    page = render_review_html(packet)
    root = Path(output)
    root.mkdir(mode=0o700)
    (root / "packet.json").write_text(json.dumps(packet, allow_nan=False), encoding="utf-8")
    (root / "review.html").write_text(page, encoding="utf-8")


def check(output, returned):
    frozen = json.loads((Path(output) / "packet.json").read_text(encoding="utf-8"))
    return reconcile_review(frozen, Path(returned).read_text(encoding="utf-8"))
```

Each board needs `project` matching its key, `board` and `pcb` UUIDs, a lowercase SHA-256 `revision`, and `check` set to the matched check digest or `None`. Supply `layers` as a list of `{id, name}` objects, the outline as SVG path data in `edge`, and `bounds` as `[xmin, ymin, xmax, ymax]`.

Each item in `features` has seven entries. Begin with `[kind, net, layer_ids, identity]`, then append the three entries for that kind.

| Kind | Last three entries |
| --- | --- |
| `line` | Start point, end point, width. Supply one layer and a unique source ID. |
| `via` | Center, diameter, drill diameter. |
| `pad`, `hole`, `limit`, `fixed`, `zone` | Center, SVG path data with even-odd fill, bounds. Use `fixed` for fixed copper, including solid FILL records. Use `zone` only for dynamic pours from a matching check. |

Each case needs `project`, `net`, `layer`, and `lines`. Each line has `id`, `a`, `b`, and `width`. Orient each line along the path. Keep a single width between A and B. Set `spacing` to the clearances from track to track, SMD pad, and via in that order. For `terminals`, supply two lists of `{type, name}` objects, one list per endpoint. Use `pad` or `via` as the type and an empty list for a trace joint. Optional `context` contains the ordered core lines as one contiguous sequence. Use `constraints` for neutral text about limits and missing evidence. Set `special=True` for board-specific cases.

## Collect and reconcile

Open **review.html** locally. Judge the orange path with the original layer, width, endpoints, and constraints. Record a reason and whether a same-endpoint alternative exists. For removal, describe that alternative or join the sketch to B. Expand **Wider reroute** to record a different goal, affected layers, protected nets, and permission to move copper. A sketch expresses intent only.

Export JSON before closing. Use **Import** on the same page to resume. Editing a confirmed answer makes it a draft. Preserve the original return unchanged. Pass its text to `reconcile_review` to detect duplicate JSON keys. Keep browser tests separate from engineer returns. A digest binds content to the frozen packet. It cannot authenticate the reviewer.

On any mismatch, keep the file and inspect the error before comparing labels. The result groups case IDs. The `confirmed` count includes confirmations excluded from `eligible`.

- Keep `pending` and `draft` out of comparisons.
- Review `uncertain`, `scope_mismatch`, `special`, and `reroute` separately. These groups can overlap.
- Among the remaining cases, count an absolute centerline once across projects, nets, layers, directions, and collinear splits. Coordinates round to six decimal places in mm. Matching decisions keep the first ID in `eligible` and the rest in `duplicate`. Opposite decisions place every matching ID in `conflict`.
- Compare `eligible` IDs with the frozen evidence only after submission. Record interpretations separately. A selected sample cannot establish accuracy. Check any proposed replacement in a fresh controlled copy before claiming physical feasibility.
