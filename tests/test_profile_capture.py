import pytest
from coppertoys import EasyEDAError, Project
from coppertoys.profiles.capture import isolated_copy
from test_pcb import board as make_board


def test_copy_detects_new_file_and_preserves_source(tmp_path):
    source = make_board(tmp_path / "board")
    project = source
    with (
        pytest.raises(ValueError, match="migration"),
        isolated_copy(project, tmp_path) as (copy, verify),
    ):
        (copy.parent / "migration").write_text("drift")
        verify()
    assert Project.read(project.manifest).digest == project.digest
    assert not copy.parent.exists()
    with pytest.raises(ValueError), isolated_copy(project, project.manifest.parent):
        pytest.fail()


def test_copy_verification_preserves_first_desktop_failure(tmp_path):
    project = make_board(tmp_path / "board")
    primary = EasyEDAError("BRIDGE_NOT_READY", "failed startup")
    primary.diagnostics = {"stage": "open", "cleanup": "no_owned_session"}
    with (
        pytest.raises(EasyEDAError) as caught,
        isolated_copy(project, tmp_path) as (copy, _),
    ):
        (copy.parent / "migration").write_text("drift")
        raise primary
    assert caught.value is primary
    assert primary.desktop_context == {"stage": "open", "cleanup": "failed"}
    assert "migration" in primary.__notes__[0]
    assert not copy.parent.exists()
    assert Project.read(project.manifest).digest == project.digest
