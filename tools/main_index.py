"""Read the published rolling snapshot and retire superseded archives after deployment."""

import argparse
import hashlib
import json
import re
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ARCHIVE = r"{channel}-([1-9][0-9]*)-([1-9][0-9]*)-[0-9a-f]{{40}}\.zip"
PUBLIC_INDEX = "https://coppertoys.chihosin.ink/channels/{channel}.json"


def current_label(body, repo, channel="main"):
    if body.strip() == f"Preparing the first {channel.title()} build.":
        return None
    current = [line for line in body.splitlines() if line.startswith("Current build ")]
    if len(current) != 1:
        raise ValueError("Missing or ambiguous current development build")
    match = re.match(
        rf"Current build \[({channel}-[1-9][0-9]*-[1-9][0-9]*-([0-9a-f]{{40}}))\]"
        + r"\(https://github\.com/"
        + re.escape(repo)
        + r"/commit/([0-9a-f]{40})\)",
        current[0],
    )
    if not match or match[2] != match[3]:
        raise ValueError("Invalid current development build")
    return match[1]


def index(release, repo, channel="main"):
    if (
        release["tag_name"] != f"{channel}-builds"
        or release["draft"]
        or not release["prerelease"]
    ):
        raise ValueError("Invalid development prerelease")
    label = current_label(release["body"], repo, channel)
    if label is None:
        return None
    assets = [a for a in release["assets"] if a["name"] == label + ".zip"]
    if len(assets) != 1 or assets[0]["state"] != "uploaded":
        raise ValueError("Missing or incomplete current development archive")
    digest = assets[0].get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Missing or invalid development archive digest")
    return {"schema": 1, "id": label, "sha256": digest.removeprefix("sha256:")}


def read_release(repo, channel="main"):
    result = subprocess.run(
        ["gh", "api", f"repos/{repo}/releases/tags/{channel}-builds"],
        capture_output=True,
        check=False,
        text=True,
    )
    if result.returncode:
        try:
            missing = json.loads(result.stdout).get("status") == "404"
        except (ValueError, AttributeError):
            missing = False
        if missing:
            return None
        raise RuntimeError(
            f"Cannot read development prerelease: {result.stderr.strip()}"
        )
    return json.loads(result.stdout)


def public_index(channel="main"):
    request = Request(
        PUBLIC_INDEX.format(channel=channel), headers={"User-Agent": "CopperToys"}
    )
    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read(65537))
    except HTTPError as error:
        if error.code == 404:
            return None
        raise


def tag_exists(repo, channel):
    result = subprocess.run(
        ["gh", "api", f"repos/{repo}/git/ref/tags/{channel}-builds"],
        capture_output=True,
        check=False,
        text=True,
    )
    if result.returncode == 0:
        return True
    try:
        missing = json.loads(result.stdout).get("status") == "404"
    except (ValueError, AttributeError):
        missing = False
    if missing:
        return False
    raise RuntimeError(f"Cannot inspect rolling tag: {result.stderr.strip()}")


def deployment_index(repo, channel="main"):
    release = read_release(repo, channel)
    if release is not None:
        return index(release, repo, channel)
    if repo != "chihosin/coppertoys" or public_index(channel) is None:
        return None
    for _ in range(6):
        time.sleep(2)
        release = read_release(repo, channel)
        if release is not None:
            return index(release, repo, channel)
    if not tag_exists(repo, channel):
        return None
    raise ValueError(
        "Development release is temporarily unavailable; preserving the deployed index"
    )


def retain_latest(release, repo, deployed_digest, channel="main"):
    current = index(release, repo, channel)
    if current is None:
        raise ValueError("No published development build")
    raw = (json.dumps(current, indent=2) + "\n").encode()
    if hashlib.sha256(raw).hexdigest() != deployed_digest:
        print(
            "A newer development build is awaiting deployment. Retaining all archives."
        )
        return
    request = Request(
        PUBLIC_INDEX.format(channel=channel), headers={"User-Agent": "CopperToys"}
    )
    for attempt in range(6):
        with urlopen(request, timeout=10) as response:
            if response.read(len(raw) + 1) == raw:
                break
        if attempt < 5:
            time.sleep(5)
    else:
        raise ValueError("Public development index differs from the deployed build")
    current_order = tuple(map(int, current["id"].split("-")[1:3]))
    for asset in release["assets"]:
        name = asset["name"]
        match = re.fullmatch(ARCHIVE.format(channel=channel), name)
        if match and tuple(map(int, match.groups())) < current_order:
            result = subprocess.run(
                [
                    "gh",
                    "api",
                    "--method",
                    "DELETE",
                    f"repos/{repo}/releases/assets/{asset['id']}",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode:
                try:
                    missing = json.loads(result.stdout).get("status") == "404"
                except (ValueError, AttributeError):
                    missing = False
                if not missing:
                    raise RuntimeError(
                        f"Cannot retire development archive: {result.stderr.strip()}"
                    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo")
    parser.add_argument("--channel", choices=("main", "nightly"), default="main")
    parser.add_argument("--retain-latest", metavar="DEPLOYED_SHA256")
    parser.add_argument("--for-pages", action="store_true")
    args = parser.parse_args()
    if args.for_pages:
        current = deployment_index(args.repo, args.channel)
    else:
        release = read_release(args.repo, args.channel)
        if args.retain_latest:
            if release is not None:
                retain_latest(release, args.repo, args.retain_latest, args.channel)
            else:
                print("development release is being replaced. Deferring cleanup.")
            current = None
        else:
            current = (
                index(release, args.repo, args.channel) if release is not None else None
            )
    if current is not None:
        print(json.dumps(current, indent=2))
