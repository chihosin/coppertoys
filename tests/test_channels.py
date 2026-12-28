"""Exercise channel selection with no network or global install."""

import hashlib
import io
import json
from argparse import Namespace
from zipfile import ZipFile

import pytest
from coppertoys import _manage as manager


def build(n, channel="main"):
    return f"{channel}-{n}-1-{'a' * 40}"


def args(**kwargs):
    return Namespace(
        **(
            {
                "channel": None,
                "pre": False,
                "version": None,
                "from_dir": None,
                "check": False,
                "refresh": False,
            }
            | kwargs
        )
    )


def test_channel_is_inherited_and_stale_main_cannot_replace_newer(
    tmp_path, monkeypatch
):
    root = tmp_path
    current = root / "versions" / build(4)
    current.mkdir(parents=True)
    (root / "current").symlink_to(current)
    monkeypatch.setattr(
        manager,
        "_discover",
        lambda root, channel, args: (
            (build(3), "f" * 64) if channel == "main" else ("0.6.1", {}, {})
        ),
    )
    assert not manager._install(root, None, args(check=True))["newer"]
    assert not manager._install(root, None, args())["newer"]
    assert manager._install(root, None, args(channel="stable", check=True))["newer"]
    assert (root / "current").resolve() == current
    monkeypatch.setattr(manager, "_discover", lambda *a: (build(5), "f" * 64))
    assert manager._install(root, None, args(check=True))["newer"]


def test_invalid_main_index_and_archive(tmp_path, monkeypatch):
    digest = "f" * 64
    index = {"schema": 1, "id": build(3), "sha256": digest}
    assert manager._main_index(json.dumps(index)) == (build(3), digest)
    for invalid in [
        {"draft": True},
        dict(index, id="../main"),
        dict(index, sha256="bad"),
        dict(index, schema=2),
    ]:
        with pytest.raises(ValueError):
            manager._main_index(json.dumps(invalid))
    bad = io.BytesIO()
    with ZipFile(bad, "w") as z:
        z.writestr("../escape", "x")
    monkeypatch.setattr(manager, "urlopen", lambda *a, **k: io.BytesIO(bad.getvalue()))
    for sha in [digest, hashlib.sha256(bad.getvalue()).hexdigest()]:
        with pytest.raises(ValueError):
            manager._download_main(tmp_path, build(3), sha)
    assert not (tmp_path.parent / "escape").exists()


def test_switch_failure_preserves_both_links(tmp_path, monkeypatch):
    root = tmp_path
    monkeypatch.setattr(manager, "_commands", lambda root: [])
    old, active, target = [root / "versions" / n for n in ("0.6.0", "0.6.1", build(3))]
    for folder in (old, active, target):
        folder.mkdir(parents=True)
    (root / "previous").symlink_to(old)
    (root / "current").symlink_to(active)
    replace = manager._replace

    def fail(path, source):
        if path.name == "current":
            raise OSError("busy")
        replace(path, source)

    monkeypatch.setattr(manager, "_replace", fail)
    with pytest.raises(OSError):
        manager._switch(root, target, active)
    assert (root / "current").resolve() == active
    assert (root / "previous").resolve() == old


def test_prune_skips_busy_linked_and_unowned_folders(tmp_path):
    import fcntl

    versions = tmp_path / "versions"
    busy = versions / build(1)
    busy.mkdir(parents=True)
    marker = busy / ".main-lease"
    marker.touch()
    raw = json.dumps(
        {"schema": 1, "version": "0.6.1", "packages": {}, "id": busy.name}
    ).encode()
    (busy / "manifest.json").write_bytes(raw)
    (busy / "SHA256SUMS").write_text(
        json.dumps({"manifest.json": hashlib.sha256(raw).hexdigest()})
    )
    other = tmp_path / "unrelated"
    other.mkdir()
    (versions / build(2)).symlink_to(other)
    (versions / build(3)).mkdir()
    with marker.open("rb") as handle:
        fcntl.flock(handle, fcntl.LOCK_SH)
        manager._prune_main(tmp_path, set())
        assert busy.exists()
    manager._prune_main(tmp_path, set())
    assert not busy.exists()
    assert other.exists() and (versions / build(2)).is_symlink()
    assert (versions / build(3)).is_dir()


def test_incomplete_main_does_not_replace_active_stable(tmp_path, monkeypatch):
    root = tmp_path / "profile"
    current = root / "versions/0.6.1"
    current.mkdir(parents=True)
    (root / "current").symlink_to(current)
    source = tmp_path / "incoming"
    source.mkdir()
    (source / "manifest.json").write_text(json.dumps({"id": build(1)}))
    monkeypatch.setattr(manager, "_plan", lambda args: ("0.6.1", {}, {}))
    with pytest.raises(ValueError, match="checksum"):
        manager._install(root, None, args(from_dir=source))
    assert (root / "current").resolve() == current
    assert not (root / "previous").exists()
    assert list((root / "versions").iterdir()) == [current]


def sums(label):
    files = [
        name.replace("-", "_") + f"-{label}-py3-none-any.whl" for name in manager.WHEELS
    ]
    return "".join(
        "b" * 64 + "  " + name + "\n"
        for name in [*files, "constraints.txt", "install.ps1"]
    ).encode()


@pytest.mark.parametrize("channel", ["stable", "main", "nightly"])
def test_static_discovery_cache_and_failure(tmp_path, monkeypatch, channel):
    from urllib.error import HTTPError

    monkeypatch.setattr(manager, "_root", lambda: tmp_path)
    current = (
        tmp_path / "versions" / (build(2, channel) if channel != "stable" else "0.6.2")
    )
    current.mkdir(parents=True)
    (tmp_path / "current").symlink_to(current)
    body = (
        json.dumps({"schema": 1, "id": build(2, channel), "sha256": "a" * 64}).encode()
        if channel != "stable"
        else sums("0.6.2")
    )
    calls = []

    def fetch(request, timeout):
        assert request.get_header("User-agent") == "CopperToys"
        url = request.full_url
        calls.append(url)
        if channel != "stable":
            assert url.startswith(
                f"https://coppertoys.chihosin.ink/channels/{channel}.json?refresh="
            )
        else:
            assert (
                url
                == f"https://github.com/{manager.REPO}/releases/latest/download/SHA256SUMS"
            )
        if isinstance(body, int):
            raise HTTPError(url, body, "unavailable", {}, None)
        return io.BytesIO(body)

    monkeypatch.setattr(manager, "urlopen", fetch)
    monkeypatch.setattr(manager.time, "sleep", lambda seconds: None)
    assert not manager._install(tmp_path, None, args(check=True))["newer"]
    assert not manager._install(tmp_path, None, args())["newer"]
    assert len(calls) == 1
    assert not manager._install(tmp_path, None, args(refresh=True))["newer"]
    assert len(calls) == 2
    cache = tmp_path / f"{channel}.index"
    manager.os.utime(cache, (0, 0))
    body = 403
    with pytest.raises(ValueError, match="403.*0.6.2|403.*(?:main|nightly)-2"):
        manager._install(tmp_path, None, args())
    assert len(calls) == 3
    body = 429
    with pytest.raises(ValueError, match="429"):
        manager._install(tmp_path, None, args(channel=channel))
    assert len(calls) == 4
    body = b"{}"
    with pytest.raises(ValueError):
        manager._install(tmp_path, None, args(refresh=True))
    assert (tmp_path / "current").resolve() == current
    assert not (tmp_path / "previous").exists()


@pytest.mark.parametrize("latest", [4, 3, 2])
def test_retired_main_archive_refreshes_and_rejects_stale_index(
    tmp_path, monkeypatch, latest
):
    from urllib.error import HTTPError

    old = build(3)
    new = build(latest)
    folder = tmp_path / "archive"
    folder.mkdir()
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("manifest.json", "{}")
    body = data.getvalue()
    digest = hashlib.sha256(body).hexdigest()
    calls = []

    def fetch(request, timeout):
        url = request.full_url
        calls.append(url)
        if url.endswith(old + ".zip"):
            raise HTTPError(url, 404, "retired", {}, None)
        if url.startswith(
            "https://coppertoys.chihosin.ink/channels/main.json?refresh="
        ):
            return io.BytesIO(
                json.dumps({"schema": 1, "id": new, "sha256": digest}).encode()
            )
        assert url.endswith(new + ".zip")
        return io.BytesIO(body)

    monkeypatch.setattr(manager, "urlopen", fetch)
    monkeypatch.setattr(manager.time, "sleep", lambda seconds: None)
    if latest == 4:
        assert (
            manager._download_current_main(tmp_path, folder, old, digest, args()) == new
        )
        assert len(calls) == 3 and (folder / "manifest.json").read_text() == "{}"
    else:
        with pytest.raises(ValueError, match="404"):
            manager._download_current_main(tmp_path, folder, old, digest, args())
        assert len(calls) == (5 if latest == 3 else 2) and not list(folder.iterdir())


def test_main_archive_recovers_during_release_replacement(tmp_path, monkeypatch):
    from urllib.error import HTTPError

    label = build(3)
    digest = "f" * 64
    downloads = []

    def download(folder, requested, expected):
        downloads.append((requested, expected))
        if len(downloads) == 1:
            try:
                raise HTTPError(
                    "https://example.invalid/asset", 404, "replacing", {}, None
                )
            except HTTPError as error:
                raise ValueError("Download failed") from error

    monkeypatch.setattr(manager, "_download_main", download)
    monkeypatch.setattr(manager, "_discover", lambda *a: (label, digest))
    monkeypatch.setattr(manager.time, "sleep", lambda seconds: None)
    assert (
        manager._download_current_main(tmp_path, tmp_path, label, digest, args())
        == label
    )
    assert downloads == [(label, digest), (label, digest)]


def test_stable_discovery_rejects_rc_and_retries_transient_errors(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(manager, "_root", lambda: tmp_path)
    replies = iter([TimeoutError(), sums("0.6.2rc1"), sums("0.6.2")])

    def fetch(url, timeout):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(reply)

    monkeypatch.setattr(manager, "urlopen", fetch)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    with pytest.raises(ValueError):
        manager._install(tmp_path, None, args(check=True))
    assert manager._install(tmp_path, None, args(check=True))["available"] == "0.6.2"


def test_nightly_identity_and_cross_channel_switch(tmp_path, monkeypatch):
    current = tmp_path / "versions" / build(100)
    current.mkdir(parents=True)
    (tmp_path / "current").symlink_to(current)
    nightly = build(1, "nightly")
    index = json.dumps({"schema": 1, "id": nightly, "sha256": "f" * 64})
    assert manager._main_index(index, "nightly") == (nightly, "f" * 64)
    with pytest.raises(ValueError):
        manager._main_index(index, "main")
    monkeypatch.setattr(manager, "_discover", lambda *a: (nightly, "f" * 64))
    result = manager._install(tmp_path, None, args(channel="nightly", check=True))
    assert result["newer"] is True and result["channel"] == "nightly"
    assert manager._identity(nightly)["channel"] == "nightly"
    monkeypatch.setattr(manager, "_plan", lambda *a: ("0.6.0", {}, {}))
    assert (
        manager._install(tmp_path, None, args(channel="stable", check=True))["newer"]
        is True
    )
