"""Compare ordinary planar routes without assigning a score to design intent."""

from collections import defaultdict
from itertools import pairwise
from math import atan2, degrees, dist, remainder

from shapely import LineString

from .copper import Trace
from .geometry import parallel_sections

_EPS = 1e-9
_ANGLE = 1e-5


def _angle(a, b):
    return degrees(atan2(b[1] - a[1], b[0] - a[0])) % 360


def _change(a, b):
    return abs(remainder(b - a, 360))


def _departure(points, land):
    """Measure the first visible segment, even if a bend lies inside a land."""
    for a, b in pairwise(points):
        line = LineString([a, b])
        if not land.covers(line):
            return _angle(a, b), _offset(points[0], a, b)
    return None, None


def _offset(p, a, b):
    return abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / dist(
        a, b
    )


def _balance(intervals):
    """Measure the nearest opposing edges over their common projected length."""
    length = imbalance = 0.0
    for spans in intervals.values():
        cuts = sorted({x for lo, hi, _, _ in spans for x in (lo, hi)})
        for a, b in pairwise(cuts):
            nearest = {}
            for lo, hi, side, gap in spans:
                if lo <= a and b <= hi:
                    nearest[side] = min(nearest.get(side, gap), gap)
            if len(nearest) == 2:
                length += b - a
                imbalance += (b - a) * abs(nearest[True] - nearest[False])
    return {
        "length_mm": length,
        "mean_difference_mm": imbalance / length if length > _EPS else None,
    }


def _parallel(pairs, route, peers, limit):
    if limit is None:
        return None, None
    path = [
        Trace(route.net, route.layer, route.width, a, b, str(i))
        for i, (a, b) in enumerate(pairs)
    ]
    spans = defaultdict(list)
    gaps = defaultdict(list)
    for hit in parallel_sections(path, peers.values()):
        if hit["gap"] > limit or hit["length"] <= _EPS:
            continue
        peer = peers[hit["second"]]
        a, b = sorted((peer.a, peer.b))
        dx, dy = (b[0] - a[0]) / dist(a, b), (b[1] - a[1]) / dist(a, b)
        axis = (peer.net, round(dx, 9), round(dy, 9), round(dx * a[1] - dy * a[0], 9))
        gaps[axis].append(hit)
        start = path[int(hit["first"])].a
        lo = dist(start, hit["a"])
        x, y = hit["a"]
        spans[hit["first"]].append(
            (lo, lo + hit["length"], dx * (a[1] - y) > dy * (a[0] - x), hit["gap"])
        )
    return [
        {
            "net": key[0],
            "direction": key[1:3],
            "offset_mm": key[3],
            "tracks": sorted({h["second"] for h in hits}),
            "length_mm": sum(h["length"] for h in hits),
            "minimum_mm": min(h["gap"] for h in hits),
            "maximum_mm": max(h["gap"] for h in hits),
        }
        for key, hits in sorted(gaps.items())
    ], _balance(spans)


def appearance(pairs, anchors, tracks, lands, route, peers, limit):
    headings = [_angle(a, b) for a, b in pairs]
    turns = [_change(a, b) for a, b in pairwise(headings)]
    points = [pairs[0][0], *(b for _, b in pairs)]
    ends = []
    for anchor, seq in zip(anchors, (points, points[::-1])):
        p, q = seq[:2]
        heading = _angle(p, q)
        end = {"heading_deg": heading, "kind": anchor["kind"]}
        if anchor["kind"] in ("pad", "via"):
            land = lands[anchor["lands"][0]]
            angle, offset = _departure(seq, land)
            end.update(visible_deg=angle, offset_mm=offset)
        elif len(anchor["tracks"]) == 1 and anchor["kind"] != "branch":
            t = tracks[anchor["tracks"][0]]
            other = max((t.a, t.b), key=lambda point: dist(point, p))
            end["turn_deg"] = _change(_angle(other, p), heading)
            turns.append(end["turn_deg"])
        ends.append(end)
    parallel, balance = _parallel(pairs, route, peers, limit)
    return {
        "ends": ends,
        "turns_deg": turns,
        "bends": sum(t > _ANGLE for t in turns),
        "parallel": parallel,
        "opposing_gaps": balance,
    }


def _spacing(old, new):
    def key(row):
        return row["net"], row["direction"], row["offset_mm"]

    def spread(row):
        return row["maximum_mm"] - row["minimum_mm"]

    a, b = old["opposing_gaps"], new["opposing_gaps"]
    if a["mean_difference_mm"] is not None:
        if b["length_mm"] + _EPS < a["length_mm"]:
            yield "shorter run between parallel neighbors"
        elif (
            b["mean_difference_mm"] is not None
            and b["mean_difference_mm"] > a["mean_difference_mm"] + _EPS
        ):
            yield "less balanced opposing gaps"
    before = {key(row): row for row in old["parallel"]}
    after = {key(row): row for row in new["parallel"]}
    for k, row in after.items():
        if spread(row) > (spread(before[k]) if k in before else 0) + _EPS:
            yield "less uniform parallel spacing"
    for k, row in before.items():
        if spread(row) <= _EPS and (
            k not in after
            or after[k]["length_mm"] + _EPS < row["length_mm"]
            or abs(row["minimum_mm"] - after[k]["minimum_mm"]) > _EPS
        ):
            yield "existing uniform parallel spacing changed"


def _compare_ends(original, alternative, blocks, tradeoffs):
    for old, new in zip(original, alternative):
        kind = old["kind"]
        changed = _change(old["heading_deg"], new["heading_deg"]) > _ANGLE
        if kind == "branch" and changed:
            blocks.append("branch direction changed")
        if kind not in ("pad", "via"):
            continue
        if old["visible_deg"] is None or new["visible_deg"] is None:
            blocks.append("unresolved land departure")
        elif _change(old["visible_deg"], new["visible_deg"]) > _ANGLE:
            tradeoffs.append(f"{kind} approach changed")
        if kind == "pad" and changed:
            tradeoffs.append("pad departure changed")
        if (
            kind == "pad"
            and old["offset_mm"] is not None
            and new["offset_mm"] is not None
            and new["offset_mm"] > old["offset_mm"] + _EPS
        ):
            tradeoffs.append("pad approach moved off axis")


def compare(result):
    original = result["candidates"][0]
    before = original["appearance"]
    choices = []
    shorter = []
    for row in result["candidates"]:
        after = row["appearance"]
        blocks = list(row["rejections"])
        tradeoffs = []
        if not row["axial_or_45"]:
            blocks.append("off axis")
        if any(turn >= 90 - _ANGLE for turn in after["turns_deg"]):
            blocks.append("sharp turn")
        if not LineString(row["points_mm"]).is_simple:
            blocks.append("self intersection")
        if row["new_contacts"]:
            blocks.append("new same-net contact")
        if row["lost_contacts"]:
            blocks.append("lost same-net contact")
        if "corner inside drill" in row["warnings"]:
            blocks.append("corner inside drill")
        _compare_ends(before["ends"], after["ends"], blocks, tradeoffs)
        if before["parallel"] is not None:
            tradeoffs.extend(_spacing(before, after))
        if "preferred projection avoidance" in row["warnings"]:
            tradeoffs.append("preferred projection avoidance")
        if row["length_mm"] > original["length_mm"] + _EPS:
            tradeoffs.append("longer route")
        row.update(
            blockers=list(dict.fromkeys(blocks)),
            tradeoffs=list(dict.fromkeys(tradeoffs)),
            bends_saved=before["bends"] - after["bends"],
            length_saved_mm=original["length_mm"] - row["length_mm"],
        )
        if not blocks and not tradeoffs and row["bends_saved"] > 0:
            if row["length_saved_mm"] > _EPS:
                shorter.append(row["name"])
            else:
                choices.append(row["name"])
    if not choices and not shorter:
        decision, reason = (
            "retain",
            "no tested replacement saves bends without a blocker or tradeoff",
        )
    elif not choices:
        decision, reason = "review", "shorter path requires length review"
    elif "keepouts" in result["unverified"] or before["parallel"] is None:
        decision, reason = "review", "missing keepouts or parallel range"
    elif any(a["kind"] in ("multiple lands", "open") for a in result["anchors"]):
        decision, reason = "review", "open or ambiguous endpoint"
    else:
        decision, reason = (
            "simplify",
            "fewer bends at equal length with no identified regression",
        )
    result.update(
        decision=decision, reason=reason, alternatives=choices, shorter_paths=shorter
    )
