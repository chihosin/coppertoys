import pytest
from coppertoys import Project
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
