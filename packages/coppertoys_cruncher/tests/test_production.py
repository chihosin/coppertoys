"""A rejected review must leave no partially published package."""

import csv
import json
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import BadZipFile, ZipFile

import coppertoys as sdk
import pytest
from coppertoys import delivery
from coppertoys.native import seal, verified
from coppertoys_cruncher import assembly, production
from coppertoys_cruncher._cli import main
from test_cli import run


def test_bad_artwork_never_publishes(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    path = root / "a.eprj3"
    films = tmp_path / "films"
    films.mkdir()
    for name in ("gerber.zip", "bom.csv", "placements.csv"):
        (films / name).write_bytes(b"fixture")
    (films / "receipt.json").write_text(
        json.dumps(seal({"schema": "native-films/2", "files": {}}))
    )
    check = tmp_path / "proof"
    check.write_bytes(b"fixture")
    args = SimpleNamespace(
        path=path,
        against=check,
        films=films,
        out=tmp_path / "out",
        plan=check,
        variant="pilot",
        verify=False,
        allow_four_layer=False,
        silk_font=None,
        minimum_silk_iou=None,
    )
    monkeypatch.setattr(
        sdk.Project, "read", lambda path: SimpleNamespace(manifest=path)
    )

    def reject(*args):
        raise ValueError("Invalid copper readback, failed inside_drill")

    monkeypatch.setattr(production, "_package_files", reject)
    with pytest.raises(ValueError, match="inside_drill"):
        production.package(args)
    assert not args.out.exists()


def _capture(films, members):
    with ZipFile(films / "gerber.zip", "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
        archive.writestr("preview.txt", b"omit")
    for name in ("bom.csv", "placements.csv"):
        (films / name).write_bytes(b"native")
    hashes = {
        name: sha256((films / name).read_bytes()).hexdigest()
        for name in ("gerber.zip", "bom.csv", "placements.csv")
    }
    (films / "receipt.json").write_text(
        json.dumps(seal({"schema": "native-films/2", "files": hashes}))
    )


@pytest.fixture
def job(fab_board, tmp_path, monkeypatch, capsys):
    """Use the SDK assembly reader and substitute only the strict CAM result."""
    check = tmp_path / "check.json"
    check.write_text(
        json.dumps(seal({"schema": "native-check/2", "summary": {"erc_by_page": {}}}))
    )
    films = tmp_path / "films"
    films.mkdir()
    members = {"Gerber_TopLayer.GTL": b"top\r\n", "Gerber_BottomLayer.GBL": b"bottom"}
    _capture(films, members)
    plan = tmp_path / "plan.json"
    plan.write_text('{"name":"pilot", "parts":{"J1":{"fit":"manual"}}}\n')
    font = tmp_path / "face.ttf"
    font.write_bytes(b"test font")
    out = tmp_path / "out"
    row = {"Designator": "J1", "SMD": "No", "Mid X": "4.826mm", "Mid Y": "-4.826mm"}
    result = {
        "assembly": {"placements": [row], "missing_supplier": ["J1"]},
        "drills": {"plated": {"count": 1}},
    }
    review = Mock(return_value=(result, members))
    monkeypatch.setattr(delivery, "checked_artwork", review)

    def run(*options, status=0, target=out):
        args = [
            "export",
            "--path",
            fab_board,
            "--against",
            check,
            "--films",
            films,
            "--plan",
            plan,
            "--variant",
            "pilot",
            "-o",
            target,
            *options,
        ]
        code = main(list(map(str, args)))
        output = capsys.readouterr()
        assert not output.err
        assert code == status, output.out
        return json.loads(output.out)

    return SimpleNamespace(
        run=run,
        out=out,
        plan=plan,
        films=films,
        font=font,
        review=review,
        members=members,
        silk=("--silk-font", font, "--minimum-silk-iou", "0.81"),
    )


@pytest.mark.parametrize("verify", [False, True])
def test_installed_four_layer_exit_without_reading_inputs(command, tmp_path, verify):
    out = tmp_path / "package"
    if verify:
        out.mkdir()
        (out / "manifest.json").write_bytes(b"original")
    ctc = command.with_name("ctc")
    assert b"disabled" in run(ctc, "export", "--help")
    args = ["export", "--allow-four-layer", "--variant", "pilot", "--out", out]
    for key in ("path", "films", "plan", "against"):
        args.extend(["--" + key, tmp_path / key])
    if verify:
        args.append("--verify")
    for silk in ([], ["--silk-font", tmp_path / "font", "--minimum-silk-iou", "1"]):
        error = json.loads(run(ctc, *args, *silk, status=1))["error"]
        assert error["code"] == "INVALID_PROJECT"
        assert "disabled pending independent qualification" in error["message"]
    if verify:
        assert {p.name: p.read_bytes() for p in out.iterdir()} == {
            "manifest.json": b"original"
        }
    else:
        assert not out.exists()


def _four_layer(job, monkeypatch):
    monkeypatch.setattr(production, "_FOUR_LAYER_QUALIFIED", True)
    job.members.update(
        {"Gerber_InnerLayer1.G1": b"one\r\n", "Gerber_InnerLayer2.G2": b"two\n"}
    )
    _capture(job.films, job.members)
    return ("--allow-four-layer", *job.silk)


@pytest.mark.parametrize("four", [False, True])
def test_export_then_verify_same_bytes(job, monkeypatch, four):
    options = _four_layer(job, monkeypatch) if four else ()
    report = job.run(*options)
    assert job.review.call_count == 1
    assert job.run(*options, "--verify") == report
    assert job.review.call_count == 2
    for call in job.review.call_args_list:
        assert call.kwargs.get("allow_four_layer", False) is four
        assert call.kwargs.get("minimum_silk_iou") == (0.81 if four else None)
        assert (call.kwargs.get("silk_font") is not None) is four
    assert (
        verified(
            json.loads((job.out / "manifest.json").read_bytes()),
            "easyeda.production.v1",
        )
        == report
    )
    assert report["members"] == sorted(job.members)
    assert report["manual"] == ["J1"] and report["drills"]["plated"]["count"] == 1
    assert set(report["files"]) == {
        "variant.json",
        "gerber.zip",
        "placements.csv",
        "bom.csv",
    }
    for name, digest in report["files"].items():
        assert sha256((job.out / name).read_bytes()).hexdigest() == digest
    assert (job.out / "variant.json").read_bytes() == job.plan.read_bytes()
    assert (
        list(csv.DictReader((job.out / "placements.csv").read_text().splitlines()))
        == []
    )
    assert [
        r["Designator"]
        for r in csv.DictReader((job.out / "bom.csv").read_text().splitlines())
    ] == ["J1"]
    with ZipFile(job.out / "gerber.zip") as archive:
        assert archive.namelist() == sorted(job.members)
        assert {n: archive.read(n) for n in archive.namelist()} == job.members


@pytest.mark.parametrize("verify", [False, True])
def test_incomplete_font_or_changed_variant_stops_before_review(job, verify):
    flags = ("--verify",) if verify else ()
    for options in (job.silk[:2], job.silk[2:], ("--variant", "other")):
        failure = job.run(*flags, *options, status=1)
        assert failure["error"]["code"] == "INVALID_PROJECT"
    job.review.assert_not_called()
    assert not job.out.exists()


@pytest.mark.parametrize("source", ["font", "plan", "films"])
def test_changed_input_cannot_publish(job, source):
    def change(project, check, films, **options):
        target = job.films / "gerber.zip" if source == "films" else getattr(job, source)
        target.write_bytes(b"changed")
        assert options["silk_font"].read_bytes() == b"test font"
        assert (films / "gerber.zip").read_bytes() != b"changed"
        return job.review.return_value

    job.review.side_effect = change
    failure = job.run(*job.silk, status=1)
    assert "changed during review" in failure["error"]["message"]
    assert not job.out.exists()


@pytest.mark.parametrize(
    "error",
    [
        BadZipFile(),
        delivery.ArtworkConflict({"top": {"stencil_unexpected": ["J1.1"]}}),
        delivery.ArtworkConflict({"silk": {"unsupported": ["ambiguous"]}}),
        ModuleNotFoundError(name="fontTools"),
    ],
)
def test_refused_artwork_leaves_existing_package_intact(job, error):
    job.run()
    expected = {p.name: p.read_bytes() for p in job.out.iterdir()}
    job.review.side_effect = error
    new = job.out.with_name("new")
    failure = job.run(*job.silk, target=new, status=1)
    assert failure["error"]["code"] == (
        "MISSING_EXTRA" if isinstance(error, ModuleNotFoundError) else "INVALID_PROJECT"
    )
    assert not new.exists()
    job.run(*job.silk, "--verify", status=1)
    assert {p.name: p.read_bytes() for p in job.out.iterdir()} == expected


@pytest.mark.parametrize("duplicate", [False, True])
def test_verify_rejects_changed_inner_member_or_duplicate(job, monkeypatch, duplicate):
    flags = _four_layer(job, monkeypatch)
    name = "Gerber_InnerLayer1.G1"
    job.run(*flags)
    package = job.out / "gerber.zip"
    if duplicate:
        with (
            ZipFile(package, "a") as archive,
            pytest.warns(UserWarning, match="Duplicate"),
        ):
            archive.writestr(name, job.members[name])
    else:
        with ZipFile(package) as archive:
            entries = archive.infolist()
        with ZipFile(package, "w") as archive:
            for item in entries:
                archive.writestr(
                    item,
                    b"bad\r\n" if item.filename == name else job.members[item.filename],
                )
    before = package.read_bytes()
    job.run(*flags, "--verify", status=1)
    job.run(*flags, status=1)
    assert package.read_bytes() == before


def test_missing_font_or_film_stops_before_review(job):
    job.font.unlink()
    assert job.run(*job.silk, status=1)["error"]["code"] == "FILESYSTEM_ERROR"
    (job.films / "gerber.zip").unlink()
    assert job.run(status=1)["error"]["code"] == "FILESYSTEM_ERROR"
    job.review.assert_not_called()
    assert not job.out.exists()


def test_unsafe_directory_and_interrupted_export(job, fab_board, monkeypatch):
    job.run(target=fab_board.parent / "output", status=1)
    job.review.assert_not_called()
    before = set(job.out.parent.iterdir())

    def interrupt(stage, destination):
        assert (stage / "manifest.json").is_file()
        raise InterruptedError()

    monkeypatch.setattr(assembly, "publish_directory", interrupt)
    assert job.run(status=1)["error"]["code"] == "FILESYSTEM_ERROR"
    assert set(job.out.parent.iterdir()) == before
