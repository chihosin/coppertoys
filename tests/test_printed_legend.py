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


def bundle(tmp_path, rows, *, top=None, bottom=None, native_rows=None, version=None):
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
                **({"version": version} if version else {}),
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


def region(points, *, x=500, y=500, sign=-1, dx=300, dy=500, turns=0):
    def plot(point):
        u, v = point
        a, b = u - dx, v - dy
        for _ in range(turns):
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
        top=asymmetric(sign=1, dx=dx, dy=dy, turns=1),
        bottom=asymmetric(dx=dx, dy=dy, turns=1),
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


def _controls(result):
    return [r for r in result["evaluated"] if r["check"] == "reading_control"]


@pytest.mark.parametrize("turns", range(4))
@pytest.mark.parametrize("reverse", [True, False])
def test_unscaled_pair_reports_only_relative_ink(tmp_path, turns, reverse):
    options = {"fontFamily": "default", "angle": 90 * turns, "strokeWidth": 5}
    rows = [
        string("front", layerId=3, mirror=False, **options),
        string("back", mirror=True, x=1000, **options),
    ]
    inputs = bundle(
        tmp_path,
        rows,
        top=asymmetric(sign=1, turns=turns),
        bottom=asymmetric(x=1000, sign=1 if reverse else -1, turns=turns),
    )
    base = inspect_legend(*inputs)
    assert not _controls(base)
    assert "reading_controls_sha256" not in base["evidence"]
    result = inspect_legend(*inputs, reading_controls={"back": "front"})
    assert result["inventory"] == base["inventory"]
    assert result["status"] == "incomplete"
    (row,) = _controls(result)
    assert row in result["advisory"]
    assert row["objects"] == ["back", "front"]
    assert row["raw_mirror"] is True and row["reference_raw_mirror"] is False
    assert row["direction"] == "unverified"
    assert row["member"] == "Gerber_BottomSilkscreenLayer.GBO"
    assert row["reference_member"] == "Gerber_TopSilkscreenLayer.GTO"
    assert row["bounds"] == pytest.approx((22.86, -15.24, 27.94, -10.16))
    assert row["reference_bounds"] == pytest.approx((10.16, -15.24, 15.24, -10.16))
    assert row["relation"] == (
        "opposite_reads_closer" if reverse else "physical_reads_closer"
    )
    assert row["opposite_iou" if reverse else "physical_iou"] == pytest.approx(1)
    assert row["physical_iou" if reverse else "opposite_iou"] < 0.5


@pytest.mark.parametrize("version", ["4.1.148", "4.1.149", None])
@pytest.mark.parametrize("angle", [90, 180, 270, 45])
def test_unpaired_pin_names_keep_raw_flags_separate(tmp_path, version, angle):
    options = {"fontFamily": "default", "strokeWidth": 5}
    omitted = string("unknown", x=1500, **options)
    del omitted[1]["mirror"]
    rows = [
        string("a", text="TX", **options),
        string("b", text="RX", x=1000, **options),
        omitted,
        string("c", text="CS", x=2000, mirror=False, **options),
        string("d", text="3V3", layerId=3, **options),
        string("e", text="G", angle=angle, x=2500, **options),
        string("f", text="G", x=3000),
    ]
    inputs = bundle(tmp_path, rows, version=version)
    result = inspect_legend(*inputs, reading_controls={})
    groups = {
        tuple(r["objects"]): r
        for r in result["evaluated"]
        if r["check"] == "reading_group"
    }
    assert set(groups) == {("a", "b"), ("unknown",), ("c",), ("d",), ("e",), ("f",)}
    assert groups[("unknown",)]["raw_mirror"] is None
    assert groups[("c",)]["raw_mirror"] is False
    assert groups[("d",)]["side"] == "top"
    assert groups[("e",)]["angle"] == angle
    group = groups[("a", "b")]
    assert group["font_family"] == "default" and group["raw_mirror"] is True
    assert group["member"] == "Gerber_BottomSilkscreenLayer.GBO"
    assert group["crops"]["a"] != group["crops"]["b"]
    assert all(r["direction"] == "unverified" for r in groups.values())
    expected = {("a", "b")} if version == "4.1.148" else set()
    if expected and angle != 45:
        expected.add(("e",))
    assert {
        k for k, r in groups.items() if r["risk"] == "observed_reversal"
    } == expected


@pytest.mark.parametrize(
    "change",
    [
        {"text": "FF"},
        {"fontSize": 99},
        {"fontFamily": "Substitute"},
        {"angle": 90},
        {"origin": "LEFT_MIDDLE"},
        {"strokeWidth": 1},
        {"italic": True},
        {"reverse": True},
        {"expansion": 1},
    ],
)
def test_pair_requires_matching_saved_geometry(tmp_path, face, change):
    inputs = bundle(
        tmp_path,
        [string("front", layerId=3), string(**change)],
        top=asymmetric(sign=1),
        bottom=asymmetric(),
    )
    result = inspect_legend(
        *inputs,
        silk_font=face,
        minimum_silk_iou=0.99,
        reading_controls={"label": "front"},
    )
    (row,) = _controls(result)
    assert row in result["unresolved"]
    assert "relation" not in row


@pytest.mark.parametrize("text", ["O", "Z"])
def test_symmetry_and_missing_static_glyph_cannot_prove_a_pair(tmp_path, face, text):
    rows = [string("front", layerId=3, text=text), string(text=text)]
    inputs = bundle(tmp_path, rows, top=symmetric(sign=1), bottom=symmetric())
    result = inspect_legend(
        *inputs,
        silk_font=face,
        minimum_silk_iou=0.99,
        reading_controls={"label": "front"},
    )
    (row,) = _controls(result)
    assert row in result["unresolved"]
    assert row["direction"] == "unverified"
    assert ("Symmetric" if text == "O" else "Missing glyph") in row["reason"]


@pytest.mark.parametrize(
    "case", ["symmetric", "touch", "clip", "missing", "empty", "away"]
)
def test_pair_rejects_ambiguous_or_absent_ink(tmp_path, case):
    options = {"fontFamily": "default", "strokeWidth": 5}
    rows = [string("front", layerId=3, **options), string(**options)]
    top, bottom = asymmetric(sign=1), asymmetric()
    if case == "symmetric":
        top, bottom = symmetric(sign=1), symmetric()
    elif case == "touch":
        bottom += region([(100, 100), (100, 200), (1600, 200), (1600, 100)])
    elif case == "clip":
        bottom = region([(50, 100), (50, 800), (150, 800), (150, 100)])
    elif case == "away":
        bottom = asymmetric(x=1200)
    else:
        bottom = None if case == "missing" else ""
    inputs = bundle(tmp_path, rows, top=top, bottom=bottom)
    result = inspect_legend(*inputs, reading_controls={"label": "front"})
    (row,) = _controls(result)
    assert row in result["unresolved"]
    assert row["direction"] == "unverified" and "relation" not in row


def test_pair_refuses_stale_or_invalid_ids(tmp_path):
    rows = [string("front", layerId=3), string()]
    inputs = bundle(tmp_path / "valid", rows)
    for invalid in ([], {"label": None}, {"front": "label"}, {"label": "absent"}):
        with pytest.raises(ValueError):
            inspect_legend(*inputs, reading_controls=invalid)
    inputs = bundle(
        tmp_path / "stale",
        rows,
        native_rows=[rows[0], string(mirror=False)],
    )
    with pytest.raises(ValueError, match="Stale board text"):
        inspect_legend(*inputs, reading_controls={"label": "front"})


def test_fifty_pairs_share_absolute_ink_and_preserve_failures(
    tmp_path, face, monkeypatch
):
    from coppertoys import _legend

    rows, controls, top, bottom = [], {}, [], []
    for i in range(50):
        x = 500 + i * 300
        rows.extend(
            [string(f"t{i}", x=x, layerId=3, mirror=False), string(f"b{i}", x=x)]
        )
        controls[f"b{i}"] = f"t{i}"
        top.append(asymmetric(sign=1, x=x))
        bottom.append(asymmetric(sign=1 if i == 0 else -1, x=x))
    inputs = bundle(tmp_path, rows, top="".join(top), bottom="".join(bottom))
    options = {
        "labels": [_LABEL, {"layer": 3, "text": "F"}] * 50,
        "silk_font": face,
        "minimum_silk_iou": 0.99,
    }
    decodes = []
    read = _legend._ink

    def counted(archive, layer):
        decodes.append(layer)
        return read(archive, layer)

    monkeypatch.setattr(_legend, "_ink", counted)
    base = inspect_legend(*inputs, **options)
    assert sorted(decodes) == [3, 4]
    decodes.clear()
    result = inspect_legend(*inputs, **options, reading_controls=controls)
    assert sorted(decodes) == [3, 4]
    assert result["status"] == base["status"] == "failed"
    assert result["failed"] == base["failed"]
    assert result["inventory"] == base["inventory"]
    assert [r for r in result["evaluated"] if r["check"] != "reading_control"] == base[
        "evaluated"
    ]
    assert any(r.get("direction") == "likely_reflected" for r in result["failed"])
    paired = _controls(result)
    assert len(paired) == 50
    assert all(r["status"] == "review" for r in paired)
    assert [
        r["objects"][0] for r in paired if r["relation"] == "opposite_reads_closer"
    ] == ["b0"]


def test_relative_control_without_font_still_rejects_swapped_film(tmp_path):
    from coppertoys import EasyEDAError

    options = {"fontFamily": "default", "strokeWidth": 5}
    inputs = bundle(
        tmp_path,
        [string("front", layerId=3, **options), string(**options)],
        top=asymmetric(sign=1),
        bottom="%TF.FileFunction,Legend,Top*%\n" + asymmetric(),
    )
    with pytest.raises(EasyEDAError, match="conflicting"):
        inspect_legend(*inputs, reading_controls={"label": "front"})


@pytest.mark.parametrize("also_selected", [False, True])
def test_one_print_cannot_supply_two_labels(tmp_path, also_selected):
    options = {"fontFamily": "default", "strokeWidth": 5}
    rows = [
        string("front", layerId=3, **options),
        string("back", **options),
        string("neighbor_top", x=565, layerId=3, **options),
        string("neighbor_bottom", x=435, **options),
    ]
    inputs = bundle(
        tmp_path, rows, top=asymmetric(x=565, sign=1), bottom=asymmetric(x=435)
    )
    controls = {"back": "front"}
    if also_selected:
        controls["neighbor_bottom"] = "neighbor_top"
    pairs = _controls(inspect_legend(*inputs, reading_controls=controls))
    assert len(pairs) == len(controls)
    assert all(r["status"] == "unresolved" and "relation" not in r for r in pairs)


@pytest.mark.parametrize(
    "neighbor, status",
    [
        ({"layerId": 3, "origin": "LEFT_TOP", "x": 480}, "unresolved"),
        ({"layerId": 4, "angle": 45, "x": 520}, "unresolved"),
        ({"layerId": 3, "x": 660}, "review"),
    ],
)
def test_only_ink_shared_with_another_window_or_anchor_blocks_the_pair(
    tmp_path, neighbor, status
):
    options = {"fontFamily": "default", "strokeWidth": 5}
    rows = [
        string("front", layerId=3, **options),
        string("back", **options),
        string("neighbor", **neighbor),
    ]
    inputs = bundle(tmp_path, rows, top=asymmetric(sign=1), bottom=asymmetric())
    (pair,) = _controls(inspect_legend(*inputs, reading_controls={"back": "front"}))
    assert pair["status"] == status


def test_relative_pair_with_reflection_metadata(tmp_path, face):
    from coppertoys import EasyEDAError

    reflected = "G04 Scale: 100 percent, Rotated: No, Reflected: Yes*\n"
    rows = [string("front", layerId=3, mirror=False), string("back", x=1000)]
    for side in ("top", "bottom"):
        images = {"top": asymmetric(sign=1), "bottom": asymmetric(x=1000)}
        images[side] = reflected + images[side]
        args = bundle(tmp_path / side, rows, **images)
        with pytest.raises(EasyEDAError, match="transform"):
            inspect_legend(
                *args,
                reading_controls={"back": "front"},
                silk_font=face,
                minimum_silk_iou=0.99,
                labels=[{"layer": 3, "text": "F"}, {"layer": 4, "text": "F"}],
            )
