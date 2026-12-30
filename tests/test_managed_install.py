"""Focused tests for the managed release channel and Skill ownership."""

import io
import json

import pytest
from coppertoys import _manage
from coppertoys._cli import main


def test_public_release_selection(monkeypatch):
    releases = [
        {"tag_name": tag, "draft": draft, "prerelease": pre}
        for tag, draft, pre in [
            ("v1.0.0", True, False),
            ("v0.6.1rc10", False, True),
            ("v0.6.1rc9", False, True),
            ("v0.6.0", False, False),
            ("v0.6.0rc3", False, True),
        ]
    ]
    monkeypatch.setattr(
        _manage, "urlopen", lambda *a, **kw: io.BytesIO(json.dumps(releases).encode())
    )
    assert _manage._latest(False) == "0.6.0"
    assert _manage._latest(True) == "0.6.1rc10"


def test_skill_leaves_unrelated_links_untouched(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    target = tmp_path / ".agents/skills/coppertoys"
    assert main(["skill", "install"]) == 0
    assert (target / "SKILL.md").is_file()
    target.unlink()
    target.symlink_to(tmp_path / "other")
    assert main(["skill", "install"]) == 1
    assert main(["skill", "uninstall"]) == 1
    assert target.readlink() == tmp_path / "other"


def _managed(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = _manage._root()
    root.mkdir(parents=True)
    (root / ".coppertoys-v1").touch()
    monkeypatch.setattr(_manage, "_active", lambda folder: folder == root)
    return root


def test_shared_skill_and_solver_lifecycle(tmp_path, monkeypatch):
    from coppertoys import _optional

    root = _managed(tmp_path, monkeypatch)
    (root / "current").mkdir()
    assert main(["skill", "install"]) == 0
    skill = tmp_path / ".agents/skills/coppertoys"
    assert skill.samefile(root / "current/skill")
    wrapper = tmp_path / "openems-python"
    wrapper.write_text("""#!/bin/sh
echo '{"openEMS":"0.37.0","CSXCAD":"0.7.0"}'
""")
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    for _ in range(2):
        assert main(["install", "openems"]) == 0
    assert json.loads((root / "openems/python.json").read_text()) == str(wrapper)
    assert main(["install", "openems", "--python", "/missing"]) == 1
    assert main(["uninstall", "openems"]) == 1
    assert main(["uninstall", "openems", "--yes"]) == 0
    assert wrapper.is_file() and skill.exists() and not (root / "openems").exists()

    def broken(root, folder, work, deps):
        (folder / "partial").touch()
        raise ValueError("build failed")

    monkeypatch.setattr(_optional, "_build_solver", broken)
    assert main(["install", "openems", "--build"]) == 1
    assert not (root / "openems").exists()
    assert main(["install", "openems", "--python", "/missing"]) == 1
    assert not (root / "openems").exists()


def test_pro_download_verification_and_removal(tmp_path, monkeypatch):
    from coppertoys import _desktop, _optional

    root = _managed(tmp_path, monkeypatch)
    monkeypatch.setattr(_optional, "installed_clients", list)
    monkeypatch.setattr(_optional, "urlopen", lambda *a, **kw: io.BytesIO(b"corrupt"))
    monkeypatch.setattr(_optional.platform, "machine", lambda: "x86_64")
    assert main(["install", "easyeda"]) == 1
    assert not (root / "easyeda").exists()

    def fetch(folder, work, edition):
        assert edition == "mainland"
        exe = folder / "lceda-pro"
        exe.write_text("#!/bin/sh\necho 'JLCEDA Pro 4.1.128.test'\n")
        exe.chmod(0o755)
        return exe

    monkeypatch.setattr(_optional, "_fetch_client", fetch)
    assert main(["install", "easyeda", "--edition", "mainland"]) == 0
    client = root / "easyeda/lceda-pro"
    assert client.resolve() in _desktop.installed_clients()
    assert main(["--client", str(client), "install", "easyeda"]) == 0
    assert main(["uninstall", "easyeda", "--yes"]) == 0
    assert not client.exists()
    (root / "easyeda").symlink_to(tmp_path)
    assert main(["uninstall", "easyeda", "--yes"]) == 1
    assert (root / "easyeda").is_symlink()


def test_linux_arm_without_gmsh_wheel(tmp_path, monkeypatch):
    from argparse import Namespace

    names = [
        name.replace("-", "_") + "-0.6.0-py3-none-any.whl" for name in _manage.WHEELS
    ]
    (tmp_path / "SHA256SUMS").write_text(
        "".join("a" * 64 + "  " + n + "\n" for n in [*names, "constraints.txt"])
    )
    for arm, extra in [(True, ""), (False, "[solver]")]:
        monkeypatch.setattr(_manage, "_linux_arm", lambda arm=arm: arm)
        _, selected, _ = _manage._plan(Namespace(from_dir=tmp_path, version=None))
        assert selected["coppertoys_kitherm-0.6.0-py3-none-any.whl"] == extra


def test_doctor_all_reports_both_failures(tmp_path, monkeypatch, capsys):
    from coppertoys import _desktop

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(_desktop, "installed_clients", list)
    assert main(["doctor", "--all"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert set(result["tools"]) == {"openems", "easyeda"}
    assert all(tool["status"] == "unavailable" for tool in result["tools"].values())
    assert not _manage._root().exists()


def test_local_feedback_has_no_project_or_account_data(tmp_path, monkeypatch, capsys):
    import socket
    import subprocess

    def forbidden(*args, **kwargs):
        raise AssertionError("Feedback must stay local")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setenv("GITHUB_TOKEN", "secret-value")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "customer.eprj3").write_text("confidential")
    for kind, form, heading in (
        ("missing", "feature_request", "Acceptance example"),
        ("usability", "usability", "Where it gets difficult"),
        ("bug", "bug_report", "Steps to reproduce"),
    ):
        assert main(["feedback", kind]) == 0
        raw = capsys.readouterr().out
        report = json.loads(raw)
        assert report["status"] == "local_draft"
        assert report["form"] == (
            f"https://github.com/chihosin/coppertoys/issues/new?template={form}.yml"
        )
        assert heading in report["body"] and "Python " in report["body"]
        for private in (
            str(tmp_path),
            "secret-value",
            "confidential",
            "customer.eprj3",
        ):
            assert private not in raw


def test_windows_layout_and_installer_checksum_guard(tmp_path, monkeypatch):
    from argparse import Namespace

    import pytest

    monkeypatch.setattr(_manage, "WINDOWS", True)
    assert _manage._executable(tmp_path, "python") == tmp_path / "Scripts/python.exe"
    assert not list(_manage._commands(tmp_path))
    names = [p.replace("-", "_") + "-0.6.0-py3-none-any.whl" for p in _manage.WHEELS]
    manifest = tmp_path / "SHA256SUMS"
    manifest.write_text(
        "".join("a" * 64 + "  " + n + "\n" for n in [*names, "constraints.txt"])
    )
    args = Namespace(from_dir=tmp_path, version=None)
    with pytest.raises(ValueError, match="Windows"):
        _manage._plan(args)
    manifest.write_text(manifest.read_text() + "a" * 64 + "  install.ps1\n")
    assert _manage._plan(args)[0] == "0.6.0"


def test_windows_native_tools_require_existing_runtimes(tmp_path, monkeypatch):
    from coppertoys import _optional

    root = _managed(tmp_path, monkeypatch)
    monkeypatch.setattr(_optional, "WINDOWS", True)
    monkeypatch.setattr(_optional, "installed_clients", list)
    monkeypatch.setenv("PATH", "")
    assert main(["install", "easyeda"]) == 1
    assert main(["install", "openems", "--build"]) == 1
    assert not (root / "easyeda").exists()
    assert not (root / "openems").exists()
    interpreter = tmp_path / "solver tools/python.exe"
    monkeypatch.setattr(
        _optional, "_probe_solver", lambda python: {"python": str(python)}
    )
    assert main(["install", "openems", "--python", str(interpreter)]) == 0
    assert _optional._solver(root, check=True)["python"] == str(interpreter)


def test_mac_openems_preflight_never_downloads(tmp_path, monkeypatch, capsys):
    from coppertoys import _openems_deps as deps
    from coppertoys import _optional

    root = _managed(tmp_path, monkeypatch)
    monkeypatch.setattr(deps, "_manager", lambda: "brew")
    monkeypatch.setattr(
        deps, "_packages", lambda manager: {"cmake", "boost", "vtk", "cgal"}
    )
    monkeypatch.setattr(
        deps.subprocess, "check_output", lambda *a, **kw: "/opt/homebrew\n"
    )
    monkeypatch.delenv("HDF5_ROOT", raising=False)
    monkeypatch.setattr(deps.sys, "stdin", io.StringIO("yes\n"))

    def probe(*args, **kwargs):
        cmd = args[0]
        assert cmd[0] == "cmake"
        assert (
            "find_package(HDF5 COMPONENTS C HL"
            in (cmd[2] / "CMakeLists.txt").read_text()
        )
        assert cmd[-1].endswith(";/opt/homebrew/opt/hdf5;/opt/homebrew")
        return deps.subprocess.CompletedProcess(cmd, 0, stdout="-- Missing: HDF5\n")

    def unexpected(*args):
        raise AssertionError("Unexpected download")

    monkeypatch.setattr(deps.subprocess, "run", probe)
    monkeypatch.setattr(_optional, "_source", unexpected)
    for flags in (["--check-deps"], ["--build"], ["--build", "--no-install-deps"]):
        assert main(["install", "openems", *flags]) == 1
        message = json.loads(capsys.readouterr().out)["error"]["message"]
        assert "brew install hdf5" in message and "HDF5_ROOT" in message
        assert not (root / "openems").exists()
    assert deps.sys.stdin.tell() == 0
    monkeypatch.setenv("HDF5_ROOT", "/custom/HDF5 root")
    assert deps._paths(root, "brew").endswith(";/custom/HDF5 root;/opt/homebrew")


def test_brew_approval_and_recheck(tmp_path, monkeypatch):
    import pytest
    from coppertoys import _openems_deps as deps

    monkeypatch.setattr(deps, "_manager", lambda: "brew")
    monkeypatch.setattr(deps, "_paths", lambda *args: "paths")
    monkeypatch.setattr(deps, "_packages", lambda manager: set())
    results = iter([["HDF5"], ["HDF5"], []])
    monkeypatch.setattr(deps, "_probe", lambda paths: next(results))
    calls = []
    monkeypatch.setattr(deps.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    answers = io.StringIO("\nyes\n")
    monkeypatch.setattr(answers, "isatty", lambda: True)
    monkeypatch.setattr(deps.sys, "stdin", answers)
    monkeypatch.setattr(deps.sys.stderr, "isatty", lambda: True)
    with pytest.raises(ValueError, match="declined"):
        deps.prepare(tmp_path, "ask")
    assert not calls
    assert deps.prepare(tmp_path, "ask") == "paths"
    assert calls == [["brew", "install", "hdf5"]]


def test_linux_explicit_deps_rechecked_before_build(tmp_path, monkeypatch, capsys):
    from coppertoys import _openems_deps as deps

    root = _managed(tmp_path, monkeypatch)
    monkeypatch.setattr(deps.sys, "platform", "linux")
    monkeypatch.setattr(
        deps.platform, "freedesktop_os_release", lambda: {"ID": "debian"}
    )
    monkeypatch.setattr(deps.shutil, "which", lambda name: name)
    monkeypatch.setattr(deps.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(deps.sys, "stdin", io.StringIO())
    monkeypatch.setattr(deps, "_probe", lambda paths: ["VTK", "TinyXML"])
    monkeypatch.setattr(
        deps.subprocess,
        "check_output",
        lambda *a, **kw: "libvtk9-dev installed\nlibtinyxml-dev config-files\n",
    )
    calls = []
    monkeypatch.setattr(deps.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    assert main(["install", "openems", "--build", "--install-deps"]) == 1
    assert "Still unavailable" in capsys.readouterr().out
    assert calls == [
        ["sudo", "-n", "apt-get", "update"],
        [
            "sudo",
            "-n",
            "apt-get",
            "install",
            "-y",
            "--no-remove",
            "--no-install-recommends",
            "libtinyxml-dev",
        ],
    ]
    assert not (root / "openems").exists()


def test_manual_linux_build_and_check_only(tmp_path, monkeypatch, capsys):
    from coppertoys import _openems_deps as deps

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(deps.sys, "platform", "linux")
    monkeypatch.setattr(
        deps.platform, "freedesktop_os_release", lambda: {"ID": "other"}
    )
    monkeypatch.setattr(deps, "_probe", lambda paths: ["CGAL"])
    assert main(["install", "openems", "--check-deps"]) == 1
    assert "CGAL" in capsys.readouterr().out
    monkeypatch.setattr(deps, "_probe", lambda paths: [])
    assert main(["install", "openems", "--check-deps"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ready"
    assert not _manage._root().exists()


@pytest.mark.parametrize("destination", ["codex", "claude", "custom"])
def test_install_both_skills(tmp_path, monkeypatch, capsys, destination):
    from coppertoys import skill_path

    monkeypatch.setenv("HOME", str(tmp_path))
    flags, folder = {
        "codex": ([], tmp_path / ".agents/skills"),
        "claude": (["--agent", "claude"], tmp_path / ".claude/skills"),
        "custom": (["--dir", str(tmp_path / "my skills")], tmp_path / "my skills"),
    }[destination]
    entries = [folder / name for name in ("coppertoys", "coppertoys-help")]
    assert main(["skill", "install", *flags]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["path"] == str(entries[0]) and result["status"] == "linked"
    assert result["paths"] == {p.name: str(p) for p in entries}
    for p in entries:
        assert (p / "SKILL.md").samefile(skill_path(name=p.name))
    before = [p.lstat() for p in entries]
    assert main(["skill", "install", *flags]) == 0
    assert [p.lstat() for p in entries] == before


def test_independent_skill_destinations(tmp_path, monkeypatch, capsys):
    from coppertoys import skill_path

    monkeypatch.setenv("HOME", str(tmp_path))
    default = tmp_path / ".agents/skills"
    assert main(["skill", "install", "--name", "coppertoys"]) == 0
    capsys.readouterr()
    for flags, folder in [
        ([], default),
        (["--agent", "claude"], tmp_path / ".claude/skills"),
        (["--dir", str(tmp_path / "my skills")], tmp_path / "my skills"),
    ]:
        opts = ["--name", "coppertoys-help", *flags]
        entry = folder / "coppertoys-help"
        assert main(["skill", "status", *opts]) == 0
        assert json.loads(capsys.readouterr().out)["status"] == "absent"
        assert not entry.exists()
        assert main(["skill", "install", *opts]) == 0
        assert (entry / "SKILL.md").samefile(skill_path(name="coppertoys-help"))
        before = entry.lstat()
        assert main(["skill", "install", *opts]) == 0
        assert entry.lstat() == before
        capsys.readouterr()
        assert main(["skill", "status", *opts]) == 0
        assert json.loads(capsys.readouterr().out)["status"] == "linked"
        assert main(["skill", "uninstall", *opts]) == 0
        assert not entry.is_symlink() and not entry.exists()
        assert (default / "coppertoys/SKILL.md").samefile(skill_path())
        capsys.readouterr()


def test_help_respects_conflicts_and_legacy(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    legacy = tmp_path / ".codex/skills/coppertoys-help"
    legacy.mkdir(parents=True)
    opts = ["--name", "coppertoys-help"]
    assert main(["skill", "install", *opts]) == 1
    assert main(["skill", "install"]) == 1
    primary = tmp_path / ".agents/skills/coppertoys"
    assert not primary.is_symlink()
    assert main(["skill", "install", "--name", "coppertoys"]) == 0
    legacy.rmdir()
    link = tmp_path / ".agents/skills/coppertoys-help"
    link.write_text("mine")
    assert main(["skill", "install"]) == 1
    assert (primary / "SKILL.md").is_file()
    for action in ("install", "uninstall"):
        assert main(["skill", action, *opts]) == 1
        assert link.read_text() == "mine"


def test_help_switch_and_retirement(tmp_path, monkeypatch):
    root = _managed(tmp_path, monkeypatch)
    versions = root / "versions"
    old, active, new = [versions / n for n in ("0.6.0", "0.6.1", "0.6.2")]
    for folder in (old, new):
        (folder / "skill").mkdir(parents=True)
    active.mkdir()
    (root / "current").symlink_to(active)
    (root / "previous").symlink_to(old)
    opts = ["--name", "coppertoys-help"]
    assert main(["skill", "install", "--name", "coppertoys"]) == 0
    assert main(["skill", "status", *opts]) == 0
    assert not (active / "skill-help").exists()
    assert main(["skill", "install"]) == 0
    assert main(["skill", "install", *opts, "--agent", "claude"]) == 0
    links = [tmp_path / d / "skills/coppertoys-help" for d in (".agents", ".claude")]
    assert all((p / "SKILL.md").is_file() for p in links)
    (new / "skill-help").mkdir()
    (new / "skill-help/SKILL.md").write_text("next")
    _manage._switch(root, new, active)
    assert all((p / "SKILL.md").read_text() == "next" for p in links)
    registry = root / "skills.json"
    before = registry.read_bytes()

    def fail_registry(*args):
        raise OSError("read-only registry")

    with monkeypatch.context() as patch:
        patch.setattr(_manage, "_save_skills", fail_registry)
        assert main(["skill", "uninstall", *opts]) == 1
        with pytest.raises(OSError):
            _manage._switch(root, old, new)
        assert all(p.samefile(new / "skill-help") for p in links)
        assert registry.read_bytes() == before
        assert (root / "current").resolve() == new

    replace = _manage._replace

    def fail_current(path, source):
        if path == root / "current":
            raise OSError("busy")
        replace(path, source)

    with monkeypatch.context() as patch:
        patch.setattr(_manage, "_replace", fail_current)
        with pytest.raises(OSError):
            _manage._switch(root, old, new)
    assert (root / "current").resolve() == new
    assert (root / "previous").resolve() == active
    assert registry.read_bytes() == before
    assert all(p.samefile(new / "skill-help") for p in links)
    links[0].unlink()
    links[0].symlink_to(tmp_path / "foreign")
    with pytest.raises(ValueError):
        _manage._switch(root, old, new)
    assert links[0].readlink() == tmp_path / "foreign"
    assert links[1].samefile(new / "skill-help")
    assert registry.read_bytes() == before
    links[0].unlink()
    result = _manage._switch(root, old, new)
    assert str(links[1]) in result["retiredSkills"]
    assert all(not p.is_symlink() for p in links)
    assert json.loads(registry.read_text()) == [
        str(tmp_path / ".agents/skills/coppertoys")
    ]
    _manage._switch(root, new, old)
    assert all(not p.is_symlink() for p in links)
    assert (tmp_path / ".agents/skills/coppertoys").samefile(new / "skill")


def test_managed_help_failed_registration_and_suite_cleanup(tmp_path, monkeypatch):
    root = _managed(tmp_path, monkeypatch)
    (root / "current").mkdir()
    opts = ["--name", "coppertoys-help"]
    link = tmp_path / ".agents/skills/coppertoys-help"
    alias = root / "current/skill-help"
    with monkeypatch.context() as patch:

        def fail_registry(*args):
            raise OSError("busy")

        patch.setattr(_manage, "_save_skills", fail_registry)
        assert main(["skill", "install"]) == 1
        assert not link.with_name("coppertoys").is_symlink()
        assert not link.is_symlink() and not alias.is_symlink()
    assert main(["skill", "install", *opts]) == 0
    assert main(["skill", "install", *opts, "--agent", "claude"]) == 0
    link.unlink()
    link.symlink_to(tmp_path / "mine")
    assert main(["uninstall", "--yes"]) == 0
    assert link.readlink() == tmp_path / "mine"
    assert not (tmp_path / ".claude/skills/coppertoys-help").is_symlink()


@pytest.mark.parametrize(
    "name,alias", [("coppertoys", "skill"), ("coppertoys-help", "skill-help")]
)
def test_install_repairs_missing_alias_but_preserves_replacement(
    tmp_path, monkeypatch, capsys, name, alias
):
    from coppertoys import skill_path

    root = _managed(tmp_path, monkeypatch)
    (root / "current").mkdir()
    internal = root / "current" / alias
    public = tmp_path / ".agents/skills" / name
    public.parent.mkdir(parents=True)
    public.symlink_to(internal)
    assert main(["skill", "status", "--name", name]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "conflict"
    assert not internal.exists()
    assert main(["skill", "install"]) == 0
    assert (public / "SKILL.md").samefile(skill_path(name=name))
    internal.unlink()
    internal.mkdir()
    (internal / "SKILL.md").write_text("foreign")
    assert main(["skill", "install"]) == 1
    assert (public / "SKILL.md").read_text() == "foreign"


def test_registration_failure_keeps_replaced_destination(tmp_path, monkeypatch):
    root = _managed(tmp_path, monkeypatch)
    (root / "current").mkdir()
    entry = tmp_path / ".agents/skills/coppertoys-help"

    def replace_link(*args):
        entry.unlink()
        entry.write_text("mine")
        raise OSError("registration interrupted")

    monkeypatch.setattr(_manage, "_save_skills", replace_link)
    assert main(["skill", "install"]) == 1
    assert entry.is_file() and entry.read_text() == "mine"
    assert not entry.with_name("coppertoys").is_symlink()
    assert not (root / "skills.json").exists()
