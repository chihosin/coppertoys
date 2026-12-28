import pytest
from coppertoys import Project
from coppertoys.profiles.redraw import _simulate
from coppertoys.schematic import Schematic
from test_schematic import FIRST, fixture


def test_noop_and_shared_occurrences(tmp_path):
    sch = Schematic(Project.read(fixture(tmp_path)))
    assert not _simulate(sch, [])[1]
    group = {
        "name": "regulator",
        "moves": [{"instance": FIRST, "kind": "COMPONENT", "id": "r", "set": {"x": 2}}],
    }
    with pytest.raises(ValueError, match="shared"):
        _simulate(sch, [group])


def test_breaking_cross_sheet_link_or_collapsing_segment_stops_group(tmp_path):
    project = Project.read(fixture(tmp_path))
    schematic = Schematic(project)

    def review(**delta):
        line = {
            "instance": "sch_$root",
            "kind": "LINE",
            "id": "left-line",
            "set": delta,
        }
        return _simulate(schematic, [{"name": "supply", "moves": [line]}])

    proposed, moves = review(endX=15)
    assert moves[0]["before"] == {"endX": 10}
    assert proposed is not schematic
    with pytest.raises(ValueError, match="same-point"):
        review(endX=0)
    with pytest.raises(ValueError, match="Changed connections"):
        review(startX=5)
    with pytest.raises(ValueError, match="unauthorized"):
        review(lineGroup="right")
    assert Project.read(project.manifest).digest == project.digest


def test_batch_is_atomic_and_repeating_a_pose_skips_it(tmp_path):
    schematic = Schematic(Project.read(fixture(tmp_path)))
    first = {
        "instance": "sch_$root",
        "kind": "LINE",
        "id": "left-line",
        "set": {"endX": 15},
    }
    second = first | {"id": "right-line", "set": {"endX": 120}}
    group = {"name": "across columns", "moves": [first, second]}
    initial = schematic.graph()
    proposed, moves = _simulate(schematic, [group])
    assert len(moves) == 2 and not _simulate(proposed, [group])[1]
    for bad in (
        first,
        second | {"set": {"startX": 50}},
        second | {"set": {"startY": False}},
        second | {"renumber": True},
    ):
        with pytest.raises(ValueError):
            _simulate(schematic, [{"name": "partial", "moves": [first, bad]}])
        assert schematic.graph() == initial
    with pytest.raises(ValueError, match="distinct"):
        _simulate(schematic, [group, group])
    assert schematic.graph() == initial


def test_locked_wire_parent_and_broken_terminal(tmp_path):
    path = fixture(tmp_path)
    schematic = Schematic(Project.read(path))
    move = {
        "instance": "sch_$root",
        "kind": "LINE",
        "id": "left-line",
        "set": {"startX": 5},
    }
    group = {"name": "supply", "moves": [move]}
    with pytest.raises(ValueError, match="Changed connections") as info:
        _simulate(schematic, [group])
    assert "before" in str(info.value) and "after" in str(info.value)
    row = next(
        r
        for r in schematic.pages["sch_$root"].document.of("WIRE")
        if r.key[2] == "left"
    )
    row.body["locked"] = True
    with pytest.raises(ValueError, match="unlocked wire"):
        _simulate(schematic, [group])
