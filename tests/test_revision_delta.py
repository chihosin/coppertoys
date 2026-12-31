"""Saved differences use stable identities and never grant edit permission."""

import json

import pytest
from coppertoys import EasyEDADesign, Project
from coppertoys.easyeda_design import StaleDesignError
from coppertoys.eprj3 import compact
from coppertoys.native import seal
from test_pcb import board, row
from test_profile_equivalence import pair
from test_schematic import FIRST, SECOND, fixture


def compare(a, b, **options):
    with EasyEDADesign.from_file(a) as old, EasyEDADesign.from_file(b) as new:
        return old.compare_revision(new, **options)


def replace(path, old, new):
    original = path.read_bytes()
    assert old in original
    path.write_bytes(original.replace(old, new))


def test_replay_alias_and_distinct_occurrences(tmp_path):
    a, b, *_ = pair(tmp_path)
    result = compare(a, b)
    assert result["changes"] == result["unresolved"] == []
    assert result["before"] == result["after"]
    c = fixture(tmp_path / "alias", fault="alias")
    d = fixture(tmp_path / "original")
    delta = compare(d, c)
    aliases = [r for r in delta["changes"] if r["kind"] == "endpoint"]
    assert [r["subject"]["instance"] for r in aliases] == [FIRST, SECOND]
    for r in aliases:
        assert r["fields"] == ["names"]
        assert set(r["after"]["names"]) - set(r["before"]["names"]) == {"ALIAS"}


def test_pin_swap_preserves_counts_but_rewires_the_graph(tmp_path):
    a, b, *_ = pair(tmp_path)
    path = b.parent / "child.esch2"
    first = b'"key":"Pin Number","value":"1"'
    second = b'"key":"Pin Number","value":"2"'
    head, symbol = path.read_bytes().split(b'"uuid":"res"')
    path.write_bytes(
        head
        + b'"uuid":"res"'
        + symbol.replace(first, b"SWAP").replace(second, first).replace(b"SWAP", second)
    )
    delta = compare(a, b)
    endpoints = [r for r in delta["changes"] if r["kind"] == "endpoint"]
    assert len(endpoints) == 4
    terminal = next(
        r
        for r in endpoints
        if r["subject"]["component"] == "A" and r["subject"]["pin"] == "1"
    )
    assert terminal["before"]["names"] == ["A", "IN", "LOCAL"]
    assert terminal["after"]["names"] == ["GND"]
    assert {p["component"] for p in terminal["after"]["peers"]} == {"A", "B"}
    assert (
        terminal["before"]["pads"]
        == terminal["after"]["pads"]
        == [{"pad": "a", "net": "A"}, {"pad": "b", "net": "A"}]
    )


def test_reused_reference_and_removed_component(tmp_path):
    a = board(tmp_path / "a")
    b = board(tmp_path / "b")
    path = b.manifest.parent / "b.epcb2"
    replace(path, b'"o"', b'"other"')
    replace(path, b'\\"o\\"', b'\\"other\\"')
    delta = compare(a.manifest, b.manifest)
    parts = [r for r in delta["changes"] if r["kind"] == "component"]
    assert [
        (r["subject"]["id"], r["before"] is None, r["after"] is None) for r in parts
    ] == [("o", False, True), ("other", True, False)]
    assert any(r.get("ref") == "U1" for r in delta["unresolved"])
    path.write_bytes(
        b"".join(
            line
            for line in path.read_bytes().splitlines(keepends=True)
            if not line.startswith(
                (b'{"type":"COMPONENT"', b'{"type":"ATTR"', b'{"type":"PAD_NET"')
            )
        )
    )
    delta = compare(a.manifest, b.manifest)
    (part,) = [r for r in delta["changes"] if r["kind"] == "component"]
    assert part["before"]["ref"] == "U1" and part["after"] is None


def test_geometry_lock_stack_unknown_and_output_isolation(tmp_path):
    a = board(tmp_path / "a", row("LINE", "line", layerId=1, netName="D+", endX=5))
    b = board(tmp_path / "b", row("LINE", "line", layerId=1, netName="D+", endX=7))
    path = b.manifest.parent / "b.epcb2"
    replace(path, b'"angle":90,"locked":false', b'"angle":90,"locked":true')
    replace(path, b'"width":4,"height":10', b'"width":6,"height":10')
    replace(path, b'"label":"opaque"', b'"label":"future"')
    replace(path, b'"docType":"PCB"', b'"docType":"PCB","version":"v2"')
    with (
        EasyEDADesign.from_file(a.manifest) as old,
        EasyEDADesign.from_file(b.manifest) as new,
    ):
        delta = old.compare_revision(new)
        assert json.loads(json.dumps(delta)) == delta
        assert delta["after"]["revision"] == {"version": "v2"}
        assert {r["kind"] for r in delta["changes"]} == {
            "copper",
            "component",
            "pad",
            "unknown",
        }
        assert delta["unresolved"][0]["subject"]["id"] == "future"
        (pad,) = [r for r in delta["changes"] if r["subject"]["id"] == "p1"]
        assert pad["fields"] == ["hole"]
        pad["before"]["hole"]["width"] = -1
        replay = old.compare_revision(new)
        original = next(r for r in replay["changes"] if r["subject"]["id"] == "p1")
        assert original["before"]["hole"]["width"] == 4
        assert old.diff() == new.diff() == []
        assert Project.read(a.manifest).digest == old.version
        assert Project.read(b.manifest).digest == new.version


def test_marking_only_and_pinned_rule_change(tmp_path):
    def write(folder, text, limit):
        return board(
            tmp_path / folder,
            row("STRING", "mark", layerId=4, text=text),
            row(
                "RULE",
                ("SAFE", "standard"),
                ruleState="DEFAULT",
                ruleContext={"safeSpacing": [{"layerId": 1, "content": [[limit]]}]},
            ),
        ).manifest

    a, b, c = write("a", "old", 5), write("b", "new", 5), write("c", "new", 6)
    delta = compare(a, b)
    (change,) = delta["changes"]
    assert (change["kind"], change["fields"]) == ("legend", ["text"])
    assert not delta["rules"]["failed"]
    delta = compare(b, c)
    assert delta["rules"]["evidence"]["baseline"] == delta["before"]["project_sha256"]
    assert delta["rules"]["evidence"]["final"] == delta["after"]["project_sha256"]
    assert {r["net"] for r in delta["rules"]["failed"]} == {"D+", "D-"}


def test_stale_dirty_detached_and_unrelated(tmp_path):
    a = board(tmp_path / "a").manifest
    old = EasyEDADesign.from_file(a)
    dirty = old.fork()
    dirty.pcb.footprints[0].upsert_property("Note", "trial")
    assert dirty.diff(old)
    with pytest.raises(ValueError, match="diff"):
        old.compare_revision(dirty)
    candidate = old.fork()
    candidate.project.set_text_variable("Title", "trial")
    with pytest.raises(ValueError, match="diff"):
        candidate.compare_revision(old)
    with pytest.raises(ValueError):
        old.compare_revision(EasyEDADesign())
    other = board(tmp_path / "b").manifest
    replace(other, b'"B"', b'"unrelated"')
    with pytest.raises(ValueError, match="Unrelated"):
        compare(a, other)
    (a.parent / "sidecar").touch()
    with pytest.raises(StaleDesignError):
        old.compare_revision(old)


def test_native_checks_bind_each_side_and_keep_failed_results(tmp_path):
    a, b, before, after = pair(tmp_path)
    replace(b.parent / "root.esch2", b"Demo", b"Changed")

    def receipt(path, manifest, report, status):
        project = Project.read(manifest)
        proof = seal(
            {
                "schema": "native-check/2",
                "report": dict(report, project_sha256=project.digest),
                "summary": {"status": status},
                "files": project.files,
            }
        )
        path.write_text(compact(proof))
        return path

    checks = (
        receipt(tmp_path / "old", a, before, "warnings"),
        receipt(tmp_path / "new", b, after, "failed"),
    )
    delta = compare(a, b, native_checks=checks)
    assert delta["before"]["native_status"] == "warnings"
    assert (
        delta["after"]["native_check_sha256"]
        == json.loads(checks[1].read_text())["sha256"]
    )
    assert delta["unresolved"] == [
        {"side": "after", "reason": "Native check failed", "status": "failed"}
    ]
    with pytest.raises(ValueError):
        compare(a, b, native_checks=checks[::-1])
    with pytest.raises(ValueError):
        compare(a, b, native_checks=checks[:1])
    replace(checks[1], b"failed", b"passed")
    with pytest.raises(ValueError):
        compare(a, b, native_checks=checks)
    after["components"][0]["pads"][0]["Net"] = "other"
    receipt(checks[1], b, after, "passed")
    result = compare(a, b, native_checks=checks)
    (gap,) = result["unresolved"]
    assert gap["side"] == "after" and "Physical pad mismatch" in gap["reason"]


@pytest.mark.parametrize("fault", ["locked", "component", "pad_net"])
def test_read_only_delta_does_not_relax_writer(tmp_path, fault):
    pytest.importorskip("shapely")
    from coppertoys.candidate import changes
    from coppertoys.design import Design
    from coppertoys.native import read_documents

    a, b = [board(tmp_path / name).manifest for name in ("a", "b")]
    first, second = [p.parent / "b.epcb2" for p in (a, b)]
    if fault == "locked":
        for path in (first, second):
            replace(path, b'"angle":90,"locked":false', b'"angle":90,"locked":true')
        replace(second, b'"x":-50', b'"x":-51')
    elif fault == "component":
        replace(second, b'"U1"', b'"U2"')
    else:
        replace(second, b'"padNet":"D+"', b'"padNet":"D-"')
    assert compare(a, b)["changes"]
    original = Design(read_documents(first))
    candidate = Design(read_documents(second))
    with pytest.raises(ValueError):
        changes(original, candidate)


@pytest.mark.parametrize(
    "key, changes, expected",
    [
        ("Designator", {"x": 40}, "legend"),
        ("Designator", {"valueVisible": False}, "legend"),
        ("Note", {"keyVisible": True, "angle": 60}, "legend"),
        ("Note", {"x": 40}, "property"),
        ("Designator", {"x": 40, "value": "U2"}, "property"),
        ("Designator", {"x": 40, "locked": True}, "property"),
        ("Designator", {"x": 40, "layerId": 1}, "property"),
    ],
)
def test_silk_attribute_presentation(tmp_path, key, changes, expected):
    a, b = [board(tmp_path / name) for name in ("a", "b")]
    attr = next(r for r in b.board().pcb.of("ATTR") if r.body["key"] == key)
    replace(
        b.manifest.parent / attr.path,
        compact(attr.body).encode(),
        compact(attr.body | changes).encode(),
    )
    for left, right in ((a, b), (b, a)):
        (change,) = compare(left.manifest, right.manifest)["changes"]
        assert change["kind"] == expected
        assert change["subject"]["id"] == "o" + key


def test_regenerated_fill_inherits_its_own_pour_scope(tmp_path):
    def revision(name, fill):
        return board(
            tmp_path / name,
            row("POUR", "other", netName="VBUS", layerId=1),
            row("POUR", "z", netName="GND", layerId=15),
            row("POURED", ("z",), pourFill=fill),
        ).manifest

    a, b = revision("a", []), revision("b", [{"fill": [[0, 1]]}])
    (change,) = compare(a, b)["changes"]
    assert change["kind"] == "copper" and change["fields"] == ["pourFill"]
    for side in ("before", "after"):
        assert change[side]["netName"] == "GND"
        assert change[side]["layerId"] == 15


@pytest.mark.parametrize(
    "target", ["body", "header", "manifest", "atoms", "stream", "digest"]
)
def test_in_memory_source_changes_cannot_claim_saved_identity(tmp_path, target):
    path = board(tmp_path / "a").manifest
    before = EasyEDADesign.from_file(path)
    after = EasyEDADesign.from_file(path)
    source = after.project.source
    pcb = source.board().pcb
    if target == "body":
        pcb.of("COMPONENT")[0].body["x"] = 123
    elif target == "header":
        pcb.of("COMPONENT")[0].header["id"] = "other"
    elif target == "manifest":
        source.profile["boards"]["B"]["title"] = "unwritten"
    elif target == "atoms":
        pcb.atoms.pop()
    elif target == "stream":
        source.streams["b.epcb2"].lines[-1] = b"\n"
    else:
        source.digest = "0" * 64
    with pytest.raises(ValueError):
        before.compare_revision(after)
    assert Project.read(path).digest == before.version


def test_saved_fork_with_tombstone_ignores_inactive_records(tmp_path):
    path = board(tmp_path / "a").manifest
    file = path.parent / "b.epcb2"
    file.write_bytes(file.read_bytes() + b'{"type":"FUTURE","id":"future"}||\r\n')
    design = EasyEDADesign.from_file(path)
    assert design.compare_revision(design.fork())["changes"] == []


@pytest.mark.parametrize(
    "change",
    ["board", "pcb", "duplicate", "old_digest", "disk", "memory", "stream", "type"],
)
def test_saved_route_identity_rejects_wrong_or_ambiguous_revisions(tmp_path, change):
    from coppertoys.route_checks import compare_saved_routes
    from test_route_checks import segment

    before = board(tmp_path / "before")
    preview = EasyEDADesign.from_file(before.manifest).preview()
    route = row("LINE", "same", **segment())
    saved = board(tmp_path / "saved", route, route if change == "duplicate" else "")
    if change == "board":
        replace(saved.manifest, b'"B"', b'"other-board"')
        saved = Project.read(saved.manifest)
    elif change == "pcb":
        replace(saved.manifest, b'"P"', b'"other-pcb"')
        replace(saved.manifest.parent / "b.epcb2", b'"P"', b'"other-pcb"')
        saved = Project.read(saved.manifest)
    elif change == "old_digest":
        preview["baseline"] = saved.digest
    elif change == "disk":
        (before.manifest.parent / "extra").touch()
    elif change == "memory":
        saved.board().pcb.of("LINE")[0].body["width"] = 50
    elif change == "type":
        saved.board().pcb.of("LINE")[0].body["layerId"] = True
    elif change == "stream":
        before.streams["b.epcb2"].lines[-1] = b"\n"
    with pytest.raises(ValueError):
        compare_saved_routes(before, saved, preview=preview)


def test_schematic_edit_cannot_pass_as_unchanged_route_preview(tmp_path):
    from coppertoys.route_checks import compare_saved_routes

    before = Project.read(fixture(tmp_path))
    with EasyEDADesign.from_file(before.manifest) as design:
        design.top_schematic.sheets[0].upsert_property("Note", "review")
        result = compare_saved_routes(before, before, preview=design.preview())
    assert result["status"] == "unsupported" and "schematic_actions" in result["reason"]


@pytest.mark.parametrize("field", ["uuid", "project_uuid", "projectId"])
@pytest.mark.parametrize("profile", [False, True])
def test_matching_routes_on_unrelated_projects_are_rejected(tmp_path, field, profile):
    from coppertoys.route_checks import compare_saved_routes
    from test_route_checks import segment, trace_preview

    def project(name, *rows):
        path = board(tmp_path / name, *rows).manifest
        data = json.loads(path.read_text())
        target = data["profile"] if profile else data
        target[field] = name
        path.write_text(compact(data))
        return Project.read(path)

    before = project("before")
    saved = project("saved", row("LINE", "l", **segment()))
    preview = trace_preview(before)
    with pytest.raises(ValueError):
        compare(before.manifest, saved.manifest)
    with pytest.raises(ValueError):
        compare_saved_routes(before, saved, preview=preview)
