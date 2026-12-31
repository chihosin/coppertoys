"""Read via stdin in a clean directory using the installed Python and an empty PATH."""

import ast
import io
import json
import os
import pkgutil
import re
import sys
from contextlib import redirect_stdout
from importlib import metadata, util
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def offline(event, args):
    if event in {
        "subprocess.Popen",
        "os.system",
        "os.posix_spawn",
        "os.exec",
        "socket.connect",
    }:
        raise AssertionError(f"Offline import or query attempted {event}")


def inspect_wheel(name, directory, roots):
    (wheel,) = directory.glob(f"{name}-*.whl")
    dist = metadata.distribution(name)
    package = Path(util.find_spec(name).origin).resolve().parent
    print(name, dist.version, package)
    assert package.is_relative_to(Path(sys.prefix).resolve())
    forbidden = {"kicad_monkey", "kicad_cruncher", "pcbnew"}

    def allowed(module):
        if module == "coppertoys" or module.startswith("coppertoys_"):
            return module in {name, "coppertoys"}
        return not module.startswith(tuple(forbidden))

    if name == "coppertoys_cruncher":
        assert "openpyxl==3.1.5" in dist.requires
        (sdk,) = [
            s for s in dist.requires if s.startswith("coppertoys") and ";" not in s
        ]
        assert any(
            s.startswith("coppertoys[profile]") and "extra ==" in s
            for s in dist.requires
        )
        assert sdk.startswith("coppertoys[solid]") and ";" not in sdk, sdk
    for requirement in dist.requires or ():
        assert "@" not in requirement, requirement
        normalized = requirement.lower().replace("-", "_").replace(".", "_")
        assert allowed(re.split(r"[^a-z0-9_]", normalized, 1)[0]), requirement
    paths = [p.encode() for root in roots for p in (str(root), root.as_uri())]
    paths.extend((b"/Users/", b"/home/", b"file:///"))
    with ZipFile(wheel) as archive:
        for member in archive.namelist():
            data = archive.read(member)
            assert not any(p in data for p in paths), member
            if not member.startswith(f"{name}/"):
                assert member.startswith(f"{name}-") and ".dist-info/" in member, member
                continue
            assert dist.locate_file(member).read_bytes() == data, member
            if not member.endswith(".py"):
                continue
            for node in ast.walk(ast.parse(data, filename=member)):
                if isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    imports = [node.module]
                else:
                    continue
                assert all(allowed(n.split(".")[0]) for n in imports), (
                    member,
                    imports,
                )
    return package


def check_data(sdk, package):
    assert (package / "py.typed").is_file()
    for script in (
        "board_setup",
        "circuit",
        "focus",
        "layout",
        "native",
        "native_films",
        "profile",
        "read",
        "route",
        "rules",
    ):
        assert (package / "bridge" / f"{script}.js").read_bytes(), script
    for resource in (
        "examples/led.json",
        "examples/led-board.json",
        "fab/newstroke.json",
    ):
        assert json.loads((package / resource).read_bytes()), resource
    assert (package / "fab/solid/viewer.html").read_bytes()
    help_path = sdk.skill_path(name="coppertoys-help")
    assert help_path == package / "skills/coppertoys-help/SKILL.md"
    assert help_path.read_text().startswith("---\nname: coppertoys-help\n")
    assert (help_path.parent / "agents/openai.yaml").is_file()
    assert (help_path.parent / "references/getting-started.md").is_file()
    skill = sdk.skill_path()
    assert skill == package / "skills/coppertoys/SKILL.md"
    assert skill.read_text().startswith("---\nname: coppertoys\n")
    assert (package / "_independent_review.html").read_bytes()
    for topic in (
        "independent-review",
        "power-paths",
        "route-alternatives",
        "schematic-blocks",
        "signal-chains",
        "task-review",
        "terminals",
        "design-profiles",
        "external-routing",
        "layout-rules",
        "native-design",
        "eprj3-format",
        "operations",
        "parts",
        "pcb-design",
        "placement",
        "placement-review",
        "planning",
        "quality",
        "sdk",
        "production",
    ):
        assert (skill.parent / "references" / f"{topic}.md").read_bytes(), topic


def check_missing_extras(sdk, manifest):
    from coppertoys import native, native_films

    for module in (
        "shapely",
        "PIL",
        "fontTools",
        "gerbonara",
        "openpyxl",
        "coppertoys_cruncher",
    ):
        assert util.find_spec(module) is None, module
    from coppertoys.profiles import init_profile, load_profile, schematic_style

    for module in ("yaml", "markdown_it", "webcolors"):
        assert util.find_spec(module) is None
    with TemporaryDirectory() as work:
        assert schematic_style(work).roles["product"]["fontSize"] == 22
        assert init_profile(Path(work) / "starter").is_file()
        project = sdk.EasyEDAProject.create("Demo", Path(work) / "demo")
        assert project.add_schematic().paper.size == "A4"
        path = Path(work) / "DESIGN.md"
        path.write_text("## Overview")
        try:
            load_profile(path)
        except ImportError as error:
            assert "[profile]" in str(error)
        else:
            raise AssertionError("Read DESIGN.md without the profile extra")
    out = manifest.parent.parent / "result.svg"
    try:
        native.check_project(None, manifest, out)
    except sdk.EasyEDAError as error:
        assert error.code == "MISSING_EXTRA" and "[design]" in str(error)
    else:
        raise AssertionError("check_project accepted missing design dependencies")
    try:
        native_films.render_native_films(
            None, "", project="", board="b", pcb="p", side="top", output=out
        )
    except sdk.EasyEDAError as error:
        assert error.code == "FILMS_DEPENDENCY" and "[films]" in str(error)
    else:
        raise AssertionError("render_native_films accepted missing film dependencies")
    assert not out.exists()


def check_index(name, command, manifest, summary):
    (entry,) = metadata.distribution(name).entry_points.select(
        group="console_scripts", name=command
    )
    with io.TextIOWrapper(io.BytesIO(), encoding="utf-8") as buffer:
        with redirect_stdout(buffer):
            assert entry.load()(["native-index", "--path", str(manifest)]) == 0
        buffer.seek(0)
        assert json.load(buffer) == summary, command


def probe(mode, directory, *roots):
    assert mode in {"base", "workflow"}
    assert sys.flags.isolated and sys.dont_write_bytecode and os.environ["PATH"] == ""
    assert all(
        Path(p).resolve() not in {Path.cwd(), *(r / "src/py" for r in roots)}
        for p in sys.path
    )
    assert not any(
        util.find_spec(m) for m in ("kicad_monkey", "kicad_cruncher", "pcbnew")
    )
    expected = {"coppertoys"}
    if mode == "workflow":
        expected.add("coppertoys_cruncher")
    assert {
        m.name
        for m in pkgutil.iter_modules()
        if m.name == "coppertoys" or m.name.startswith("coppertoys_")
    } == expected
    sys.addaudithook(offline)
    import coppertoys as sdk

    package = inspect_wheel("coppertoys", directory, roots)
    dist = metadata.distribution("coppertoys")
    assert dist.name == "coppertoys" and dist.version == sdk.__version__
    assert Path(sdk.__file__).resolve() == package / "__init__.py"
    assert dist.locate_file("coppertoys").resolve() == package
    (cli,) = dist.entry_points.select(group="console_scripts")
    assert (cli.name, cli.value) == ("coppertoys", "coppertoys._cli:main")
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        project = Path(tmp) / "seed"
        project.mkdir()
        empty = Path(tmp) / "empty.eprj3"
        empty.write_text('{"profile":{}}')
        assert sdk.Project.read(empty).summary()["boards"] == []
        manifest = project / "seed.eprj3"
        manifest.write_text(
            '{"profile":{"boards":{"b":{"title":"Demo","uuid":"b"}},"pcbs":{"p":{"uuid":"p","board":"b"}}}}'
        )
        (project / "board.epcb2").write_text(
            '{"type":"DOCHEAD","id":"head"}||{"docType":"PCB","uuid":"p"}|\n'
        )
        summary = sdk.Project.read(manifest).summary()
        assert summary["boards"] == [
            {"uuid": "b", "title": "Demo", "pcbs": ["p"], "sheets": []}
        ]
        design = sdk.EasyEDADesign.from_file(manifest)
        assert isinstance(design.project, sdk.EasyEDAProject)
        assert isinstance(design.pcb, sdk.EasyEDAPcb)
        assert design.pcb.uuid == "p" and design.version == summary["sha256"]
        assert "coppertoys.client" not in sys.modules
        if mode == "base":
            check_missing_extras(sdk, manifest)
        else:
            inspect_wheel("coppertoys_cruncher", directory, roots)
            check_index("coppertoys_cruncher", "ctc", manifest, summary)
        check_index("coppertoys", "coppertoys", manifest, summary)
        assert sdk.Project.read(manifest).summary() == summary
    check_data(sdk, package)
    for name in sdk.__all__:
        getattr(sdk, name)
    print(mode, len(sdk.__all__), "public exports and offline package checks")


if __name__ == "__main__":
    probe(sys.argv[1], Path(sys.argv[2]), *(Path(p).resolve() for p in sys.argv[3:]))
