"""Profile declarations must affect saved native geometry and detached reviews."""

import json
from pathlib import Path
from shutil import copytree

import pytest
from coppertoys import EasyEDADesign, EasyEDAProject, Project, profiles
from coppertoys.circuit import _component_style

EXAMPLE = Path(__file__).parents[1] / "examples/design-profile"
LAYOUT = Path("easyeda/schematic-layout.json")
FORMAT = "easyeda.schematic-layout.v1"


def write_layout(root, **changes):
    (root / LAYOUT).write_text(json.dumps({"format": FORMAT, **changes}))


def frame(project, page):
    fields = {a.body["key"]: a.body for a in page._document.of("ATTR")}
    symbol = project.source.library_document(fields["Symbol"]["value"])
    return fields, symbol, {r.key[2]: r.body for r in symbol.of("POLY")}


def test_old_profile_inherits_the_same_geometry(tmp_path):
    doc = profiles.init_profile(tmp_path)
    (tmp_path / LAYOUT).unlink()
    doc.write_text(
        doc.read_text().replace("`@easyeda/schematic-layout.json`", "layout")
    )
    assert (
        profiles.schematic_style(tmp_path).layout == profiles.schematic_style().layout
    )
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    sheet = p.add_schematic(
        sheet_name="Interface",
        sections=[("Input", "J1"), ("Output", "J2"), ("Status", "D1")],
    )
    fields, symbol, lines = frame(p, sheet)
    assert [
        (fields[k]["x"], fields[k]["y"])
        for k in ("Title", "Topic", "Sheet", "Section1", "Section2", "Detail3")
    ] == [(180, 775), (585, 775), (1130, 775), (35, 720), (600, 720), (1130, 410)]
    assert lines["footer"]["strokeColor"] == "#8BA9B5"
    assert not list(symbol.of("OBJ"))
    write_layout(tmp_path)
    with pytest.raises(ValueError, match="Link easyeda/schematic-layout.json"):
        profiles.schematic_style(tmp_path)


def test_grid_reorder_header_footer_and_audit(tmp_path):
    doc = profiles.init_profile(tmp_path)
    write_layout(
        tmp_path,
        border={"width": 1.1, "color": "#004488"},
        header={"edge": "bottom", "hidden": ["topic"], "rule": {"width": 0}},
        footer={
            "edge": "top",
            "widthPercent": 85,
            "align": "right",
            "compact": False,
            "columns": [2, 1, 1],
            "rows": [["title", "title", "revision"], ["file", "date", "page"]],
            "fieldAlign": {"title": "center", "page": "right"},
        },
        sections={"columns": 3, "maxRows": 2, "spanLast": False, "noteAlign": "center"},
        comments={"align": "right"},
    )
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    a = p.add_schematic(
        sheet_name="Signals",
        topic="Digital",
        comments=["Note"],
        sections=[(str(i), "5V", "Note") for i in range(5)],
    )
    p.add_schematic(sheet_name="Other")
    fields, symbol, lines = frame(p, a)
    assert "header" not in lines
    assert next(iter(symbol.of("RECT"))).body["strokeColor"] == "#004488"
    assert not fields["Topic"]["valueVisible"] and fields["Topic"]["value"] == "Digital"
    assert fields["Title"]["align"] == "CENTER_MIDDLE"
    assert fields["Sheet"]["value"] == "01  OF  02"
    assert (
        fields["Title"]["y"]
        > fields["Sheet"]["y"]
        > fields["Section1"]["y"]
        > fields["Product"]["y"]
    )
    assert fields["Section3"]["y"] == fields["Section1"]["y"] > fields["Section4"]["y"]
    assert fields["Detail5"]["x"] == fields["Detail2"]["x"] < fields["Detail3"]["x"]
    assert fields["Caption1"]["align"] == "CENTER_MIDDLE"
    assert fields["Comment1"]["align"] == "RIGHT_MIDDLE"
    assert fields["Comment1"]["y"] < fields["Section4"]["y"]
    # The internal column boundary stops below the merged title cell.
    col = [r["points"] for k, r in lines.items() if k.startswith("footer-col-1")]
    assert len(col) == 1 and col[0][1]["y"] == lines["footer-row-0-1"]["points"][0]["y"]
    assert lines["footer"]["points"][0]["x"] > 35
    path = p.write_project().project_file
    assert EasyEDADesign.from_file(path).schematics[0].title_block.title == "Signals"
    before = Project.read(path).digest
    assert all(
        not page["findings"] for page in profiles.check_sheets(doc, path)["pages"]
    )
    write_layout(tmp_path)
    pages = profiles.check_sheets(doc, path)["pages"]
    assert pages[0]["findings"][0]["issue"] == "frame does not fit"
    findings = pages[1]["findings"]
    assert {"frame rule", "frame border", "frame field placement"} <= {
        r["issue"] for r in findings
    }
    assert Project.read(path).digest == before


def test_replace_layout_only_and_reopen(tmp_path):
    folder = copytree(EXAMPLE, tmp_path / "profile")
    doc = folder / "DESIGN.md"
    variant = folder / "variants/left-logo/schematic-layout.json"
    profile = profiles.load_profile(doc)
    (folder / LAYOUT).write_bytes(variant.read_bytes())
    with pytest.raises(ValueError, match="Stale"):
        profile.verify()
    p = EasyEDAProject.create("Orbit", tmp_path / "out", design_profile=doc)
    sheet = p.add_schematic(sheet_name="Main", sections=[("Bus", "CAN")])
    fields, symbol, lines = frame(p, sheet)
    logo = next(iter(symbol.of("OBJ"))).body
    assert logo["startX"] + logo["width"] < fields["SheetPathLabel"]["x"]
    assert fields["Detail1"]["x"] < fields["Section1"]["x"]
    assert fields["Section1"]["align"] == "RIGHT_MIDDLE"
    assert lines["footer"]["strokeColor"] == "#006E78"
    assert not fields["Software"]["valueVisible"]
    path = p.write_project().project_file
    meta = Project.read(path).manifest_data["coppertoys"]
    policy = _component_style(meta["schematicStyle"], meta["schematicLayout"])
    assert policy["net"]["alignMode"] == 6 and policy["net"]["dx"] == 2.5
    assert policy["value"]["dy"] == -5
    assert "net" not in _component_style(meta["schematicStyle"])
    assert not profiles.check_sheets(doc, path)["pages"][0]["findings"]
    (folder / LAYOUT).unlink()
    saved = EasyEDADesign.from_file(path).top_schematic
    assert saved.title_block.software.startswith("CopperToys")
    assert "#59D8EF" in saved.draw_page().svg


@pytest.mark.parametrize(
    "patch",
    [
        {"format": "unspecified"},
        {"extra": 42},
        {"header": {"align": "top"}},
        {"header": {"rule": {"color": "bad"}}},
        {"footer": {"edge": "top"}},
        {"footer": {"rows": [["file"]]}},
        {"footer": {"rows": [["file", "date", "what", "company"]]}},
        {
            "footer": {
                "columns": [1, 1],
                "rows": [["date", "date"], ["date", "company"]],
            }
        },
        {"footer": {"fieldAlign": {"software": "wrong"}}},
        {"footer": {"columns": [1, False, 1, 0]}},
        {"footer": {"logo": {"maxWidthMm": 0}}},
        {"sections": {"columns": 0}},
        {"labels": {"net": {"enabled": 1}}},
        {"labels": {"value": {"align": "center"}}},
    ],
)
def test_invalid_layout_rejected_before_publication(tmp_path, patch):
    doc = profiles.init_profile(tmp_path)
    write_layout(tmp_path, **patch)
    with pytest.raises(ValueError, match="schematic-layout.json"):
        profiles.load_profile(doc)
    with pytest.raises(ValueError):
        EasyEDAProject.create("Example", tmp_path / "out").add_schematic()
    assert not (tmp_path / "out").exists()


def test_localized_caution_after_numbered_sheet(tmp_path):
    doc = profiles.init_profile(tmp_path, language="zh-CN")
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    p.add_schematic(sheet_name="Input", sections=[("输入", "5 V")])
    p.add_schematic(sheet_name="Output", comments=["注意 5 V"])
    pages = profiles.check_sheets(doc, p.write_project().project_file)["pages"]
    warning = next(i for i in pages[1]["items"] if i["role"] == "caution")
    assert warning["action"] == "match" and not warning["risks"]


def test_equivalent_native_frame_without_generator_ids(tmp_path):
    doc = profiles.init_profile(tmp_path)
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    p.add_schematic(sheet_name="Main", sections=[("Power", "5 V")])
    manifest = p.write_project().project_file
    data = json.loads(manifest.read_bytes())
    data.pop("coppertoys")
    manifest.write_text(json.dumps(data))
    sheet = next(manifest.parent.rglob("*.esch2"))
    content = sheet.read_text()
    for key in ("frame", "border", "header", "footer", "divider1"):
        content = content.replace(f'"{key}"', f'"other-{key}"')
    sheet.write_text(content)
    page = profiles.check_sheets(doc, manifest)["pages"][0]
    assert not page["findings"]
    assert any(
        item["text"] == "Power" or item["text"] == "01   Power"
        for item in page["items"]
    )
    assert all(item["action"] == "match" for item in page["items"])
    sheet.write_text(
        content.replace("01  OF  01", "05  OF  01").replace('"SHEET"', '"WRONG"')
    )
    findings = profiles.check_sheets(doc, manifest)["pages"][0]["findings"]
    assert {f.get("field") for f in findings} >= {"Sheet", "SheetPathLabel"}


def test_token_only_profile_can_check_its_generated_page(tmp_path):
    doc = tmp_path / "DESIGN.md"
    doc.write_text("---\ncolors: {primary: '#223344'}\n---\n")
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    p.add_schematic(sheet_name="Main")
    manifest = p.write_project().project_file
    page = profiles.check_sheets(doc, manifest)["pages"][0]
    product = next(item for item in page["items"] if item["role"] == "product")
    assert product["expected"]["color"] == "#223344"
    assert all(item["action"] == "match" for item in page["items"])
    assert not page["findings"]


def test_audit_detects_same_size_logo_substitution(tmp_path):
    folder = copytree(EXAMPLE, tmp_path / "profile")
    doc = folder / "DESIGN.md"
    p = EasyEDAProject.create("Orbit", tmp_path / "out", design_profile=doc)
    p.add_schematic(sheet_name="Main")
    manifest = p.write_project().project_file
    logo = folder / "brand.svg"
    logo.write_text(logo.read_text().replace("#032636", "#123456"))
    assert {"issue": "brand artwork"} in profiles.check_sheets(doc, manifest)["pages"][
        0
    ]["findings"]


def test_check_reports_text_on_a_declared_rule(tmp_path):
    doc = profiles.init_profile(tmp_path)
    write_layout(tmp_path, sections={"ruleGapEm": 0})
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    p.add_schematic(sheet_name="Main", sections=[("Input", "5 V")])
    page = profiles.check_sheets(doc, p.write_project().project_file)["pages"][0]
    title = next(item for item in page["items"] if item["role"] == "sectionTitle")
    assert title["action"] == "review"
    assert "possible graphic overlap" in title["risks"]


def test_hidden_folio_fields_leave_no_orphan_separators(tmp_path):
    profiles.init_profile(tmp_path)
    write_layout(tmp_path, header={"hidden": ["size"]})
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    fields, _, _ = frame(p, p.add_schematic(sheet_name="Main"))
    assert fields["Rev"]["valueVisible"] and fields["Sheet"]["valueVisible"]
    for key in ("Size", "PageSeparator", "RevisionSeparator"):
        assert not fields[key]["valueVisible"]


def test_minimum_size_applies_to_enabled_labels(tmp_path):
    profiles.init_profile(tmp_path)
    file = tmp_path / "easyeda/schematic.json"
    data = json.loads(file.read_bytes())
    data["minimumNativeFontSize"] = 9
    data["roles"].pop("net")
    file.write_text(json.dumps(data))
    assert not profiles.schematic_style(tmp_path).layout["labels"]["net"]["enabled"]
    write_layout(tmp_path, labels={"net": {"enabled": True}})
    with pytest.raises(ValueError, match="style for net"):
        profiles.schematic_style(tmp_path)


def test_review_only_profile_keeps_detached_coverage(tmp_path):
    doc = profiles.init_profile(tmp_path)
    p = EasyEDAProject.create("Orbit", tmp_path / "out")
    p.add_schematic(sheet_name="Main")
    manifest = p.write_project().project_file
    file = tmp_path / "easyeda/schematic.json"
    data = json.loads(file.read_bytes())
    data["format"] = "easyeda.schematic-style.draft-1"
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="review only"):
        profiles.schematic_style(tmp_path)
    page = profiles.check_sheets(doc, manifest)["pages"][0]
    assert any(item["role"] == "product" for item in page["items"])
    assert any("review only" in f.get("detail", "") for f in page["findings"])


def test_standalone_page_preview_keeps_native_part_values(tmp_path):
    from coppertoys.drawing import draw_page
    from coppertoys.schematic import Schematic
    from test_schematic import attr, component, doc, fixture

    manifest = fixture(tmp_path)
    sheet = tmp_path / "root.esch2"
    fields = attr("frame", "Product", "Orbit") + attr("frame", "Size", "A4")
    part = component("part", 60, "res", Designator="R2", Value="47k", Device="device")
    head, tail = sheet.read_text().split('{"type":"TEXT"', 1)
    sheet.write_text(
        head + fields + part + '{"type":"TEXT"' + tail + doc("DEVICE", "device")
    )
    page = Schematic(Project.read(manifest)).pages["sch_$root"]
    page.components["part"].attrs["Value"].body.update(valueVisible=True, x=45, y=5)
    assert "47k" in draw_page(page).svg
