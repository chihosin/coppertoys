import pytest
from coppertoys import Project
from coppertoys.profiles import check_sheets
from coppertoys.profiles.sheet_edit import review_sheet_edit
from test_profile_sheets import style_fixture


def test_record_selection_and_locked_ambiguity(tmp_path):
    md, target, roles, sha = style_fixture(tmp_path)
    pages = check_sheets(md, target, roles=roles)["pages"]
    page = next(p for p in pages if p["document"] == "root")

    def review(identifier, instance=page["instance"]):
        return review_sheet_edit(
            md, target, roles=roles, selection=[(instance, identifier)]
        )

    for i in ("2", "3"):
        with pytest.raises(ValueError, match="locked"):
            review(i)
    with pytest.raises(ValueError, match="Unmatched"):
        review("1", "different")
    first = review("1")
    assert not first["eligible"]
    assert first["edits"][0]["after"] == {
        "fontSize": 9,
        "fontWeight": False,
        "color": "#123456",
    }
    md.write_text(md.read_text() + "\n<!-- revision -->")
    assert review("1")["review_id"] != first["review_id"]
    assert Project.read(target).digest == sha


def sheet_case(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from coppertoys.profiles import sheet_edit
    from test_profile_equivalence import pair

    md, path, roles, _ = style_fixture(tmp_path)
    for name in ("instances.eins", "board.epcb2"):
        f = path.parent / name
        left, right = f.read_bytes().rsplit(b'"R1"', 1)
        f.write_bytes(left + b'"R2"' + right)
    (tmp_path / "evidence").mkdir()
    _, _, before, after = pair(tmp_path / "evidence")
    checks = []

    def inspect(client, target, *, expected_digest):
        assert target != path and Project.read(target).digest == expected_digest
        proof = [before, after][len(checks)]
        checks.append(target)
        return dict(
            proof,
            drc={
                "groups": [{"count": 0}],
                "state": "passed",
                "failedItems": 0,
                "totalCount": 0,
                "violations": [],
            },
        )

    client = SimpleNamespace(_desktop=SimpleNamespace(version="4.1.test"))
    client.task = lambda: nullcontext(client)
    monkeypatch.setattr(sheet_edit, "examine", inspect)
    monkeypatch.setattr(sheet_edit, "validate_sources", lambda *_: {})

    def trial(src=path, chosen=(("sch_$root", "1"),), **kw):
        return sheet_edit._sheet_trial(
            client, md, src, roles=roles, selection=chosen, **kw
        )

    return trial, path, after, checks


def test_selected_styles_are_idempotent_and_partial(tmp_path, monkeypatch):
    trial, path, _, checks = sheet_case(tmp_path, monkeypatch)
    initial = Project.read(path)
    plan = trial()
    assert plan["unselected"] > 0
    result = trial(destination=tmp_path / "candidate", approved=plan["review_id"])
    assert result["status"] == "incomplete"
    assert result["receipt"]["comparison"]["status"] == "equivalent"
    assert result["receipt"]["pages_written"] == ["root.esch2"]
    assert Project.read(path).digest == initial.digest
    saved = Project.read(result["manifest"])
    assert saved.files["board.epcb2"] == initial.files["board.epcb2"]
    repeated = trial(saved.manifest)
    assert repeated["edits"] == []
    output = tmp_path / "no-op"
    assert (
        trial(saved.manifest, destination=output, approved=repeated["review_id"])[
            "status"
        ]
        == "unchanged"
    )
    assert not output.exists() and len(checks) == 2


@pytest.mark.parametrize(
    "fault",
    [
        "alias",
        "unconfirmed",
        "interrupt",
        "raced",
        "replay",
        "drift",
        "clipped",
        "duplicate",
    ],
)
def test_failed_style_never_publishes(tmp_path, monkeypatch, fault):
    from coppertoys.profiles import sheet_edit

    trial, path, after, checks = sheet_case(tmp_path, monkeypatch)
    plan = trial()
    output = tmp_path / "output"
    options = {}
    if fault == "alias":
        after["sheets"]["root"]["netlist"]["components"]["A"]["pinInfoMap"]["1"][
            "net"
        ] = "renamed"
    elif fault in ("unconfirmed", "interrupt", "raced"):

        def reject(_, project):
            if fault == "raced":
                output.mkdir()
                (output / "peer").touch()
                return {}
            if fault == "interrupt":
                raise KeyboardInterrupt()
            raise ValueError("Unconfirmed source validation")

        monkeypatch.setattr(sheet_edit, "validate_sources", reject)
    elif fault == "replay":
        options["chosen"] = [("sch_$root", "0")]
    elif fault == "drift":
        (path.parent / "late").touch()
    elif fault == "clipped":
        f = path.parent / "root.esch2"
        f.write_bytes(f.read_bytes().replace(b'"x":140,', b'"x":9999,'))
        with pytest.raises(ValueError, match="locked"):
            trial()
    else:
        options["chosen"] = [("sch_$root", "1")] * 2
    sha = Project.read(path).digest
    with pytest.raises(KeyboardInterrupt if fault == "interrupt" else ValueError):
        trial(destination=output, approved=plan["review_id"], **options)
    assert Project.read(path).digest == sha
    if fault == "raced":
        assert [p.name for p in output.iterdir()] == ["peer"]
    else:
        assert not output.exists()
    if fault in ("replay", "drift", "clipped", "duplicate"):
        assert not checks


@pytest.mark.parametrize("axis,y", [("up", -230), ("down", 230)])
def test_divider_through_selected_text_blocks_review(tmp_path, axis, y):
    from test_schematic import line

    md, path, roles, _ = style_fixture(tmp_path)
    f = path.parent / "root.esch2"
    _, head, tail = f.read_bytes().split(b'{"type":"DOCHEAD"', 2)
    poly = line(
        "POLY",
        "divider",
        points=[{"x": 110, "y": y}, {"x": 220, "y": y}],
        strokeWidth=1.2,
        yAxisDirection=axis,
    )
    f.write_bytes(
        b'{"type":"DOCHEAD"' + head + poly.encode() + b'{"type":"DOCHEAD"' + tail
    )
    page = next(
        p
        for p in check_sheets(md, path, roles=roles)["pages"]
        if p["document"] == "root"
    )
    label = next(item for item in page["items"] if item["source"]["id"] == "1")
    assert "possible graphic overlap" in label["risks"]
    with pytest.raises(ValueError, match="locked"):
        review_sheet_edit(md, path, roles=roles, selection=[(page["instance"], "1")])
