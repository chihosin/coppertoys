"""Replace the rolling development release with a verified, unpublished draft."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from main_index import ARCHIVE, current_label, index, public_index, read_release


def output(*command):
    return subprocess.check_output(command, text=True).strip()


def gh(*args):
    return output("gh", *args)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def order(label):
    return tuple(map(int, label.split("-")[1:3]))


def read_stage(repo, channel="main"):
    pages = json.loads(
        gh("api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100")
    )
    drafts = [
        release
        for page in pages
        for release in page
        if release["tag_name"] == f"{channel}-builds-staging"
    ]
    if not drafts:
        return None
    if len(drafts) != 1:
        raise ValueError("Ambiguous Main staging release")
    draft = drafts[0]
    label = current_label(draft["body"], repo, channel)
    if (
        not draft["draft"]
        or not draft["prerelease"]
        or draft["name"] != f"{channel.title()} builds"
        or label is None
        or draft["target_commitish"] != label.rsplit("-", 1)[-1]
    ):
        raise ValueError("Unexpected Main staging release")
    return draft


def stage_index(stage, repo, channel="main"):
    return index(
        {**stage, "tag_name": f"{channel}-builds", "draft": False}, repo, channel
    )


def download_assets(repo, release, folder, channel="main"):
    folder.mkdir()
    hashes = {}
    for asset in release["assets"]:
        name = asset["name"]
        digest = asset.get("digest") or ""
        if (
            not re.fullmatch(ARCHIVE.format(channel=channel), name)
            or asset["state"] != "uploaded"
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            or name in hashes
        ):
            raise ValueError("Unexpected or incomplete Main archive")
        path = folder / name
        with path.open("wb") as stream:
            subprocess.run(
                [
                    "gh",
                    "api",
                    "-H",
                    "Accept: application/octet-stream",
                    f"repos/{repo}/releases/assets/{asset['id']}",
                ],
                stdout=stream,
                check=True,
            )
        expected = digest.removeprefix("sha256:")
        if sha256(path) != expected:
            raise ValueError(f"Main archive readback mismatch: {name}")
        hashes[name] = expected
    return hashes


def verify_public_archive(hashes, channel="main"):
    published = public_index(channel)
    if (
        published is not None
        and hashes.get(published["id"] + ".zip") != published["sha256"]
    ):
        raise ValueError("Staging release lacks the archive currently served by Pages")


def remote_tag(channel="main"):
    ref = output("git", "ls-remote", "--refs", "origin", f"refs/tags/{channel}-builds")
    return ref.split("\t", 1)[0] if ref else ""


def promote(repo, stage, previous, source, channel="main"):
    tag = f"{channel}-builds"
    current = stage_index(stage, repo, channel)
    commit = current["id"].rsplit("-", 1)[-1]
    if subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"], check=False
    ).returncode:
        subprocess.run(["git", "fetch", "--depth=1", "origin", commit], check=True)
    ref = remote_tag(channel)
    before = read_release(repo, channel)
    if (before and before["id"]) != (previous and previous["id"]) or (
        before is not None
        and index(before, repo, channel) != index(previous, repo, channel)
    ):
        raise ValueError("Main prerelease changed during staging")
    if (
        channel == "main"
        and source
        and gh("api", f"repos/{repo}/commits/main", "--jq", ".sha") != source
    ):
        print("Superseded by another main push. Retaining the published release.")
        return False
    if previous is not None:
        gh("api", "--method", "DELETE", f"repos/{repo}/releases/{previous['id']}")
    if ref != commit:
        subprocess.run(
            [
                "git",
                "-c",
                "credential.helper=",
                "-c",
                "credential.helper=!gh auth git-credential",
                "push",
                f"--force-with-lease=refs/tags/{tag}:{ref}",
                "origin",
                f"{commit}:refs/tags/{tag}",
            ],
            check=True,
        )
    if remote_tag(channel) != commit:
        raise ValueError("Rolling Main tag does not point to the staged commit")
    gh(
        "api",
        "--method",
        "PATCH",
        f"repos/{repo}/releases/{stage['id']}",
        "-f",
        f"tag_name={tag}",
        "-f",
        f"target_commitish={commit}",
        "-F",
        "draft=false",
        "-F",
        "prerelease=true",
        "-f",
        "make_latest=false",
    )
    release = read_release(repo, channel)
    if (
        release is None
        or release["id"] != stage["id"]
        or not release["published_at"]
        or index(release, repo, channel) != current
        or remote_tag(channel) != commit
    ):
        raise ValueError("Rolling Main release verification failed")
    print(json.dumps(current, indent=2))
    return True


def publish(repo, archive, notes, source, channel="main"):
    stage_tag = f"{channel}-builds-staging"
    label = archive.stem
    if not re.fullmatch(
        ARCHIVE.format(channel=channel), archive.name
    ) or not label.endswith("-" + source):
        raise ValueError("Main archive does not identify the source commit")
    digest = sha256(archive)
    current = read_release(repo, channel)
    stage = read_stage(repo, channel)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        if current is None and stage is not None:
            # The previous publisher was interrupted after removing its release.
            try:
                stage_index(stage, repo, channel)
                verify_public_archive(
                    download_assets(repo, stage, work / "recovery", channel), channel
                )
            except (ValueError, subprocess.CalledProcessError):
                if public_index(channel) is not None:
                    raise
                gh("api", "--method", "DELETE", f"repos/{repo}/releases/{stage['id']}")
            else:
                promote(repo, stage, None, None, channel)
                current = read_release(repo, channel)
            stage = None
        previous_index = index(current, repo, channel) if current is not None else None
        if previous_index:
            if order(previous_index["id"]) > order(label):
                print("A newer Main build is already published.")
                return
            if previous_index["id"] == label:
                if previous_index["sha256"] != digest:
                    raise ValueError("Main build identity already has different bytes")
                if remote_tag(channel) == source:
                    print("Main build is already published at its commit.")
                    return
        if (
            channel == "main"
            and gh("api", f"repos/{repo}/commits/main", "--jq", ".sha") != source
        ):
            print("Superseded by another main push.")
            return
        if stage is not None:
            # The published release still exists; a partial draft can be rebuilt.
            gh("api", "--method", "DELETE", f"repos/{repo}/releases/{stage['id']}")
        if output("git", "ls-remote", "--refs", "origin", f"refs/tags/{stage_tag}"):
            raise ValueError("Main staging tag must remain unpublished")
        carry = work / "carry"
        hashes = (
            download_assets(repo, current, carry, channel)
            if current is not None
            else {}
        )
        hashes[archive.name] = digest
        files = [archive, *(carry / name for name in hashes if name != archive.name)]
        if current is not None:
            verify_public_archive(hashes, channel)
        gh(
            "release",
            "create",
            stage_tag,
            *(str(file) for file in files),
            "--repo",
            repo,
            "--draft",
            "--prerelease",
            "--latest=false",
            "--target",
            source,
            "--title",
            f"{channel.title()} builds",
            "--notes-file",
            str(notes),
        )
        if output("git", "ls-remote", "--refs", "origin", f"refs/tags/{stage_tag}"):
            raise ValueError("Main staging unexpectedly created a public tag")
        stage = read_stage(repo, channel)
        if stage is None or stage_index(stage, repo, channel) != {
            "schema": 1,
            "id": label,
            "sha256": digest,
        }:
            raise ValueError("Main staging identity mismatch")
        if download_assets(repo, stage, work / "verified", channel) != hashes:
            raise ValueError("Main staging archive inventory mismatch")
        if current is not None:
            verify_public_archive(hashes, channel)
        promote(repo, stage, current, source, channel)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo")
    parser.add_argument("archive", type=Path)
    parser.add_argument("notes", type=Path)
    parser.add_argument("source")
    parser.add_argument("--channel", choices=("main", "nightly"), default="main")
    args = parser.parse_args()
    publish(
        args.repo,
        args.archive.resolve(),
        args.notes.resolve(),
        args.source,
        args.channel,
    )
