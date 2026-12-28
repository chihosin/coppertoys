"""Review saved device definitions against native library inspection."""

import hashlib
import json

import pytest
from coppertoys import Project
from coppertoys.eprj3 import inventory
from coppertoys.library_compare import compare_device
from coppertoys_cruncher import parts
from coppertoys_cruncher._cli import main, parser

MODEL = "b" * 32
TRANSFORM = "10,20,0,90,0,0,0,0,0"


def _project(manifest):
    def record(kind, uid, **body):
        return json.dumps({"type": kind, "id": uid}) + "||" + json.dumps(body) + "|\n"

    def doc(kind, uid, **meta):
        return record("DOCHEAD", "head", uuid=uid, docType=kind) + record(
            "META", "META", title=uid, source=uid + "|lib", **meta
        )

    text = doc("SYMBOL", "symbol")
    for number in ("1", "2"):
        text += record("PIN", number)
        for key in ("Pin Name", "Pin Number"):
            text += record("ATTR", key + number, parentId=number, key=key, value=number)
    text += doc("FOOTPRINT", "footprint")
    for n in (1, 2):
        text += record(
            "PAD",
            str(n),
            num=str(n),
            centerX=n * 10,
            centerY=-n * 10,
            layerId=1,
            defaultPad={"padType": "RECT", "width": 5, "height": 8},
        )
    text += doc(
        "DEVICE",
        "device",
        attributes={
            "Symbol": "symbol",
            "Footprint": "footprint",
            "Manufacturer Part": "R-A",
            "Supplier Part": "C123",
            "3D Model": MODEL,
            "3D Model Title": "R-A model",
            "3D Model Transform": TRANSFORM,
        },
    )
    path = manifest.parent / "a.epcb2"
    path.write_text(path.read_text() + "\n" + text)
    return path


@pytest.fixture
def inputs(tmp_path, manifest):
    _project(manifest)
    pads = [
        {
            "padNumber": str(n),
            "type": "NORMAL",
            "shape": "RECT",
            "layerIds": [1],
            "rotation": 0,
            "x": 10 * n,
            "y": -10 * n,
            "width": 5,
            "height": 8,
        }
        for n in (1, 2)
    ]
    report = {
        "status": "inspected",
        "lcsc": "C123",
        "matches": [
            {
                "lcsc": "C123",
                "name": "R-A display name",
                "library": "lib",
                "device": "device",
                "symbol": "symbol",
                "symbol_library": "lib",
                "footprint": "footprint",
                "footprint_library": "lib",
                "properties": {
                    "Supplier Part": "C123",
                    "Manufacturer Part": "R-A",
                    "3D Model": MODEL,
                    "3D Model Title": "R-A model",
                    "3D Model Transform": TRANSFORM,
                },
                "model_3d": {
                    "uuid": MODEL,
                    "title": "R-A model",
                    "transform": TRANSFORM,
                },
                "pins": [{"pinNumber": n, "pinName": n} for n in ("2", "1")],
                "pads": pads,
                "footprintGeometry": {"uuid": "footprint", "pads": pads},
            }
        ],
    }
    pro = tmp_path / "pro.json"
    pro.write_text(json.dumps(report))
    args = parser().parse_args(
        [
            "parts",
            "compare",
            "--path",
            str(manifest),
            "--device",
            "device",
            "--pro",
            str(pro),
        ]
    )
    return args, report


def test_exact_official_match_and_immutable_evidence(inputs, tmp_path):
    args, report = inputs
    before = inventory(args.path.parent)
    raw = args.pro.read_bytes()
    args.expected_sha256 = hashlib.sha256(raw).hexdigest()
    args.out = tmp_path / "comparison.json"
    result = parts.dispatch(args)
    assert result["status"] == "matched" and result["use"] == "review_only"
    assert result["embedded"]["pads"] == result["pro"]["pads"]
    assert result["pro_sha256"] == args.expected_sha256
    assert json.loads(args.out.read_bytes()) == result
    assert (
        compare_device(Project.read(args.path), "device", report)["status"] == "matched"
    )
    assert inventory(args.path.parent) == before and args.pro.read_bytes() == raw
    with pytest.raises(FileExistsError):
        parts.dispatch(args)
    args.pro.write_text("{}")
    with pytest.raises(ValueError, match="replaced"):
        parts.dispatch(args)


def test_ambiguous_and_missing_native_inspection(inputs):
    args, report = inputs
    report["matches"] *= 2
    args.pro.write_text(json.dumps(report))
    result = parts.dispatch(args)
    assert result["status"] == "incomplete"
    assert "ambiguous_pro_device" in result["incomplete"]
    args.pro.write_text(json.dumps({"status": "failed"}))
    result = parts.dispatch(args)
    assert result["status"] == "incomplete"
    assert "failed_pro_inspection" in result["incomplete"]


def test_variant_swapped_pads_and_model_transform(inputs):
    args, _ = inputs
    path = args.path.parent / "a.epcb2"
    path.write_text(
        path.read_text()
        .replace('"R-A"', '"R-B"')
        .replace(TRANSFORM, "10,20,0,0,0,0,0,0,0")
        .replace('"num": "1"', '"num": "X"')
        .replace('"num": "2"', '"num": "1"')
        .replace('"num": "X"', '"num": "2"')
    )
    result = parts.dispatch(args)
    assert result["status"] == "conflict"
    assert set(result["conflicts"]) == {
        "embedded_variant",
        "embedded_pads",
        "model_transform",
    }


def test_local_sources_missing_model_and_multiple_units(inputs):
    args, report = inputs
    path = args.path.parent / "a.epcb2"
    data = path.read_text().replace('"source": "symbol|lib"', '"source": ""')
    rows = data.splitlines(keepends=True)
    for i, row in enumerate(rows):
        if '"type": "PIN"' in row and '"id": "1"' in row:
            rows[i] = row.replace("||{}", '||{"partId":"different"}')
    path.write_text("".join(rows))
    report["matches"][0]["symbol"] = "independent-source"
    report["matches"][0]["model_3d"] = None
    args.pro.write_text(json.dumps(report))
    result = parts.dispatch(args)
    assert result["status"] == "incomplete"
    assert set(result["incomplete"]) == {
        "multi_unit_symbol",
        "missing_symbol_source",
        "missing_pro_model_binding",
    }


def test_native_model_and_library_identity(inputs):
    args, report = inputs
    row = report["matches"][0]
    row["symbol_library"] = "different-library"
    row["model_3d"]["uuid"] = "c" * 32
    row["properties"]["3D Model"] = "c" * 32
    args.pro.write_text(json.dumps(report))
    result = parts.dispatch(args)
    assert result["status"] == "conflict"
    assert {"model_binding", "pro_symbol_identity"} <= set(result["conflicts"])


def test_inconsistent_native_report(inputs):
    args, report = inputs
    row = report["matches"][0]
    row["model_3d"]["uuid"] = "c" * 32
    args.pro.write_text(json.dumps(report))
    result = parts.dispatch(args)
    assert result["status"] == "conflict"
    assert "pro_model_binding" in result["conflicts"]


def test_unsafe_comparison_output(inputs):
    args, _ = inputs
    args.out = args.path.parent / "result.json"
    with pytest.raises(PermissionError, match="outside"):
        parts.dispatch(args)
    args.out = None
    args.pro = args.pro.with_name("absent.json")
    with pytest.raises(ValueError, match="regular file"):
        parts.dispatch(args)


def test_fetch_uses_sdk_native_inspection(inputs, monkeypatch, tmp_path, capsys):
    args, report = inputs
    client = object()
    calls = []
    executable = tmp_path / "pro"

    def create_client(path):
        assert path == executable
        return client

    def query(actual, session, lcsc):
        assert actual is client
        calls.append((session, lcsc))
        return report

    monkeypatch.setattr("coppertoys.Client", create_client)
    monkeypatch.setattr("coppertoys.circuit.inspect_library", query)
    args.pro.unlink()
    before = inventory(args.path.parent)
    command = [
        "parts",
        "fetch",
        "--session",
        "session-1",
        "--lcsc",
        "C123",
        "--client",
        str(executable),
        "--out",
        str(args.pro),
    ]
    assert main(command) == 0
    assert json.loads(capsys.readouterr().out) == report
    assert json.loads(args.pro.read_bytes()) == report
    assert calls == [("session-1", "C123")]
    assert parts.dispatch(args)["status"] == "matched"
    assert inventory(args.path.parent) == before
    assert main(command) == 1
    assert calls == [("session-1", "C123")]

    args.pro.unlink()
    report = {"status": "failed", "code": "PART_NOT_FOUND"}
    assert main(command) == 3
    assert not args.pro.exists()


def test_fetch_rejects_output_inside_project(inputs, monkeypatch):
    args, _ = inputs

    def unexpected(*_):
        pytest.fail("Native lookup must not run for an unsafe output")

    monkeypatch.setattr("coppertoys.Client", unexpected)
    command = parser().parse_args(
        [
            "parts",
            "fetch",
            "--session",
            "session-1",
            "--lcsc",
            "C123",
            "--out",
            str(args.path.parent / "part.json"),
        ]
    )
    with pytest.raises(PermissionError, match="outside"):
        parts.dispatch(command)
    assert not command.out.exists()
