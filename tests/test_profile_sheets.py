import json
from xml.etree import ElementTree

from coppertoys import Project
from coppertoys.profiles import check_sheets
from test_schematic import fixture, line


def style_fixture(tmp_path):
    p = fixture(tmp_path / "a")
    f = p.parent / "root.esch2"
    head, tail = f.read_bytes().split(b'{"type":"DOCHEAD"', 2)[1:]
    with f.open("wb") as out:
        out.write(b'{"type":"DOCHEAD"' + head)
        for i, title in enumerate(["标题", "note", "locked", "unmapped"]):
            out.write(
                line(
                    "TEXT",
                    str(i),
                    value=title,
                    x=i * 140,
                    y=250,
                    rotation=90,
                    locked=i == 2,
                    fontSize=6,
                    fontWeight=True,
                ).encode()
            )
        out.write(b'{"type":"DOCHEAD"' + tail)
        out.write(
            line(
                "RECT",
                "border",
                partId="1",
                dotX1=-150,
                dotY1=-320,
                dotX2=480,
                dotY2=320,
            ).encode()
        )
    sha = Project.read(p).digest
    folder = tmp_path / "style"
    folder.mkdir()
    md = folder / "DESIGN.md"
    md.write_text("""---
colors: {ink: '#123456'}
typography: {bold: {fontWeight: 700}, regular: {fontWeight: 400}}
components:
  title: {textColor: '{colors.ink}', typography: '{typography.bold}'}
  body: {textColor: '{colors.ink}', typography: '{typography.regular}'}
---
`@schematic.json`""")
    (folder / "schematic.json").write_text(
        json.dumps(
            {
                "format": "easyeda.schematic-style.v1",
                "roles": {
                    "sectionTitle": {"component": "title", "nativeFontSize": 15},
                    "note": {"component": "body", "nativeFontSize": 9},
                },
            }
        )
    )
    roles = tmp_path / "roles.json"
    roles.write_text(
        json.dumps({"root:0": "sectionTitle", "root:1": "note", "root:2": "note"})
    )
    return md, p, roles, sha


def test_preview_keeps_native_size_and_boolean_weight(tmp_path):
    md, p, roles, sha = style_fixture(tmp_path)
    preview = tmp_path / "out"
    result = check_sheets(md, p, roles=roles, preview=preview)
    page = next(x for x in result["pages"] if x["document"] == "root")
    rows = {x["text"]: x for x in page["items"]}
    assert rows["标题"]["expected"]["fontWeight"] is True
    assert rows["note"]["expected"]["fontWeight"] is False
    assert "locked" in rows["locked"]["risks"]
    assert rows["unmapped"]["confidence"] == "ambiguous"
    svg = ElementTree.parse(preview / page["previews"][2])
    labels = {t.text: t.attrib for t in svg.findall(".//{*}text")}
    assert (
        labels["标题"]["font-weight"] == "bold"
        and labels["标题"]["font-size"] == "19.5"
    )
    assert labels["note"]["fill"] == "#123456" and "font-weight" not in labels["note"]
    assert labels["locked"]["fill"] == "#171b20"
    assert Project.read(p).digest == sha


def test_sheet_order_and_junction_in_display_coordinates(tmp_path):
    md, p, roles, _ = style_fixture(tmp_path)
    f = p.parent / "root.esch2"
    head, rest = f.read_bytes().split(b'{"type":"DOCHEAD"', 2)[1:]
    data = (
        line("TEXT", "first", value="1 A", x=20, y=50)
        + line("TEXT", "second", value="2 B", x=20, y=100, yAxisDirection="down")
        + line("TEXT", "third", value="3 C", x=20, y=-150, yAxisDirection="up")
        + line("JUNCTION", "j1", x=23, y=45)
        + line("JUNCTION", "j2", x=23, y=-145, yAxisDirection="up")
    )
    f.write_bytes(
        b'{"type":"DOCHEAD"' + head + data.encode() + b'{"type":"DOCHEAD"' + rest
    )
    roles.write_text(
        json.dumps(
            {f"root:{key}": "sectionTitle" for key in ("first", "second", "third")}
        )
    )
    page = next(
        p for p in check_sheets(md, p, roles=roles)["pages"] if p["document"] == "root"
    )
    assert not any(row["issue"] == "section reading order" for row in page["findings"])
    covered = {r["text"] for r in page["items"] if "junction visibility" in r["risks"]}
    assert covered == {"1 A", "3 C"}


def test_detached_annotations_and_visible_fields(tmp_path):
    from coppertoys.drawing import draw_page
    from coppertoys.schematic import Schematic

    md, p, roles, _ = style_fixture(tmp_path)
    f = p.parent / "root.esch2"
    head, tail = f.read_bytes().split(b'{"type":"DOCHEAD"', 2)[1:]
    extra = (
        line(
            "ATTR",
            "part",
            parentId="a",
            key="Manufacturer Part",
            value="MP-123",
            valueVisible=True,
            x=40,
            y=60,
        )
        + line("TEXT", "edge", value="01 title", x=680, y=50)
        + line("TEXT", "font", value="custom", x=20, y=60, fontFamily="Unavailable")
        + line("TEXT", "alert", value="CAUTION: hot", x=50, y=150)
        + line("TEXT", "untagged", value="hot", x=40, y=200)
    )
    f.write_bytes(
        b'{"type":"DOCHEAD"' + head + extra.encode() + b'{"type":"DOCHEAD"' + tail
    )
    style = md.parent / "schematic.json"
    data = json.loads(style.read_text())
    data["roles"]["caution"] = {"component": "title", "nativeFontSize": 10}
    style.write_text(json.dumps(data))
    roles.write_text(
        json.dumps(
            {
                "root:edge": "sectionTitle",
                "root:font": "note",
                "root:alert": "caution",
                "root:untagged": "caution",
            }
        )
    )
    preview = tmp_path / "preview"
    report = check_sheets(md, p, roles=roles, preview=preview)
    page = next(row for row in report["pages"] if row["document"] == "root")
    items = {row["source"]["id"]: row for row in page["items"]}
    assert "clipped text" in items["edge"]["risks"]
    assert "font substitution" in items["font"]["risks"]
    assert "grayscale caution needs text" in items["untagged"]["risks"]
    assert "grayscale caution needs text" not in items["alert"]["risks"]
    project = Project.read(p)
    native = next(
        x for x in Schematic(project).pages.values() if x.document.uuid == "root"
    )
    assert "MP-123" not in draw_page(native, project=project).svg
    for name in page["previews"]:
        plot = ElementTree.parse(preview / name)
        labels = {node.text: node for node in plot.findall(".//{*}text")}
        assert "MP-123" in labels
        assert labels["CAUTION: hot"] is not None
        if "after" in name:
            annotation = plot.find(".//{*}rect[@data-item='edge']")
            assert "clipped text" in annotation.find("{*}title").text
            assert annotation.get("stroke-dasharray")
        if "after-gray" in name:
            color = labels["CAUTION: hot"].get("fill")
            assert color[1:3] == color[3:5] == color[5:7]


def test_unsupported_native_size_and_weight_stay_unresolved(tmp_path):
    md, p, roles, _ = style_fixture(tmp_path)
    md.write_text(md.read_text().replace("fontWeight: 400", "fontWeight: 500"))
    style = md.parent / "schematic.json"
    data = json.loads(style.read_text())
    data["roles"]["sectionTitle"]["nativeFontSize"] = 15.5
    style.write_text(json.dumps(data))
    report = check_sheets(md, p, roles=roles)
    assert {"note", "sectionTitle"} <= set(report["unresolvedRoles"])
    page = next(row for row in report["pages"] if row["document"] == "root")
    assert all(row["action"] == "review" for row in page["items"])
    assert all(
        "unsupported style" in row["risks"] for row in page["items"] if row["role"]
    )


def test_preview_marks_saved_branches_and_nc_but_not_crossings(tmp_path):
    md, p, _, _ = style_fixture(tmp_path)
    f = p.parent / "root.esch2"
    head, tail = f.read_bytes().split(b'{"type":"DOCHEAD"', 2)[1:]
    segments = [(0, 0, 0, 20), (5, -5, 5, 5), (10, 0, 10, 0)]
    additions = "".join(
        line("LINE", f"s{i}", lineGroup="left", startX=x, startY=y, endX=u, endY=v)
        for i, (x, y, u, v) in enumerate(segments)
    )
    f.write_bytes(
        b'{"type":"DOCHEAD"' + head + additions.encode() + b'{"type":"DOCHEAD"' + tail
    )
    out = tmp_path / "preview"
    report = check_sheets(md, p, preview=out)
    for page in report["pages"]:
        for name in page["previews"]:
            plot = ElementTree.parse(out / name)
            dots = plot.findall(".//{*}circle[@class='junction']")
            marks = plot.findall(".//{*}path[@class='no-connect']")
            if page["document"] == "root":
                assert [(float(d.get("cx")), float(d.get("cy"))) for d in dots] == [
                    (0, 0)
                ]
                assert not marks
            else:
                assert len(marks) == 1 and not dots


def test_profile_pin_labels_fit_dense_rows_without_changing_normal_plots(tmp_path):
    from coppertoys.drawing import draw_page
    from coppertoys.schematic import Schematic

    md, p, _, _ = style_fixture(tmp_path)
    f = p.parent / "root.esch2"
    text = f.read_text()
    for key, label, size in (("Pin Number", "1", 6.4), ("Pin Name", "IN", 7.2)):
        original = line(
            "ATTR", f"p1-{key}", parentId="p1", key=key, value=label, valueVisible=False
        ).strip()
        replacement = line(
            "ATTR",
            f"p1-{key}",
            parentId="p1",
            key=key,
            value=label,
            valueVisible=True,
            x=2,
            y=0,
            fontSize=size,
        ).strip()
        assert original in text
        text = text.replace(original, replacement)
    f.write_text(text)
    project = Project.read(p)
    root = next(
        x for x in Schematic(project).pages.values() if x.document.uuid == "root"
    )
    out = tmp_path / "out"
    result = check_sheets(md, p, preview=out)
    page = next(x for x in result["pages"] if x["document"] == "root")
    for name in page["previews"]:
        for label, expected in (("1", 5.605), ("IN", 6.306)):
            sizes = [
                float(t.attrib["font-size"])
                for t in ElementTree.parse(out / name).findall(".//{*}text")
                if t.text == label
            ]
            assert len(sizes) == 2 and all(
                abs(size - expected) < 0.01 for size in sizes
            )
    assert 'font-size="8.32"' in draw_page(root, project=project).svg
