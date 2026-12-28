"""Exercise the installed SDK index on synthetic and optional saved projects."""

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from coppertoys import Project
from coppertoys.eprj3 import compact, decode


def capture(command, manifest, args, status):
    result = subprocess.run(
        [command, "native-index", "--path", manifest, *args],
        check=False,
        capture_output=True,
        timeout=30,
        env={"PATH": "", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.returncode == status, result
    if status == 2:
        assert result.stderr and not result.stdout
        return
    assert not result.stderr, result
    value = decode(result.stdout)
    if status == 1:
        assert value["error"]["message"]
        return value["error"]["code"]
    return value


def verify(path, *args, status=0):
    command = Path(sys.executable).with_name("coppertoys")
    return capture(command, path, args, status)


def check_files(path):
    return {
        str(p.relative_to(path.parent)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in path.parent.rglob("*")
        if p.is_file()
    }


def synthetic(root):
    path = root / "demo.eprj3"
    assert verify(path, status=1) == "FILESYSTEM_ERROR"
    verify(path, "--net", status=2)
    path.write_text(
        compact(
            {
                "profile": {
                    "boards": {"b": {"uuid": "b", "title": "Demo"}},
                    "pcbs": {"p": {"uuid": "p", "board": "b"}},
                }
            }
        )
    )
    rows = [
        ("DOCHEAD", None, {"docType": "FOOTPRINT", "uuid": "f"}),
        ("PAD", "a", {"num": "1"}),
        ("PAD", "b", {"num": "1"}),
        ("DOCHEAD", None, {"docType": "PCB", "uuid": "p"}),
        ("COMPONENT", "c", {}),
        ("ATTR", "d", {"parentId": "c", "key": "Designator", "value": "U1"}),
        ("ATTR", "f", {"parentId": "c", "key": "Footprint", "value": "f"}),
        ("NET", compact(["NET", "N"]), {"retLine": True}),
        ("FUTURE", "||", {"netName": "N"}),
        ("FUTURE", "||", None),
        ("UNKNOWN", None, {"netName": "N"}),
    ]
    for pad in "ab":
        rows.append(("PAD_NET", compact(["PAD_NET", "c", "1", pad]), {"padNet": "N"}))
    pcb = root / "⚡.epcb2"
    pcb.write_bytes(
        "\r\n".join(
            compact({"type": kind, **({"id": key} if key else {})})
            + "||"
            + (compact(body) + "|" if body is not None else "")
            for kind, key, body in rows
        ).encode("utf-8-sig")
    )
    files = check_files(path)
    assert verify(path)["files"] == files
    network = verify(path, "--net", "N")
    assert [(p["pin"], p["pad"]) for p in network["pins"]] == [("1", "a"), ("1", "b")]
    assert [r["line"] for r in network["copper"]] == [11]
    assert check_files(path) == files
    device = '{"type":"DOCHEAD"}||{"docType":"DEVICE","uuid":"d"}|\n{"type":"META","id":"META"}||{"attributes":{"Footprint":"f"}}|\n'
    converted = pcb.read_text().replace(
        '"key":"Footprint","value":"f"', '"key":"Device","value":"d"'
    )
    pcb.write_text(converted + "\n" + device * 2)
    blob = '{"type":"DOCHEAD"}||{"docType":"BLOB","uuid":"BLOB"}|\n'
    asset = '{"type":"BLOB","id":"a"}||{"content":"a"}|\n'
    (root / "first.esch2").write_text(blob + asset)
    second = root / "second.esch2"
    second.write_text(blob + asset + asset.replace('"a"', '"b"'))
    assert verify(path)["users"]["f"] == [["p", "c", "U1"]]
    verify(path, "--net", "N")
    second.write_text(blob + asset.replace('"content":"a"', '"content":"changed"'))
    assert verify(path, status=1) == "INVALID_PROJECT"
    second.write_text(blob + asset)
    link = root.parent / "alias.eprj3"
    link.symlink_to(path)
    assert verify(link, status=1) == "INVALID_PROJECT"
    for bad in (
        '{"profile":[]}',
        '{"profile":{"boards":[]}}',
        '{"profile":{},"profile":{}}',
    ):
        path.write_text(bad)
        assert verify(path, status=1) == "INVALID_PROJECT"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifests", type=Path, nargs="*")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "demo"
        root.mkdir()
        synthetic(root)
    for path in args.manifests:
        files = check_files(path)
        summary = verify(path)
        assert summary["files"] == files
        for board in Project.read(path).boards.values():
            if len(board.pcbs) == 1:
                names = [decode(a.key[2])[1] for a in board.pcb.of("NET")]
                for name in dict.fromkeys(names[:2] + names[-1:]):
                    verify(path, "--board", board.uuid, "--net", name)
        assert files == check_files(path)
        print(path.name, summary["sha256"], "ok")
