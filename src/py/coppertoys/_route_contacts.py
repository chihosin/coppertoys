"""Bound expected joints and compare contact patches on retained conductors."""

from shapely import Point, get_parts, union_all

from .geometry import _JUNCTION_TOLERANCE, stroke


def _outside(patch, baseline):
    return not patch.is_empty and (
        baseline.is_empty or not baseline.buffer(1e-9).covers(patch)
    )


class ContactBaseline:
    def __init__(self, anchors, tracks, width, others):
        self.others = others
        self.radius = width / 2
        self.original = {}
        self.ends = {}
        self.joints = {}
        neighborhood = []
        for anchor in anchors:
            point = Point(anchor["point_mm"])
            for name in anchor["lands"]:
                self.ends.setdefault(name, []).append(point)
            for uid in anchor["tracks"]:
                radius = (width + tracks[uid].width) / 2 + _JUNCTION_TOLERANCE
                disk = point.buffer(radius, quad_segs=32)
                self.joints.setdefault(uid, []).append(disk)
                t = tracks[uid]
                neighborhood.append(disk.intersection(stroke(t)))
        self.neighborhood = union_all(neighborhood)

    def compare(self, shape, line, *, original):
        """Only a patch covered by an existing endpoint joint may be inherited."""
        patches = {}
        ambiguous = []
        reentry = []
        for f in self.others.intersecting(line, self.radius):
            patch = shape.intersection(f.geometry)
            if patch.is_empty:
                reentry.append(f.name)
                continue
            key = (f.kind, f.name)
            if f.kind == "track" and f.name in self.joints:
                patch = patch.difference(union_all(self.joints[f.name]))
            elif f.kind in ("pad", "via") and f.name in self.ends:
                ends = self.ends[f.name]
                if any(
                    not any(part.covers(p) for p in ends)
                    for g in (patch, line.intersection(f.geometry))
                    for part in get_parts(g)
                ):
                    reentry.append(f.name)
                continue
            if patch.is_empty:
                continue
            if original and (f.kind != "track" or _outside(patch, self.neighborhood)):
                ambiguous.append(f.name)
            patches[key] = patch
        if original:
            self.original = patches
        added, lost, preserved = [], [], []
        areas = []
        for key in sorted(self.original.keys() | patches.keys()):
            old, new = self.original.get(key), patches.get(key)
            name = key[1]
            areas.append(
                {
                    "kind": key[0],
                    "name": name,
                    "original_mm2": old.area if old is not None else 0,
                    "candidate_mm2": new.area if new is not None else 0,
                }
            )
            if old is None:
                added.append(name)
                continue
            if new is None:
                lost.append(name)
                continue
            if _outside(new, old):
                added.append(name)
            if _outside(old, new):
                lost.append(name)
            if name not in added and name not in lost:
                preserved.append(name)
        return {
            "contact_patches": areas,
            "new_contacts": added + reentry,
            "lost_contacts": lost,
            "preserved_contacts": preserved,
        }, ambiguous + reentry if original else []
