"""Build an offline review from the saved board and inspect its exact scope."""

import json
from pathlib import Path
from runpy import run_path

import pytest

pytest.importorskip("shapely")
import test_inspection_copper
from coppertoys.eprj3 import inventory
from coppertoys.review_inputs import prepare_review
from test_circuit_requirements import circuit, stack, track

junctions = test_inspection_copper.junctions
repour = test_inspection_copper.repour


def source(tmp_path):
    manifest = circuit(tmp_path / "demo", stack())
    board = manifest.parent / "board.epcb2"
    path = "".join(
        track(uid, "P", x, y, u, v)
        for uid, x, y, u, v in (
            ("left", 0, 0, 20, 0),
            ("one", 50, 0, 20, 0),
            ("two", 50, 0, 55, 5),
            ("three", 95, 5, 55, 5),
            ("right", 95, 5, 100, 0),
        )
    )
    board.write_bytes(
        board.read_bytes().replace(
            track("track-P", "P", 0, 0, 100, 0).encode(), path.encode()
        )
    )
    return {
        "demo": {
            "manifest": str(manifest),
            "windows": [
                {
                    "primitive_ids": ["one", "two", "three"],
                    "spacing": [0.1, 0.1, 0.12],
                    "constraints": "Same layer and width",
                }
            ],
        }
    }


def test_preparation_keeps_raw_orientation_and_context_separate(tmp_path):
    inputs = source(tmp_path)
    original = inventory(tmp_path / "demo")
    packet = prepare_review(inputs)
    (row,) = packet["cases"]
    assert [s["id"] for s in row["context"]] == ["left", "one", "two", "three", "right"]
    assert [s["id"] for s in row["lines"]] == ["one", "two", "three"]
    assert row["lines"][0]["a"] == pytest.approx([0.508, 0.0])
    assert row["lines"][-1]["b"] == pytest.approx([2.413, -0.127])
    assert packet["boards"]["demo"]["check"] is None
    assert "advice" not in json.dumps(packet)
    assert prepare_review(inputs) == packet
    inputs["demo"]["windows"][0]["constraints"] = "Changed scope"
    assert prepare_review(inputs)["batch"] != packet["batch"]
    assert inventory(tmp_path / "demo") == original


@pytest.mark.parametrize(
    "update",
    [
        {"primitive_ids": ["one", "three"]},
        {"primitive_ids": ["one", "track-N"]},
        {"primitive_ids": ["missing"]},
        {"advice": "compare_constraints"},
    ],
)
def test_neutral_window_rejects_noncontiguous_foreign_or_labeled_lines(
    tmp_path, update
):
    inputs = source(tmp_path)
    inputs["demo"]["windows"][0].update(update)
    with pytest.raises(ValueError):
        prepare_review(inputs)


def test_example_keeps_review_outside_source_and_never_overwrites(tmp_path):
    inputs = source(tmp_path)
    config = tmp_path / "config.json"
    config.write_text(json.dumps(inputs))
    prepare = run_path(
        str(Path(__file__).parents[1] / "examples/independent_review.py")
    )["prepare"]
    with pytest.raises(ValueError):
        prepare(config, tmp_path / "demo" / "out")
    out = tmp_path / "review"
    result = prepare(config, out)
    assert result["cases"] == 1
    assert result["batch"] in (out / "review.html").read_text()
    assert json.loads((out / "packet.json").read_text()) == prepare_review(inputs)
    with pytest.raises(FileExistsError):
        prepare(config, out)


@pytest.fixture
def checked_source(junctions, repour):
    manifest, check, _ = junctions
    repour(-19)
    window = {"primitive_ids": ["jog-0", "jog-1", "jog-2"], "spacing": [0.1] * 3}
    return {"manifest": manifest, "windows": [window], "check": check}


def test_attaching_a_check_keeps_fixed_copper_separate_from_pours(checked_source):
    board = prepare_review({"demo": checked_source})["boards"]["demo"]
    kinds = {f[3]: f[0] for f in board["features"]}
    assert kinds["coat"] == "zone"
    assert kinds["ground"] == "fixed"


@pytest.mark.parametrize("changed", ["project", "check"])
def test_first_source_changed_while_preparing_later_windows(
    tmp_path, checked_source, repour, changed
):
    manifest = checked_source["manifest"]
    second = source(tmp_path)["demo"]

    def later_windows():
        if changed == "project":
            (manifest.parent / "revision.txt").write_text("changed")
        else:
            repour(-20)
        yield from second["windows"]

    inputs = {"first": checked_source, "later": dict(second, windows=later_windows())}
    with pytest.raises(ValueError, match="Changed review evidence"):
        prepare_review(inputs)
