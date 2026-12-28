import pytest
from coppertoys.profiles.references import fingerprint
from coppertoys.profiles.selectors import map_assignments


def test_preserve_unmapped_and_refuse_replay():
    a = {"name": "supply", "type": "net", "Track": "wide"}
    b = {"name": "VBAT", "type": "net", "Track": "default", "property": None}
    other = {"name": "other", "type": "net", "Track": "default"}
    row = {
        "source": fingerprint(a),
        "target": fingerprint(b),
        "rules": {"Track": {"from": "wide", "to": "supply"}},
    }

    def run(rows, mapping):
        return map_assignments("net", [a], rows, mapping, {"Track": {"supply"}})

    result = run([b, other], [row])
    assert result["rows"] == [b | {"Track": "supply"}, other]
    assert run([b, other], [])["changes"] == []
    with pytest.raises(ValueError):
        run(result["rows"], [row])
    with pytest.raises(ValueError):
        run([b, b], [row])


def test_pair_direction_and_ambiguous_region():
    src = {"pair": ["A", "B"], "Safe Spacing": "wide"}
    dst = {"pair": ["X", "Y"], "Safe Spacing": "normal"}
    rule = {"Safe Spacing": {"from": "wide", "to": "large"}}
    defs = {"Safe Spacing": {"large"}}
    binding = {
        "source": fingerprint(src),
        "target": fingerprint(dst),
        "rules": rule,
        "source_pair": src["pair"],
        "pair": dst["pair"],
    }
    assert (
        map_assignments("net_by_net", [src], [dst], [binding], defs)["rows"][0][
            "Safe Spacing"
        ]
        == "large"
    )
    for key in ("source_pair", "pair"):
        with pytest.raises(ValueError, match="ordered"):
            map_assignments(
                "net_by_net", [src], [dst], [binding | {key: binding[key][::-1]}], defs
            )
    region = {"id": "region", "priority": 3, "Safe Spacing": "wide"}
    other = region | {"id": "different"}
    mapping = {
        "source": fingerprint(region),
        "target": fingerprint(other),
        "rules": rule,
    }
    with pytest.raises(ValueError, match="overlap"):
        map_assignments("region", [region], [region, other], [mapping], defs)
    moved = other | {"priority": 4}
    with pytest.raises(ValueError, match="precedence"):
        map_assignments(
            "region",
            [region],
            [moved],
            [mapping | {"target": fingerprint(moved)}],
            defs,
        )


def test_protected_rows_unknown_fields_and_dangling_definitions():
    src = {"type": "net", "name": "PWR", "id": "a", "Track": "wide", "future": "opaque"}
    dst = src | {"name": "VCC", "id": "b"}
    defs = {"Track": {"new"}, "future": {"modified"}}
    rule = {"Track": {"from": "wide", "to": "new"}}

    def plan(a, b, m=rule):
        mapping = {"source": fingerprint(a), "target": fingerprint(dst), "rules": m}
        return map_assignments("net", [a], b, [mapping], defs)

    for rows in ([], [dst, src | {"id": "b"}], [dst, src | {"name": "VCC"}]):
        with pytest.raises(ValueError):
            plan(src, rows)
    with pytest.raises(ValueError, match="class"):
        plan(src | {"type": "class"}, [dst])
    for invalid in [
        {"future": {"from": "opaque", "to": "modified"}},
        {"Track": {"from": "wide", "to": "missing"}},
    ]:
        with pytest.raises(ValueError, match="definition"):
            plan(src, [dst], invalid)
    assert map_assignments("net", [], [], [], {})["rows"] == []
    rows = [dst] + [
        {"name": str(n), "type": "net", "Track": "other"} for n in range(999)
    ]
    result = plan(src, rows)
    assert len(result["changes"]) == 1 and result["rows"][1:] == rows[1:]
    assert result["rows"][0]["future"] == "opaque" and dst["Track"] == "wide"
