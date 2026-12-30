"""Bound synthetic exports with independently drawn physical silk films."""

import hashlib
import json
from zipfile import ZipFile

import pytest
from coppertoys import Project, delivery, native
from sdk_parity.typeface import test_typeface

pytest.importorskip("shapely")
pytest.importorskip("gerbonara")
from coppertoys.inspection import inspect_legend

face = test_typeface.face
_LABEL = {"layer": 4, "text": "F"}


def string(key="label", **changes):
    row = {
        "layerId": 4,
        "text": "F",
        "origin": "CENTER_MIDDLE",
        "fontFamily": "Example Bold",
        "fontSize": 100,
        "x": 500,
        "y": 500,
        "mirror": True,
        "angle": 0,
    }
    return {"type": "STRING", "id": key}, {**row, **changes}


def bundle(tmp_path, rows, *, top=None, bottom=None, native_rows=None):
    root = tmp_path / "job"
    (root / "pcb").mkdir(parents=True)
    manifest = root / "demo.eprj3"
    profile = {
        "boards": {"b": {"uuid": "b", "title": "Board"}},
        "pcbs": {"p": {"uuid": "p", "board": "b"}},
    }
    manifest.write_text(json.dumps({"profile": profile}))
    head = ({"type": "DOCHEAD"}, {"uuid": "p", "docType": "PCB"})
    docs = {"p": [head, *rows]}
    (root / "pcb" / "demo.epcb2").write_text(native.encode_documents(docs))
    project = Project.read(manifest)
    target = {"board": "Board", "pcb": "p", "project": "demo"}
    check = tmp_path / "check.json"
    proof = native.seal(
        {
            "schema": "native-check/2",
            "files": project.files,
            "summary": {"status": "passed"},
            "report": {
                **target,
                "source": native.encode_documents(
                    docs if native_rows is None else {"p": [head, *native_rows]}
                ),
                "sheets": {},
                "project_sha256": project.digest,
                "design_sha256": native.design_digest(docs),
            },
        }
    )
    check.write_text(json.dumps(proof))
    films = tmp_path / "films"
    films.mkdir()
    with ZipFile(films / "gerber.zip", "w") as z:
        for side, ext, regions in (("Top", "GTO", top), ("Bottom", "GBO", bottom)):
            if regions is not None:
                name = f"{side}SilkscreenLayer"
                data = f"G04 Layer: {name}*\n%FSLAX45Y45*%\n%MOMM*%\n{regions}M02*"
                z.writestr(f"Gerber_{name}.{ext}", data)
    for name in ("placements.csv", "bom.csv"):
        (films / name).write_text("")
    receipt = native.seal(
        {
            "schema": "native-films/2",
            "files": {
                f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                for f in films.iterdir()
            },
            "target": target,
            "check_sha256": proof["sha256"],
            "project_sha256": project.digest,
        }
    )
    (films / "receipt.json").write_text(json.dumps(receipt))
    return manifest, check, films


def region(points, *, x=500, y=500, sign=-1, dx=300, dy=500, rotated=False):
    def plot(point):
        u, v = point
        a, b = u - dx, v - dy
        if rotated:
            a, b = -b, a
        return (
            f"X{round(2540 * x + 254 * sign * a):09d}Y{round(2540 * y + 254 * b):09d}"
        )

    start, *rest = map(plot, [*points, points[0]])
    return "G36*\n" + start + "D02*\n" + "".join(p + "D01*\n" for p in rest) + "G37*\n"


def asymmetric(**kwargs):
    return region(
        [(50, 100), (50, 800), (550, 800), (550, 700), (150, 700), (150, 100)], **kwargs
    )


@pytest.mark.parametrize(
    "horizontal,dx", [("LEFT", 0), ("CENTER", 300), ("RIGHT", 600)]
)
@pytest.mark.parametrize("vertical,dy", [("TOP", 1000), ("MIDDLE", 500), ("BOTTOM", 0)])
def test_physical_faces_at_all_saved_anchors(
    tmp_path, face, horizontal, dx, vertical, dy
):
    origin = f"{horizontal}_{vertical}"
    rows = [
        string("a", layerId=3, angle=90, origin=origin),
        string("b", angle=90, origin=origin),
    ]
    inputs = bundle(
        tmp_path,
        rows,
        top=asymmetric(sign=1, dx=dx, dy=dy, rotated=True),
        bottom=asymmetric(dx=dx, dy=dy, rotated=True),
    )
    result = inspect_legend(
        *inputs,
        labels=[{"layer": 3, "text": "F"}, _LABEL],
        silk_font=face,
        minimum_silk_iou=0.99,
    )
    assert result["status"] == "measured", result["failed"]
    assert result["inventory"]["missing"] == []
    evidence = result["evidence"]
    assert (evidence["board"], evidence["pcb"]) == ("b", "p")
    assert evidence["project_sha256"] == Project.read(inputs[0]).digest
    assert evidence["check_sha256"] == json.loads(inputs[1].read_bytes())["sha256"]
    assert (
        evidence["films_sha256"]
        == json.loads((inputs[2] / "receipt.json").read_bytes())["sha256"]
    )
    assert evidence["silk_font_sha256"] == hashlib.sha256(face.read_bytes()).hexdigest()
    glyphs = [r for r in result["evaluated"] if r["check"] == "glyph"]
    assert [(r["side"], r["id"]) for r in glyphs] == [("top", "a"), ("bottom", "b")]
    assert all(r["origin"] == origin and r["iou"] == pytest.approx(1) for r in glyphs)
    assert [
        r["direction"] for r in result["evaluated"] if r["check"] == "direction"
    ] == ["readable"] * 2


def test_reflection_and_clipping_are_distinct_and_multiplicity_is_independent(
    tmp_path, face
):
    rows = [string(), string("clip", x=900), string("good", x=1300, mirror=False)]
    clipped = region([(50, 100), (50, 800), (150, 800), (150, 100)], x=900)
    inputs = bundle(
        tmp_path, rows, bottom=asymmetric(sign=1) + clipped + asymmetric(x=1300)
    )
    result = inspect_legend(
        *inputs, labels=[_LABEL] * 4, silk_font=face, minimum_silk_iou=0.99
    )
    assert result["status"] == "failed"
    assert result["inventory"]["missing"] == [_LABEL]
    directions = {
        r["id"]: r["direction"]
        for r in result["evaluated"]
        if r["check"] == "direction"
    }
    assert directions == {
        "label": "likely_reflected",
        "clip": "unverified",
        "good": "readable",
    }
    assert {r["id"] for r in result["failed"] if r["check"] == "glyph"} == {
        "label",
        "clip",
    }
    mismatch = next(
        r for r in result["failed"] if r["check"] == "glyph" and r["id"] == "label"
    )
    assert mismatch["bounds"] == pytest.approx((12.065, -13.462, 13.335, -11.684))


def symmetric(**kwargs):
    outer = [
        (0, 100),
        *((30 * i, 900 + 10 * i - 0.5 * i * i) for i in range(21)),
        (600, 100),
    ]
    hole = [(200, 400), (400, 400), (400, 600), (200, 600)]
    return region(outer, **kwargs) + "%LPC*%\n" + region(hole, **kwargs)


def test_symmetric_glyph_has_no_direction_even_with_offset_anchor(tmp_path, face):
    ink = symmetric(dx=0)
    inputs = bundle(tmp_path, [string(text="O", origin="LEFT_MIDDLE")], bottom=ink)
    result = inspect_legend(
        *inputs,
        labels=[{"text": "O", "layer": 4}],
        silk_font=face,
        minimum_silk_iou=0.99,
    )
    assert result["status"] == "incomplete"
    (direction,) = result["unresolved"]
    assert direction["direction"] == "unverified"
    assert direction["symmetry_iou"] == pytest.approx(1)
    assert direction["reflected"]["iou"] == 0


def test_unverified_objects_leave_matching_text_visible(tmp_path, face):
    rows = [
        string(),
        string("font", fontFamily="Unknown"),
        string("style", italic=True),
        string("glyph", text="Z"),
        ({"type": "IMAGE", "id": "image"}, {"layerId": 3}),
    ]
    inputs = bundle(tmp_path, rows, bottom=asymmetric())
    result = inspect_legend(*inputs, silk_font=face, minimum_silk_iou=0.9)
    assert result["status"] == "incomplete"
    assert {r["id"] for r in result["unresolved"] if r["check"] == "glyph"} == {
        "font",
        "style",
        "glyph",
        "image",
    }
    assert any(r["check"] == "inventory" for r in result["unresolved"])
    assert any(r.get("direction") == "readable" for r in result["evaluated"])


@pytest.mark.parametrize("film", [None, ""])
def test_missing_or_empty_ink(tmp_path, face, film):
    inputs = bundle(tmp_path, [string()], bottom=film)
    result = inspect_legend(
        *inputs, labels=[_LABEL], silk_font=face, minimum_silk_iou=0.9
    )
    assert result["status"] == "incomplete"
    assert {r["check"] for r in result["unresolved"]} == {"glyph", "direction"}


def test_missing_face_or_limit_and_stale_archive(tmp_path, face):
    inputs = bundle(tmp_path, [string()], bottom=asymmetric())
    for font in (None, tmp_path / "absent.ttf", face):
        result = inspect_legend(*inputs, labels=[_LABEL], silk_font=font)
        assert result["status"] == "incomplete"
        assert {r["check"] for r in result["unresolved"]} == {"glyph", "direction"}
    for limit in (0, float("nan"), True, 1.5):
        with pytest.raises(ValueError):
            inspect_legend(*inputs, silk_font=face, minimum_silk_iou=limit)
    (inputs[2] / "gerber.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed export"):
        inspect_legend(*inputs, labels=[_LABEL], silk_font=face, minimum_silk_iou=0.9)


def test_native_text_must_match_saved_copy(tmp_path, face):
    inputs = bundle(
        tmp_path, [string()], bottom=asymmetric(), native_rows=[string(text="stale")]
    )
    with pytest.raises(ValueError, match="Stale board text"):
        inspect_legend(*inputs, labels=[_LABEL], silk_font=face, minimum_silk_iou=0.9)


def test_two_distinct_matching_windows_do_not_establish_direction(tmp_path, face):
    inputs = bundle(
        tmp_path,
        [string(origin="LEFT_BOTTOM")],
        bottom=asymmetric(dx=0, dy=0) + asymmetric(dx=0, dy=0, sign=1),
    )
    result = inspect_legend(
        *inputs, labels=[_LABEL], silk_font=face, minimum_silk_iou=0.99
    )
    assert result["status"] == "incomplete"
    (direction,) = result["unresolved"]
    assert direction["direction"] == "unverified"
    assert direction["reflected"]["iou"] == pytest.approx(1)
    assert direction["symmetry_iou"] < 0.5


def test_empty_inventory_cannot_qualify_ink(tmp_path, face):
    inputs = bundle(tmp_path, [], bottom=asymmetric())
    result = inspect_legend(*inputs, labels=[], silk_font=face, minimum_silk_iou=0.99)
    assert result["status"] == "incomplete"
    assert {r["check"] for r in result["unresolved"]} == {"glyph", "inventory"}


def test_font_changed_during_film_read_is_rejected(tmp_path, face, monkeypatch):
    from coppertoys import artwork

    inputs = bundle(tmp_path, [string()], bottom=asymmetric())
    read = artwork.gerber_geometry

    def changed(*args):
        face.write_bytes(b"replacement")
        return read(*args)

    monkeypatch.setattr(artwork, "gerber_geometry", changed)
    with pytest.raises(ValueError, match="Changed inspection inputs"):
        inspect_legend(*inputs, labels=[_LABEL], silk_font=face, minimum_silk_iou=0.99)


def _strict_print(tmp_path, layers, text, regions):
    import test_four_layer_artwork as artwork

    project, check, films = artwork.bundle(tmp_path, layers=layers)
    proof = json.loads(check.read_bytes())
    del proof["sha256"]
    report = proof["report"]
    docs = native.parse_documents(report["source"])
    docs["P"].extend(
        [
            (
                {"type": "LAYER", "id": '["LAYER",4]'},
                {"use": True, "layerType": "BOT_SILK"},
            ),
            string(x=200, y=-100, text=text),
        ]
    )
    source = native.encode_documents(docs)
    (project.manifest.parent / "pcb" / "p.epcb2").write_text(source)
    project = Project.read(project.manifest)
    proof["files"] = project.files
    report.update(
        source=source,
        project_sha256=project.digest,
        design_sha256=native.design_digest(docs),
    )
    check.write_text(json.dumps(native.seal(proof)))
    files = artwork._members(layers)
    files["Gerber_BottomSilkscreenLayer.GBO"] = (
        "G04 Layer: BottomSilkscreenLayer*\n"
        f"G04 Layer Configs: {','.join(map(str, layers))},4,5,6,11*\n"
        f"%FSLAX45Y45*%\n%MOMM*%\n{regions}M02*"
    ).encode()
    artwork._archive(check, films, files)
    return project, check, films


@pytest.mark.parametrize("layers", [(1, 2), (1, 19, 15, 2)])
@pytest.mark.parametrize("mirrored", [False, True])
def test_strict_low_minimum_does_not_hide_a_reflection(
    tmp_path, face, layers, mirrored
):
    project, check, films = _strict_print(
        tmp_path, layers, "F", asymmetric(x=200, y=-100, sign=1 if mirrored else -1)
    )
    options = {"silk_font": face, "minimum_silk_iou": 0.05}
    strict = {
        "dnp": (),
        "mechanical": (),
        "allow_four_layer": len(layers) == 4,
        **options,
    }
    if mirrored:
        with pytest.raises(delivery.ArtworkConflict) as refusal:
            delivery.checked_artwork(project, check, films, **strict)
        (label,) = refusal.value.conflicts["silk"]["labels"]
        assert label["iou"] > 0.05
        assert label["reflected"]["iou"] == pytest.approx(1)
        assert label["direction"] == "likely_reflected"
    else:
        review, _ = delivery.checked_artwork(project, check, films, **strict)
        assert review["silk"]["labels"][0]["iou"] == pytest.approx(1)
    report = inspect_legend(project.manifest, check, films, labels=[_LABEL], **options)
    (direction,) = [r for r in report["evaluated"] if r["check"] == "direction"]
    assert direction["direction"] == ("likely_reflected" if mirrored else "readable")
    assert report["status"] == ("failed" if mirrored else "measured")


def test_two_layer_symmetric_labels_keep_strict_overlap_contract(tmp_path, face):
    project, check, films = _strict_print(
        tmp_path, (1, 2), "O", symmetric(x=200, y=-100)
    )
    options = {"silk_font": face, "minimum_silk_iou": 0.99}
    review, _ = delivery.checked_artwork(
        project, check, films, dnp=(), mechanical=(), **options
    )
    (label,) = review["silk"]["labels"]
    assert label["iou"] >= 0.99
    assert "direction" not in label
    report = inspect_legend(
        project.manifest, check, films, labels=[{"layer": 4, "text": "O"}], **options
    )
    (ambiguous,) = report["unresolved"]
    assert ambiguous["direction"] == "unverified"


@pytest.mark.parametrize(
    "change",
    [
        {"angle": 180},
        {"fontFamily": "Wrong", "italic": True},
        {"fontSize": 110},
        {"origin": "LEFT_TOP"},
        {"bold": 1},
        {"mirror": False},
        {"reverse": True},
        {"strokeWidth": 3},
        {"expansion": 1},
    ],
)
def test_changed_native_print_geometry_is_stale(tmp_path, face, change):
    saved = {"strokeWidth": 2, "expansion": 0}
    rows = [string(**saved)]
    inputs = bundle(
        tmp_path, rows, bottom=asymmetric(), native_rows=[string(**(saved | change))]
    )
    with pytest.raises(ValueError, match="Stale board text"):
        inspect_legend(*inputs, labels=[_LABEL], silk_font=face, minimum_silk_iou=0.99)


@pytest.mark.parametrize("field", ["origin", "mirror"])
def test_missing_native_field_is_unresolved_without_losing_other_strings(
    tmp_path, face, field
):
    rows = [string(), string("second", x=900)]
    header, body = string("second", x=900)
    del body[field]
    inputs = bundle(
        tmp_path,
        rows,
        bottom="%TF.FileFunction,Legend,Bot*%\n%TF.FilePolarity,Positive*%\n"
        + asymmetric()
        + asymmetric(x=900),
        native_rows=[string(x=500.00004, italic=0), (header, body)],
    )
    result = inspect_legend(
        *inputs, labels=[_LABEL] * 2, silk_font=face, minimum_silk_iou=0.99
    )
    assert result["status"] == "incomplete"
    assert {r["id"] for r in result["unresolved"]} == {"second"}
    assert any(
        r.get("direction") == "readable" and r["id"] == "label"
        for r in result["evaluated"]
    )


@pytest.mark.parametrize("duplicate_native_only", [False, True])
def test_duplicate_string_ids_do_not_count_as_two_prints(
    tmp_path, face, duplicate_native_only
):
    rows = [string(), string()]
    inputs = bundle(
        tmp_path,
        rows[:1] if duplicate_native_only else rows,
        bottom=asymmetric(),
        native_rows=rows,
    )
    with pytest.raises(ValueError, match="(?i)duplicate"):
        inspect_legend(
            *inputs, labels=[_LABEL] * 2, silk_font=face, minimum_silk_iou=0.99
        )


def test_coincident_text_cannot_prove_printed_multiplicity(tmp_path, face):
    inputs = bundle(
        tmp_path, [string(), string("second", mirror=False)], bottom=asymmetric()
    )
    result = inspect_legend(
        *inputs, labels=[_LABEL] * 2, silk_font=face, minimum_silk_iou=0.99
    )
    assert result["inventory"]["missing"] == []
    assert result["status"] == "incomplete"
    assert {r["id"] for r in result["unresolved"]} == {"label", "second"}


@pytest.mark.parametrize(
    "attribute",
    ["%TF.FileFunction,Legend,Top*%", "%TF.FilePolarity,Negative*%", "%IPNEG*%"],
)
def test_contradictory_silk_header_cannot_establish_reading_side(
    tmp_path, face, attribute
):
    from coppertoys import EasyEDAError

    inputs = bundle(tmp_path, [string()], bottom=attribute + "\n" + asymmetric())
    with pytest.raises(EasyEDAError, match="conflicting"):
        inspect_legend(*inputs, labels=[_LABEL], silk_font=face, minimum_silk_iou=0.99)


def test_strict_printed_geometry_rejects_stale_native_angle(tmp_path, face):
    import test_four_layer_artwork as artwork

    project, check, films = _strict_print(
        tmp_path, (1, 19, 15, 2), "F", asymmetric(x=200, y=-100)
    )
    proof = json.loads(check.read_bytes())
    del proof["sha256"]
    doc = native.parse_documents(proof["report"]["source"])
    next(row for head, row in doc["P"] if head["type"] == "STRING")["angle"] = 180
    proof["report"]["source"] = native.encode_documents(doc)
    check.write_text(json.dumps(native.seal(proof)))
    artwork._bind(check, films)
    with pytest.raises(ValueError, match="Stale board text"):
        delivery.checked_artwork(
            project,
            check,
            films,
            dnp=(),
            mechanical=(),
            allow_four_layer=True,
            silk_font=face,
            minimum_silk_iou=0.99,
        )
