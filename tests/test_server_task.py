"""Exercise the real client boundary with independent local socket identities."""

import asyncio
import json
import os
import socket
import subprocess
from contextlib import ExitStack
from pathlib import Path

import pytest
from coppertoys import Client, EasyEDAError, _server
from coppertoys._cli import main

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Unix sockets")

ENDPOINT = "JLCEDAPro12345678"
VERSION = "4.1.140.test"


class Bridge:
    def __init__(self, stack):
        self.stack = stack
        self.shared = False
        self.private = None
        self.rows = []
        self.stops = []
        self.closes = []
        self.version = VERSION
        self.error = False
        self.windows = False
        self.owner = True
        self.on_list = None
        self.calls = []

    def bind(self):
        self.sock = self.private / (ENDPOINT + ".sock")
        listener = self.stack.enter_context(socket.socket(socket.AF_UNIX))
        listener.bind(str(self.sock))
        listener.listen(64)
        self.stack.callback(self.sock.unlink, missing_ok=True)

    def run(self, args, *, env=None, cwd=None, **kwargs):
        _, command, *options = args
        self.calls.append(args[1:])
        if command == "open" and options == ["--help"]:
            return subprocess.CompletedProcess(args, 0, "--mode", "")
        if command == "mode" and options == ["query", "--help"]:
            return subprocess.CompletedProcess(args, 0, "--session", "")
        if command == "--help":
            return subprocess.CompletedProcess(args, 0, f"JLCEDA Pro {VERSION}", "")
        folder = Path(env["TMPDIR"]) if env is not None else None
        if command == "doctor":
            connected = (
                self.shared
                if folder is None
                else (folder / (ENDPOINT + ".sock")).exists()
            )
            value = {
                "endpoint": ENDPOINT,
                "connected": connected,
                "versionMatch": connected,
                "bridgeVersion": self.version,
            }
        elif command == "open":
            if not self.shared and self.private is None:
                assert folder and folder == Path(cwd)
                self.private = folder
                self.bind()
            assert folder == self.private
            if self.error:
                raise EasyEDAError("BRIDGE_NOT_READY", "failed startup")
            number = len(self.rows) + 1
            value = {
                "sessionId": str(number),
                "renderId": number,
                "origin": "cli",
                "path": options[1],
                "headless": True,
                "status": "alive",
            }
            self.rows.append(value)
        elif command == "mode" and options[:2] == ["query", "--session"]:
            value = {"sessionId": options[2], "status": "alive", "mode": "HALF_OFFLINE"}
        elif command == "session" and options == ["list"]:
            if self.on_list:
                self.on_list()
            value = self.rows
        elif command == "session" and options[0] == "close":
            session = options[2]
            self.closes.append(session)
            value = next(row for row in self.rows if row["sessionId"] == session)
            value["status"] = "closed"
        elif command == "stop":
            assert folder and folder != self.private
            assert (folder / self.sock.name).samefile(self.sock)
            self.stops.append(folder)
            self.sock.unlink()
            value = "stopping"
        else:
            pytest.fail(str(args))
        return subprocess.CompletedProcess(
            args, 0, json.dumps({"ok": True, "value": value}), ""
        )


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    with ExitStack() as stack:
        b = Bridge(stack)
        monkeypatch.setenv("COPPERTOYS_STATE_DIR", str(tmp_path / "state"))
        monkeypatch.setattr(subprocess, "run", b.run)
        monkeypatch.setattr(_server, "_SUPPORTED", True)
        monkeypatch.setattr(_server, "_ROOT", "/tmp")
        monkeypatch.setattr(_server, "_peer_pid", lambda path: 321)
        monkeypatch.setattr(
            _server,
            "_launched_here",
            lambda pid, directory: b.owner and directory == b.private,
        )
        monkeypatch.setattr(_server, "_no_windows", lambda pid: not b.windows)
        exe = tmp_path / "pro"
        exe.touch(mode=0o700)
        b.client = Client(exe)
        b.project = tmp_path / "sample.eprj3"
        b.project.touch()
        yield b
    if b.private and b.private.exists():
        b.private.rmdir()


@pytest.mark.parametrize(
    "error", [None, RuntimeError, KeyboardInterrupt, asyncio.CancelledError]
)
def test_task_finishes_once(bridge, error):
    original = os.getenv("TMPDIR")
    with ExitStack() as stack:
        if error:
            stack.enter_context(pytest.raises(error))
        with bridge.client.task() as task:
            first = task.open_project(bridge.project)
            task.open_project(bridge.project)
            task.close_project(first["session"])
            assert not bridge.stops and os.getenv("TMPDIR") == original
            if error:
                raise error()
    assert bridge.closes == ["1", "2"]
    assert len(bridge.stops) == 1
    assert not bridge.private.exists() and not bridge.stops[0].exists()


def test_already_running_even_if_idle(bridge):
    bridge.shared = True
    with bridge.client.task() as task:
        task.open_project(bridge.project)
    assert bridge.closes == ["1"]
    assert not bridge.stops and bridge.private is None


@pytest.mark.parametrize("shared", [False, True])
def test_failure_before_a_session_is_returned(bridge, shared, tmp_path):
    bridge.shared = shared
    bridge.error = True
    with (
        pytest.raises(EasyEDAError, match="failed startup") as caught,
        bridge.client.task() as task,
    ):
        task.open_project(bridge.project)
    assert caught.value.code == "BRIDGE_NOT_READY"
    assert caught.value.desktop_context == {
        "stage": "open",
        "bridge": "borrowed" if shared else "private",
        "attempts": 1,
        "session_acquired": False,
        "cleanup": "no_owned_session",
    }
    assert not bridge.closes and len(bridge.stops) == int(not shared)
    assert not list((tmp_path / "state").rglob("*.json"))


def test_failed_private_preparation_never_issues_open(bridge, monkeypatch):
    def run(args, **kwargs):
        if args[1] == "doctor" and kwargs.get("env") is not None:
            bridge.private = Path(kwargs["env"]["TMPDIR"])
            raise EasyEDAError("BRIDGE_NOT_READY", "private endpoint unavailable")
        return bridge.run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(EasyEDAError) as caught, bridge.client.task() as task:
        task.open_project(bridge.project)
    assert caught.value.code == "BRIDGE_NOT_READY"
    assert caught.value.desktop_context == {
        "stage": "launch",
        "bridge": "private",
        "attempts": 0,
        "session_acquired": False,
        "cleanup": "no_owned_session",
    }
    assert not bridge.private.exists() and not bridge.closes and not bridge.stops
    assert not any(cmd[:2] == ["open", "--path"] for cmd in bridge.calls)


def test_partial_acquisition_never_reports_complete_cleanup(bridge):
    bridge.shared = True
    with pytest.raises(EasyEDAError) as caught, bridge.client.task() as task:
        task.open_project(bridge.project)
        bridge.error = True
        task.open_project(bridge.project)
    assert caught.value.desktop_context == {
        "stage": "open",
        "bridge": "borrowed",
        "attempts": 2,
        "session_acquired": True,
        "cleanup": "unknown",
    }
    assert bridge.closes == ["1"] and not bridge.stops


@pytest.mark.parametrize("cancel", [False, True])
def test_unconfirmed_open_leaves_unclaimed_session_alone(
    bridge, monkeypatch, tmp_path, cancel
):
    def run(args, **kwargs):
        result = bridge.run(args, **kwargs)
        if args[1:3] == ["open", "--path"]:
            if cancel:
                raise asyncio.CancelledError
            result.stdout = json.dumps({"ok": True, "value": {}})
        return result

    monkeypatch.setattr(subprocess, "run", run)
    expected = asyncio.CancelledError if cancel else EasyEDAError
    with pytest.raises(expected) as caught, bridge.client.task() as task:
        task.open_project(bridge.project)
    if not cancel:
        assert caught.value.code == "INVALID_SESSION"
        assert caught.value.desktop_context["stage"] == "identity"
        assert not caught.value.desktop_context["session_acquired"]
    assert not bridge.stops and not bridge.closes
    assert bridge.rows[0]["status"] == "alive" and bridge.sock.exists()
    assert not list((tmp_path / "state").rglob("*.json"))


@pytest.mark.parametrize(
    "change",
    [
        "agent",
        "user",
        "visible",
        "history",
        "broken",
        "windows",
        "version",
        "replaced",
        "owner",
        "unknown",
    ],
)
def test_skip_if_unverified(bridge, change):
    with bridge.client.task() as task:
        opened = task.open_project(bridge.project)
        task.close_project(opened["session"])
        if change in ("agent", "user", "visible", "history"):
            bridge.rows.append(
                dict(
                    bridge.rows[0],
                    sessionId="45",
                    renderId=45,
                    status="closed" if change == "history" else "alive",
                    headless=change != "visible",
                    origin="user" if change == "user" else "cli",
                )
            )
        elif change == "broken":
            bridge.rows = [{"status": "closed"}]
        elif change == "version":
            bridge.version = "changed"
        elif change == "windows":
            bridge.windows = True
        elif change == "replaced":
            bridge.sock.unlink()
            bridge.bind()
        elif change == "owner":
            bridge.owner = False
        elif change == "unknown":
            bridge.rows = None
    assert not bridge.stops and bridge.closes == ["1"]


@pytest.mark.parametrize("shared", [False, True])
def test_cli_failure_still_cleans_up(bridge, capsys, shared):
    bridge.shared = shared
    bridge.error = True
    bridge.calls.clear()
    assert (
        main(
            [
                "--client",
                str(bridge.client._desktop.path),
                "circuit",
                "create",
                "--name",
                "Sample",
            ]
        )
        == 1
    )
    error = json.loads(capsys.readouterr().out)["error"]
    assert error["code"] == "BRIDGE_NOT_READY"
    assert error["diagnostics"] == {
        "stage": "open",
        "bridge": "borrowed" if shared else "private",
        "attempts": 1,
        "session_acquired": False,
        "cleanup": "no_owned_session",
    }
    assert len(bridge.stops) == int(not shared)
    assert sum(cmd[:2] == ["open", "--path"] for cmd in bridge.calls) == 1
    assert len(bridge.calls) == (10 if shared else 14)


def test_portable_context_never_copies_project_data():
    error = EasyEDAError("INVALID_RESPONSE", "private message")
    error.diagnostics = {
        "path": "/private/project",
        "session": "42",
        "page": "private",
        "consistency": {"private": {}},
        "stage": "consistency",
        "bridge": ENDPOINT,
        "attempts": True,
        "session_acquired": "42",
        "cleanup": "private",
    }
    assert error.desktop_context == {"stage": "consistency"}
    error.desktop_context.clear()
    assert error.diagnostics["stage"] == "consistency"


def test_cleanup_error_is_reported_when_task_succeeds(bridge, monkeypatch):
    def run(args, **kwargs):
        if args[1:3] == ["session", "close"]:
            raise EasyEDAError("CLIENT_TIMEOUT", "close timed out")
        return bridge.run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(EasyEDAError) as caught, bridge.client.task() as task:
        task.open_project(bridge.project)
    assert caught.value.code == "CLIENT_TIMEOUT"
    assert caught.value.desktop_context["stage"] == "close"
    assert caught.value.desktop_context["cleanup"] == "failed"
    assert not bridge.stops and bridge.rows[0]["status"] == "alive"


@pytest.mark.parametrize("cancel", [False, True])
def test_circuit_preserves_primary_failure_on_lost_ownership(
    bridge, monkeypatch, tmp_path, cancel
):
    from coppertoys.circuit import create_circuit_project

    primary = (
        asyncio.CancelledError()
        if cancel
        else EasyEDAError("CLIENT_TIMEOUT", "inspect failed")
    )

    def run(args, **kwargs):
        if args[1] == "invoke":
            bridge.rows[0]["origin"] = "user"
            raise primary
        return bridge.run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(type(primary)) as caught, bridge.client.task() as task:
        create_circuit_project(task, "Sample", directory=tmp_path)
    assert caught.value is primary
    assert "cleanup failed" in primary.__notes__[0]
    if not cancel:
        assert primary.desktop_context == {
            "stage": "invoke",
            "bridge": "private",
            "attempts": 1,
            "session_acquired": True,
            "cleanup": "failed",
        }
    assert not bridge.stops and not bridge.closes
    assert len(list((tmp_path / "state").rglob("*.json"))) == 1
    assert not (tmp_path / "Sample").exists()


@pytest.mark.parametrize("change", ["agent", "rebind", "probe_error", "pid"])
def test_change_at_final_check(bridge, change, monkeypatch):
    count = 0

    def late_change():
        nonlocal count
        count += 1
        if count == 2:
            if change == "agent":
                bridge.rows.append(dict(bridge.rows[0], sessionId="99", status="alive"))
            elif change == "rebind":
                bridge.sock.unlink()
                bridge.bind()
            elif change == "pid":
                monkeypatch.setattr(_server, "_peer_pid", lambda path: 999)
            else:
                raise EasyEDAError("CLIENT_TIMEOUT", "no session list")

    with bridge.client.task() as task:
        task.close_project(task.open_project(bridge.project)["session"])
        bridge.on_list = late_change
    assert count == 2 and not bridge.stops


def test_other_task_receipt_and_shared_service_survive(bridge):
    bridge.shared = True
    with bridge.client.task() as first:
        one = first.open_project(bridge.project)["session"]
        with bridge.client.task() as second:
            two = second.open_project(bridge.project)["session"]
            with pytest.raises(EasyEDAError, match="another task"):
                second.close_project(one)
        assert (
            bridge.closes == [two] and first.owned_project_path(one) == bridge.project
        )
    assert bridge.closes == [two, one] and not bridge.stops


def test_changed_session_does_not_mask_cancellation(bridge):
    with pytest.raises(KeyboardInterrupt) as caught, bridge.client.task() as task:
        task.open_project(bridge.project)
        bridge.rows[0]["origin"] = "user"
        raise KeyboardInterrupt
    assert "cleanup failed" in caught.value.__notes__[0]
    assert not bridge.closes and not bridge.stops


def test_fork_cannot_clean_up_its_parent(bridge, monkeypatch):
    with bridge.client.task() as task:
        task.open_project(bridge.project)
        pid = os.getpid()
        monkeypatch.setattr(os, "getpid", lambda: pid + 1)
    assert not bridge.closes and not bridge.stops


def test_server_replaced_before_session_cleanup(bridge):
    with (
        pytest.raises(EasyEDAError, match="bridge changed") as caught,
        bridge.client.task() as task,
    ):
        task.open_project(bridge.project)
        bridge.sock.unlink()
        bridge.bind()
    assert not bridge.closes and not bridge.stops
    assert caught.value.code == "BRIDGE_CHANGED"
    assert caught.value.desktop_context["stage"] == "identity"
    assert caught.value.desktop_context["cleanup"] == "failed"


def test_borrowed_server_is_never_stopped_on_a_probe_failure(bridge):
    bridge.shared = True
    with bridge.client.task() as task:
        task.close_project(task.open_project(bridge.project)["session"])
        bridge.on_list = pytest.fail
    assert not bridge.stops


def test_inconclusive_launch_cannot_be_claimed_later(bridge):
    bridge.owner = False
    with bridge.client.task() as task:
        task.open_project(bridge.project)
        bridge.owner = True
    assert bridge.closes == ["1"] and not bridge.stops


def test_short_lived_foreign_session_vetoes_stop(bridge):
    with bridge.client.task() as task:
        task.open_project(bridge.project)
        bridge.rows.append(dict(bridge.rows[0], sessionId="20", renderId=20))
        assert len(task.list_sessions()["sessions"]) == 2
        bridge.rows.pop()
    assert bridge.closes == ["1"] and not bridge.stops


def test_unavailable_window_probe_leaves_server_running(bridge, monkeypatch):
    def unavailable(pid):
        raise subprocess.TimeoutExpired("window list", 5)

    monkeypatch.setattr(_server, "_no_windows", unavailable)
    with bridge.client.task() as task:
        task.open_project(bridge.project)
    assert bridge.closes == ["1"] and not bridge.stops


def test_unavailable_hardlink_never_falls_back_to_launch_endpoint(bridge, monkeypatch):
    def unavailable(*args, **kwargs):
        raise OSError("unsupported")

    monkeypatch.setattr(os, "link", unavailable)
    with bridge.client.task() as task:
        task.open_project(bridge.project)
    assert bridge.closes == ["1"] and not bridge.stops


def test_task_will_not_destroy_a_shared_render(bridge):
    with (
        pytest.raises(EasyEDAError, match="ownership record"),
        bridge.client.task() as task,
    ):
        task.open_project(bridge.project)
        bridge.rows.append(
            dict(bridge.rows[0], sessionId="20", origin="user", headless=False)
        )
    assert not bridge.closes and not bridge.stops


@pytest.mark.parametrize("shared", [False, True])
def test_failed_bridge_open_cannot_claim_late_session(bridge, monkeypatch, shared):
    bridge.shared = shared

    def run(args, **kwargs):
        result = bridge.run(args, **kwargs)
        if args[1:3] == ["open", "--path"]:
            raise EasyEDAError("BRIDGE_NOT_READY", "command space missing")
        return result

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(EasyEDAError) as caught, bridge.client.task() as task:
        task.open_project(bridge.project)
    assert caught.value.code == "BRIDGE_NOT_READY"
    assert caught.value.desktop_context["stage"] == "open"
    assert not caught.value.desktop_context["session_acquired"]
    assert sum(cmd[:2] == ["open", "--path"] for cmd in bridge.calls) == 1
    assert bridge.rows[0]["status"] == "alive"
    assert not bridge.closes and not bridge.stops
