import json
from pathlib import Path

import pytest
from coppertoys import EasyEDADesign, EasyEDAProject, Project, profiles


def attributes(sheet):
    return {r.body["key"]: r.body for r in sheet._document.of("ATTR")}


def test_default_and_starter_match_the_example(tmp_path):
    default = profiles.schematic_style(tmp_path)
    assert not list(tmp_path.iterdir())
    example = profiles.load_profile(
        Path(__file__).parents[1] / "examples/design-profile/DESIGN.md"
    ).data
    doc = profiles.init_profile(tmp_path)
    assert doc == tmp_path / "DESIGN.md"
    starter = profiles.load_profile(doc).data
    assert set(starter["files"]) == {"schematic", "schematic-layout"}
    assert (
        starter["files"]["schematic-layout"]
        == example["files"]["schematic-layout"]
        == default.layout
    )
    assert starter["warnings"] == []
    starter_schema = starter["files"]["schematic"]
    example_schema = example["files"]["schematic"]
    assert starter_schema.pop("titleBlock") == default.title_block
    assert example_schema.pop("titleBlock").keys() == default.title_block.keys()
    assert starter_schema == example_schema
    assert profiles.schematic_style(profile=doc).new_sheet == default.new_sheet
    for group in ("colors", "typography", "components"):
        assert starter["tokens"][group] == example["tokens"][group]
    assert profiles.schematic_style(tmp_path).roles == default.roles
    assert default.roles["reference"] == {
        "color": "#153C55",
        "fontSize": 9,
        "fontWeight": True,
    }
    assert default.roles["value"] == {
        "color": "#486479",
        "fontSize": 9,
        "fontWeight": False,
    }
    default.roles["note"].clear()
    assert profiles.schematic_style().roles["note"]["fontSize"] == 11


def test_styled_page_saved_and_drawn_without_profile(tmp_path):
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    p.add_schematic(
        sheet_name="Power", topic="INPUT", revision="A", comments=["CAUTION 5 V only"]
    )
    pcb = p.add_pcb()
    before = p.source.files["pcb/PCB1.epcb2"]
    p.add_schematic(sheet_name="Inputs")
    output = p.write_project()
    assert list(tmp_path.iterdir()) == [output.project_dir]
    loaded = EasyEDADesign.from_file(output.project_file)
    assert loaded.pcb.uuid == pcb.uuid
    assert loaded.project.source.files["pcb/PCB1.epcb2"] == before
    power, inputs = loaded.schematics
    frame = attributes(power)
    assert power.paper.size == "A4" and not power.paper.portrait
    assert frame["Title"]["y"] == frame["Product"]["y"]
    assert frame["Sheet"]["align"] == "RIGHT_MIDDLE"
    assert attributes(inputs)["Sheet"]["value"] == "02  OF  02"
    plot = power.draw_page()
    assert all(
        color in plot.svg for color in ("#153C55", "#006E78", "#486479", "#933E2B")
    )
    assert all(value in plot.svg for value in ("Orbit", "Power", ">A<", "01  OF  02"))
    assert len(plot.layout["components"]) == 1 and not plot.layout["pins"]
    assert not plot.layout["diagnostics"]
    report = profiles.check_sheets(
        profiles.schematic_style().source, output.project_file
    )
    items = report["pages"][0]["items"]
    assert {r["role"] for r in items} == {
        "product",
        "sheetTitle",
        "detail",
        "folio",
        "caution",
        "note",
    }
    assert all(r["action"] == "match" for r in items)
    assert (
        "schematicStyle"
        in Project.read(output.project_file).manifest_data["coppertoys"]
    )


def test_workspace_and_explicit_precedence(tmp_path):
    doc = profiles.init_profile(tmp_path)
    doc.write_text(doc.read_text().replace("#006E78", "#213243"))
    schema = tmp_path / "easyeda/schematic.json"
    schema.write_text(
        schema.read_text().replace('"A4"', '"A3"').replace('": 18', '": 17')
    )
    project = EasyEDAProject.create("Board", tmp_path / "build")
    one = project.add_schematic(sheet_name="Power")
    two = project.add_schematic(sheet_name="IO", page_size="A5")
    assert one.paper.size == "A3" and two.paper.size == "A5"
    for page in (one, two):
        title = attributes(page)["Title"]
        assert title["color"] == "#213243" and title["fontSize"] == 17
    other = profiles.init_profile(tmp_path / "alternate")
    explicit = EasyEDAProject.create("Alt", tmp_path / "other", design_profile=other)
    assert explicit.add_schematic().paper.size == "A4"
    assert attributes(explicit.schematic)["Product"]["valueVisible"] is False
    assert profiles.schematic_style(tmp_path / "child").source != doc


def test_invalid_local_never_falls_back_or_overwrites(tmp_path):
    doc = profiles.init_profile(tmp_path)
    schema = tmp_path / "easyeda/schematic.json"
    data = json.loads(schema.read_bytes())
    data["roles"]["note"]["nativeFontSize"] = 7
    schema.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="note"):
        EasyEDAProject.create("A", tmp_path / "bad").add_schematic()
    assert not (tmp_path / "bad").exists()
    schema.unlink()
    with pytest.raises(ValueError, match="schematic.json"):
        profiles.schematic_style(tmp_path)
    with pytest.raises(ValueError):
        profiles.init_profile(tmp_path)
    assert not schema.exists()
    doc.unlink()
    schema.write_text("{}")
    with pytest.raises(ValueError, match="Link"):
        profiles.schematic_style(tmp_path)
    with pytest.raises(ValueError):
        profiles.init_profile(tmp_path)
    assert not doc.exists() and schema.read_text() == "{}"


def test_project_tokens_only_and_link_rejection(tmp_path):
    doc = tmp_path / "DESIGN.md"
    doc.write_text("---\ncolors: {primary: '#112233'}\n---\n")
    style = profiles.schematic_style(tmp_path)
    assert (
        style.roles["product"]["color"]
        == style.roles["reference"]["color"]
        == "#112233"
    )
    assert style.roles["sheetTitle"]["color"] == "#006E78"
    other = tmp_path / "nested"
    other.mkdir()
    (other / "DESIGN.md").symlink_to(doc)
    with pytest.raises(ValueError, match="regular"):
        profiles.schematic_style(other)
    with pytest.raises(ValueError):
        profiles.init_profile(other)


def test_profile_initialization_keeps_native_project_untouched(tmp_path):
    p = EasyEDAProject.create("Saved", tmp_path / "board")
    p.add_schematic()
    output = p.write_project()
    for dest in (
        output.project_dir,
        output.project_dir / "sch",
        output.project_dir / "new",
    ):
        with pytest.raises(ValueError, match="outside"):
            profiles.init_profile(dest)
    assert Project.read(output.project_file).digest == p.digest


def test_reordering_updates_sheet_number_and_keeps_profile(tmp_path):
    path = profiles.init_profile(tmp_path)
    path.write_text(path.read_text().replace("#153C55", "#223344"))
    p = EasyEDAProject.create("Demo", tmp_path / "out")
    first = p.add_schematic(sheet_name="Main")
    path.unlink()
    second = p.add_schematic(sheet_name="Backup")
    assert attributes(second)["Product"]["color"] == "#223344"
    design = first.design
    design.remove_schematic(first)
    design.add_schematic(first)
    assert attributes(first)["Sheet"]["value"] == "02  OF  02"
    assert attributes(second)["Sheet"]["value"] == "01  OF  02"


def test_reject_invalid_explicit_before_native_start(tmp_path):
    from coppertoys import EasyEDAError
    from coppertoys.circuit import create_circuit_project

    with pytest.raises(EasyEDAError, match="Missing profile"):
        create_circuit_project(
            None, "Test", directory=tmp_path, design_profile=tmp_path / "bad.md"
        )
    assert not list(tmp_path.iterdir())


def test_header_and_section_order_across_pages(tmp_path):
    project = EasyEDAProject.create("Orbit", tmp_path / "out")
    sections = [
        ("Power", "5 V", "Input supply"),
        ("Filter", "C1"),
        ("Bus", "SCL"),
        ("LED", "D1"),
    ]
    first = project.add_schematic(
        sheet_name="Inputs", topic="I2C", company="Lab", sections=sections
    )
    second = project.add_schematic(sheet_name="Sensor", sections=[("Reset", "R1")])
    a, b = attributes(first), attributes(second)
    assert a["Title"]["y"] == a["Product"]["y"] == a["Topic"]["y"] == a["Sheet"]["y"]
    assert a["Section1"]["x"] == a["Section3"]["x"] < a["Section2"]["x"]
    assert a["Section1"]["y"] == a["Section2"]["y"] > a["Section4"]["y"]
    assert a["Detail2"]["align"] == "RIGHT_MIDDLE"
    assert a["Section1"]["y"] > a["Caption1"]["y"] > a["Section3"]["y"]
    assert a["Comp"]["y"] < a["Section3"]["y"]
    assert b["Section1"]["value"] == "05   Reset"
    assert b["Detail1"]["x"] == a["Detail2"]["x"]
    assert "sheet-grid" in first.draw_page().svg
    design = first.design
    design.remove_schematic(first)
    assert attributes(second)["Section1"]["value"] == "01   Reset"
    assert attributes(second)["Sheet"]["value"] == "01  OF  01"
    design.add_schematic(first)
    assert attributes(first)["Section4"]["value"] == "05   LED"
    with pytest.raises(ValueError, match="four"):
        project.add_schematic(sheet_name="Overflow", sections=sections * 2)
    report = profiles.check_sheets(
        profiles.schematic_style().source, project.write_project().project_file
    )
    for page in report["pages"]:
        assert not page["findings"]
        assert all(row["action"] == "match" for row in page["items"])


def test_custom_section_numbers(tmp_path):
    profiles.init_profile(tmp_path)
    path = tmp_path / "easyeda/schematic.json"
    data = json.loads(path.read_text())
    data["sections"].update(start=7, minimumDigits=3)
    path.write_text(json.dumps(data))
    project = EasyEDAProject.create("Orbit", tmp_path / "out")
    sheet = project.add_schematic(sections=[("Power", "5 V")])
    assert attributes(sheet)["Section1"]["value"] == "007   Power"


def test_sheet_identity_without_personal_data(tmp_path):
    from datetime import date

    from coppertoys import __version__

    project = EasyEDAProject.create("Orbit", tmp_path / "out")
    sheet = project.add_schematic(sheet_name="Inputs")
    title = sheet.title_block
    assert title.date == date.today().isoformat()
    assert title.rev == "A"
    assert title.file_name == "Inputs.esch2"
    assert title.sheet_path == "/Schematic1/Inputs"
    assert title.software == f"CopperToys {__version__}"
    assert not any(
        (title.drawn_by, title.checked_by, title.approved_by, title.document_number)
    )
    svg = sheet.draw_page().svg
    assert "DRAWN BY" in svg and "—" in svg
    assert all(
        t not in svg
        for t in ("CHECKED BY", "APPROVED BY", "JLCEDA", "EasyEDA", str(tmp_path))
    )


def test_title_block_uses_profile_and_explicit_values(tmp_path):
    profiles.init_profile(tmp_path)
    path = tmp_path / "easyeda/schematic.json"
    data = json.loads(path.read_text())
    data["titleBlock"].update(
        revision="B",
        date="2026-01-14",
        drawnBy="Demo",
        checkedBy="Review",
        approvedBy="Release",
        documentNumber="CT-SCH-001",
        company="Example",
    )
    path.write_text(json.dumps(data))
    project = EasyEDAProject.create("Orbit", tmp_path / "out")
    project.add_schematic(
        sheet_name="Power", page_size="A5", editor="EasyEDA Pro 4.1.140"
    )
    project.add_schematic(
        sheet_name="Logic",
        drawn_by="Team",
        approved_by="",
        checked_by="",
        document_number="CT-SCH-002",
        revision="C",
        company="Test",
        date="2026-01-15",
    )
    manifest = project.write_project().project_file
    first, second = EasyEDADesign.from_file(manifest).schematics
    a, b = first.title_block, second.title_block
    assert (a.rev, a.date, a.drawn_by, a.checked_by, a.approved_by, a.company) == (
        "B",
        "2026-01-14",
        "Demo",
        "Review",
        "Release",
        "Example",
    )
    assert (b.rev, b.date, b.drawn_by, b.checked_by, b.approved_by, b.company) == (
        "C",
        "2026-01-15",
        "Team",
        "",
        "",
        "Test",
    )
    assert a.document_number == "CT-SCH-001" and b.document_number == "CT-SCH-002"
    assert a.software.startswith("EasyEDA Pro 4.1.140") and "EasyEDA" not in b.software
    for sheet in (first, second):
        assert sheet.title_block.file_name == sheet.source_path.name
        assert sheet.title_block.sheet_path == "/Schematic1/" + sheet.title_block.title
    assert "CHECKED BY" not in second.draw_page().svg
    for page in profiles.check_sheets(tmp_path / "DESIGN.md", manifest)["pages"]:
        assert not page["findings"]
        assert all(i["action"] == "match" for i in page["items"])


def test_invalid_footer_stops_before_publication(tmp_path):
    doc = profiles.init_profile(tmp_path)
    project = EasyEDAProject.create("Orbit", tmp_path / "out")
    with pytest.raises(ValueError, match="does not fit"):
        project.add_schematic(document_number="W" * 300)
    with pytest.raises(ValueError, match="drawnBy"):
        project.add_schematic(drawn_by="one\ntwo")
    path = tmp_path / "easyeda/schematic.json"
    data = json.loads(path.read_text())
    data["titleBlock"]["approvedBy"] = True
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="approvedBy"):
        profiles.load_profile(doc)
    assert not (tmp_path / "out").exists()


def test_project_language_and_override(tmp_path):
    default = profiles.schematic_style(tmp_path)
    assert default.language == "en" and default.labels["drawnBy"] == "DRAWN BY"
    doc = profiles.init_profile(tmp_path, language="zh-CN")
    style = profiles.schematic_style(tmp_path)
    assert style.language == "zh-CN" and style.labels["drawnBy"] == "绘图"
    p = EasyEDAProject.create("Orbit", tmp_path / "new")
    a = p.add_schematic(sheet_name="J1", comments=["注意 3V3"])
    p.add_schematic(sheet_name="J2")
    attrs = attributes(a)
    assert attrs["Sheet"]["value"] == "01  /  02"
    assert attrs["Comment1"]["color"] == style.roles["caution"]["color"]
    svg = a.draw_page().svg
    assert all(t in svg for t in ("绘图", "文件", "日期", "注意 3V3", "J1.esch2"))
    report = profiles.check_sheets(doc, p.write_project().project_file)
    assert all(
        r["action"] == "match" for page in report["pages"] for r in page["items"]
    )
    alt = EasyEDAProject.create("Alt", tmp_path / "alt", language="en-GB")
    plot = alt.add_schematic(sheet_name="J1").draw_page()
    assert "DRAWN BY" in plot.svg and "01  OF  01" in plot.svg
    assert profiles.schematic_style(tmp_path).language == "zh-CN"


def test_schematic_translations_and_validation(tmp_path):
    with pytest.raises(ValueError, match="language tag"):
        profiles.init_profile(tmp_path, language="../bad")
    assert not list(tmp_path.iterdir())
    doc = profiles.init_profile(tmp_path, language="zh-TW")
    assert profiles.schematic_style(tmp_path).labels["file"] == "檔案"
    path = tmp_path / "easyeda/schematic.json"
    schema = json.loads(path.read_text())
    schema["translations"] = {"nl": {"file": "BESTAND", "caution": "LET OP"}}
    path.write_text(json.dumps(schema))
    style = profiles.schematic_style(tmp_path, language="nl-NL")
    assert style.labels["file"] == "BESTAND" and style.labels["caution"] == "LET OP"
    assert style.labels["date"] == "DATE"
    schema["translations"]["nl"]["file"] = "invalid\nlabel"
    path.write_text(json.dumps(schema))
    with pytest.raises(ValueError, match="translations"):
        profiles.load_profile(doc)


def test_brand_is_opt_in_and_follows_the_profile_not_the_working_directory(tmp_path):
    import hashlib
    from xml.etree import ElementTree

    doc = profiles.init_profile(tmp_path)
    folder = tmp_path / "assets"
    folder.mkdir()
    logo = folder / "brand.svg"
    logo.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 20"><g transform="translate(1 1)" fill="#731645"><rect width="78" height="18" rx="2"/></g></svg>'
    )
    assert profiles.schematic_style(tmp_path).brand is None
    doc.write_text(
        doc.read_text() + "\nBrand [`@assets/brand.svg`](assets/brand.svg)\n"
    )
    profile = profiles.load_profile(doc)
    assert profile.data["sources"]["brand"]["file"] == "assets/brand.svg"
    assert (
        profile.data["hashes"]["assets/brand.svg"]
        == hashlib.sha256(logo.read_bytes()).hexdigest()
    )
    p = EasyEDAProject.create("Demo", tmp_path / "out")
    p.add_schematic(sheet_name="Power", company="Example")
    logo.write_text(logo.read_text().replace("#731645", "#223355"))
    with pytest.raises(ValueError, match="Stale"):
        profile.verify()
    p.add_schematic(sheet_name="Control", page_size="A5")
    manifest = p.write_project().project_file
    logo.unlink()
    d = EasyEDADesign.from_file(manifest)
    assert len(d.schematics) == 2
    for page in d.schematics:
        plot = page.draw_page()
        assert not plot.layout["diagnostics"]
        assert "#731645" in plot.svg and "#223355" not in plot.svg
        assert str(tmp_path) not in plot.svg
        svg = ElementTree.fromstring(plot.svg)
        mark = svg.find(".//{http://www.w3.org/2000/svg}svg")
        assert float(mark.get("width")) / float(mark.get("height")) == pytest.approx(4)
    assert d.schematics[0].title_block.company == "Example"
    with pytest.raises(ValueError, match="brand.svg"):
        profiles.schematic_style(tmp_path)


def test_coppertoys_mark_is_present_only_in_the_example(tmp_path):
    doc = Path(__file__).parents[1] / "examples/design-profile/DESIGN.md"
    assert profiles.schematic_style().brand is None
    p = EasyEDAProject.create("Demo", tmp_path / "example", design_profile=doc)
    page = p.add_schematic(sheet_name="Main")
    svg = page.draw_page().svg
    assert all(value in svg for value in ("#59D8EF", "#FFCA55", "#032636", "skewX(-6)"))
    assert "CopperToys Lab" in svg
    assert profiles.load_profile(doc).brand.ratio == pytest.approx(304 / 40)


@pytest.mark.parametrize(
    "content",
    [
        "<script>alert(1)</script>",
        '<image href="external.svg"/>',
        '<path onload="alert(1)" d="M0 0L1 1"/>',
        '<path fill="url(#x)" d="M0 0L1 1"/>',
        "<text>Brand</text>",
        '<rect width="12"/>',
    ],
)
def test_invalid_brand_is_rejected_before_creation(tmp_path, content):
    doc = tmp_path / "DESIGN.md"
    doc.write_text("`@brand.svg`")
    (tmp_path / "brand.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">{content}</svg>'
    )
    with pytest.raises(ValueError, match="brand.svg"):
        EasyEDAProject.create("Demo", tmp_path / "out").add_schematic()
    assert not (tmp_path / "out").exists()


def test_brand_rejects_aliases_and_ambiguous_references(tmp_path):
    doc = tmp_path / "DESIGN.md"
    doc.write_text("`@brand.svg`")
    (tmp_path / "assets").mkdir()
    file = tmp_path / "assets/brand.svg"
    file.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><circle r="1"/></svg>'
    )
    link = tmp_path / "brand.svg"
    link.symlink_to(file)
    with pytest.raises(ValueError, match="Linked"):
        profiles.load_profile(doc)
    link.unlink()
    link.write_bytes(file.read_bytes())
    doc.write_text("`@brand.svg` and `@assets/brand.svg`")
    with pytest.raises(ValueError, match="one complete"):
        profiles.load_profile(doc)


@pytest.mark.parametrize("language", ["en", "zh-CN", "de"])
def test_footer_table_aligns_columns_and_centers_logo(tmp_path, language):
    doc = Path(__file__).parents[1] / "examples/design-profile/DESIGN.md"
    project = EasyEDAProject.create(
        "Demo", tmp_path / "out", design_profile=doc, language=language
    )
    sheet = project.add_schematic(sheet_name="Interface and Indicator")
    fields = attributes(sheet)
    for row in (
        ("SheetPath", "DocumentNumber", "DrawnBy"),
        ("File", "Date", "CheckedBy"),
        ("Software", "Comp", "ApprovedBy"),
    ):
        assert len({fields[key]["y"] for key in row}) == 1
    credits = ["DrawnBy", "CheckedBy", "ApprovedBy"]
    assert len({fields[key]["x"] for key in credits}) == 1
    assert len({fields[key + "Label"]["x"] for key in credits}) == 1
    assert fields["DrawnBy"]["y"] > fields["CheckedBy"]["y"] > fields["ApprovedBy"]["y"]

    saved = Project.read(project.write_project().project_file)
    frame = saved.library_document(fields["Symbol"]["value"])
    (mark,) = frame.of("OBJ")
    lines = {r.key[2]: r.body["points"] for r in frame.of("POLY")}
    lower, upper = lines["footer-brand"]
    right = lines["footer-right"][0]["x"]
    assert lower["x"] == upper["x"] < right
    assert (lower["x"] + right) / 2 == pytest.approx(
        mark.body["startX"] + mark.body["width"] / 2
    )
    assert (lower["y"] + upper["y"]) / 2 == pytest.approx(
        mark.body["startY"] - mark.body["height"] / 2
    )
    dividers = [v for k, v in lines.items() if k.startswith("footer-row-")]
    assert len(dividers) == 6
    assert all(a["y"] == b["y"] and a["x"] < b["x"] <= lower["x"] for a, b in dividers)
