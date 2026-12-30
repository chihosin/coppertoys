"""Exercise the installed CLI in the disposable profile created by verify-managed."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def executable(name):
    if os.name == "nt":
        return (
            Path.home()
            / ".local/share/coppertoys/managed/current/commands"
            / (name + ".exe")
        )
    return Path.home() / ".local/bin" / name


def cli(*args):
    result = subprocess.run(
        [executable("coppertoys"), *args],
        stdout=subprocess.PIPE,
        check=False,
        timeout=180,
    )
    assert result.returncode == 0, (args, result.stdout)
    return json.loads(result.stdout)


def check(channel, commit=None, *, check_help=True):
    state = cli("status")
    assert state["managed"] and state["channel"] == channel, state
    assert cli("skill", "status")["status"] == "linked"
    linked = Path.home() / ".agents/skills/coppertoys"
    assert (linked / "SKILL.md").samefile(cli("skill", "path")["path"])
    if check_help:
        opts = ("--name", "coppertoys-help")
        assert cli("skill", "status", *opts)["status"] == "linked"
        entry = linked.with_name("coppertoys-help") / "SKILL.md"
        assert entry.samefile(cli("skill", "path", *opts)["path"])
    info = json.loads(subprocess.check_output([executable("ctc"), "--build-info"]))
    assert info["channel"] == channel
    if commit:
        assert info["commit"] == state["commit"] == commit
        assert commit in cli("feedback", "bug")["body"]
        assert commit[:12] in subprocess.check_output(
            [executable("coppertoys"), "--version"], text=True
        )
    return state


# Supply successive releases to the installed CLI without publishing test data.
# Only network reads are replaced. Package installation and link changes are real.
DRIVER = """
import sys
from pathlib import Path
from coppertoys import _manage
from coppertoys._cli import main
dist, directory = map(Path,sys.argv[1:3])
version = next(dist.glob('coppertoys-*.whl')).name.split('-')[1]
def fetch(request, timeout):
    assert request.get_header('User-agent') == 'CopperToys'
    url = request.full_url
    if any(url.startswith(f'https://coppertoys.chihosin.ink/channels/{channel}.json?refresh=') for channel in ('main', 'nightly')):
        return (directory/'index.json').open('rb')
    if any(f'/download/{channel}-builds/' in url for channel in ('main', 'nightly')):
        return (directory/url.split('/')[-1]).open('rb')
    if url == f'https://github.com/{_manage.REPO}/releases/latest/download/SHA256SUMS':
        return (dist/'SHA256SUMS').open('rb')
    assert '/download/v'+version+'/' in url, url
    return (dist/url.split('/')[-1]).open('rb')
_manage.urlopen = fetch
raise SystemExit(main(sys.argv[3:]))
"""


# Run the installed entry point with real downloads. Fail even if an API
# request would otherwise be swallowed by a fallback or a cache hit.
NO_API = """
import sys
from urllib.parse import urlsplit
def block(event, args):
    if event == 'urllib.Request' and urlsplit(args[0]).hostname == 'api.github.com':
        raise AssertionError('GitHub REST API access attempted')
sys.addaudithook(block)
from coppertoys._cli import main
raise SystemExit(main(sys.argv[1:]))
"""


def without_api(*args):
    return json.loads(
        subprocess.check_output(
            [cli("status")["python"], "-IB", "-c", NO_API, *args], timeout=180
        )
    )


def exercise(dist, directory):
    def upgrade(*options):
        python = cli("status")["python"]
        return json.loads(
            subprocess.check_output(
                [python, "-IB", "-c", DRIVER, dist, directory, "upgrade", *options],
                timeout=180,
            )
        )

    stable = check("stable")
    guide = Path(cli("skill", "path", "--name", "coppertoys-help")["path"])
    versions = Path(stable["python"]).parent.resolve().parents
    root = Path.home() / ".local/share/coppertoys/managed"
    assert (root / "current").resolve() in versions
    packages = stable["packages"]
    assert not upgrade("--check")["newer"]

    def provide(channel, n, commit):
        label = f"{channel}-{n}-1-{commit}"
        manifest = json.dumps(
            {
                "schema": 1,
                "id": label,
                "version": packages["coppertoys"],
                "packages": packages,
            }
        ).encode()
        sums = (dist / "SHA256SUMS").read_bytes() + (
            hashlib.sha256(manifest).hexdigest() + "  manifest.json\n"
        ).encode()
        archive = directory / (label + ".zip")
        with ZipFile(archive, "w") as z:
            for file in dist.iterdir():
                if file.name != "SHA256SUMS" and file.is_file():
                    z.write(file, file.name)
            z.writestr("manifest.json", manifest)
            z.writestr("SHA256SUMS", sums)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        (directory / "index.json").write_text(
            json.dumps(
                {
                    "schema": 1,
                    "id": label,
                    "sha256": digest,
                }
            )
        )
        return label

    for n in range(1, 4):
        commit = str(n) * 40
        label = provide("main", n, commit)
        opts = ["--channel", "main"] if n == 1 else []
        before = cli("status")
        assert upgrade(*opts, "--check")["newer"] and cli("status") == before
        assert upgrade(*opts)["version"] == label
        check("main", commit)
        assert not upgrade("--check")["newer"]
        if n == 1:
            first = (root / "current").resolve()
            assert guide.is_relative_to((root / "previous").resolve())
            for file in (guide, guide.parent / "agents/openai.yaml"):
                held = file.rename(file.with_suffix(".held"))
                try:
                    rejected = subprocess.run(
                        [executable("coppertoys"), "rollback"],
                        check=False,
                        capture_output=True,
                        timeout=180,
                    )
                    assert rejected.returncode == 1, rejected
                    error = json.loads(rejected.stdout)["error"]
                    assert error["code"] == "INSTALLATION_ERROR", error
                    assert file.name in error["message"], error
                    check("main", commit)
                finally:
                    held.rename(file)
            cli("rollback")
            check("stable")
            cli("rollback")
            check("main", commit)
    assert not first.exists(), first
    cli("rollback")
    check("main", "2" * 40)
    assert upgrade("--channel", "stable")["channel"] == "stable"
    check("stable")
    cli("rollback")
    check("main", "2" * 40)
    cli("upgrade", "--from-dir", str(dist))
    check("stable")
    nightly = provide("nightly", 1, "4" * 40)
    assert upgrade("--channel", "nightly")["version"] == nightly
    check("nightly", "4" * 40)
    assert not upgrade("--check")["newer"]
    cli("rollback")
    check("stable")
    cli("upgrade", "--from-dir", str(dist))
    if sha := os.environ.get("COPPERTOYS_TEST_MAIN_SHA"):
        cli("skill", "uninstall", "--name", "coppertoys-help")
        without_api("upgrade", "--channel", "main")
        check("main", sha, check_help=False)
        assert not without_api("upgrade", "--check")["newer"]
        assert not without_api("upgrade", "--refresh")["newer"]
        latest = without_api("upgrade", "--channel", "stable", "--check")
        if latest["available"] != packages["coppertoys"]:
            without_api("upgrade", "--channel", "stable")
            public = check("stable", check_help=False)
            assert public["packages"]["coppertoys"] == latest["available"]
            without_api("rollback")
            check("main", sha, check_help=False)
            without_api("upgrade", "--from-dir", str(dist))
        else:
            without_api("rollback")
        check("stable", check_help=False)
        assert without_api("upgrade", "--check")["channel"] == "stable"
        assert not without_api("upgrade", "--refresh")["newer"]
        print("Verified public Main", sha, "and Stable without REST", flush=True)
        cli("skill", "install", "--name", "coppertoys-help")
        check("stable")
    assert not cli("doctor", "--install")["problems"]
    print(
        "Verified Stable, Main, Nightly, inherited upgrades, cleanup, Skill and rollback",
        flush=True,
    )


if __name__ == "__main__":
    if (
        not __debug__
        or Path.home().resolve() != Path(os.environ["COPPERTOYS_TEST_HOME"]).resolve()
    ):
        raise SystemExit("Use verify-managed with its disposable profile")
    with TemporaryDirectory() as tmp:
        exercise(Path(sys.argv[1]).resolve(), Path(tmp))
