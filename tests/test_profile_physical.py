from coppertoys.profiles.physical import physical_blockers
from test_pcb import board as make_board
from test_profile_board import sample


def test_observation_is_never_a_physical_configuration(tmp_path):
    source = make_board(tmp_path / "board")
    target = sample(source)
    reasons = physical_blockers({"stackup": target.value("stackup")}, target)
    assert any("empty" in s for s in reasons)
    assert any("Observed" in s for s in reasons)


def test_no_guess_for_materials_spans_or_configuration(tmp_path):
    target = sample(make_board(tmp_path / "board"))
    stack = target.value("stackup")
    target.scopes["physical"] = {
        "status": "ok",
        "value": {"layerCount": 2, "list": [{"material": "unknown"}]},
    }
    reasons = physical_blockers({"stackup": stack, "physical": stack}, target)
    assert any("Missing overwrite" in reason for reason in reasons)
    assert any("physical layer count" in reason for reason in reasons)
    assert any("Material" in reason and "via spans" in reason for reason in reasons)


def test_incompatible_or_ambiguous_stack(tmp_path):
    from copy import deepcopy

    import pytest
    from coppertoys.stackup import Stackup

    target = sample(make_board(tmp_path / "board"))
    stack = deepcopy(target.value("stackup"))
    top, sep, bottom = stack["layers"]
    four = {
        "unit": "mil",
        "layers": [
            top,
            sep,
            dict(top, layerId=15, layerType="PLANE", zIndex=2),
            dict(sep, layerId=362, zIndex=3),
            dict(top, layerId=16, layerType="SIGNAL", zIndex=4),
            dict(sep, layerId=363, zIndex=5),
            dict(bottom, zIndex=6),
        ],
    }
    assert "Incompatible layer mapping" in physical_blockers({"stackup": four}, target)
    target.scopes["stackup"]["value"] = deepcopy(four)
    four["layers"][2]["layerType"] = "SIGNAL"
    four["layers"][4]["layerType"] = "PLANE"
    assert "Incompatible layer mapping" in physical_blockers({"stackup": four}, target)
    with pytest.raises(ValueError, match="span"):
        Stackup.read(None, four).span(16, 15)
    four["layers"][4]["layerId"] = 15
    with pytest.raises(ValueError, match="order"):
        physical_blockers({"stackup": four}, target)
    del sep["thickness"]
    with pytest.raises(ValueError, match="thickness"):
        physical_blockers({"stackup": stack}, target)


def test_copper_tolerance_uses_mil(tmp_path):
    from copy import deepcopy

    target = sample(make_board(tmp_path / "board"))
    stack = deepcopy(target.value("stackup"))
    for increment, changed in [(0.000499, False), (0.0005, False), (0.000501, True)]:
        stack["layers"][0]["thickness"] = 1.4 + increment
        assert (
            "Copper thickness change" in physical_blockers({"stackup": stack}, target)
        ) is changed
