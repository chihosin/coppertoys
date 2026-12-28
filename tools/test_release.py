"""Exercise the local GitHub Release gates and asset assembly."""

import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

import main_index
import main_publish
import release as R


class TagTests(unittest.TestCase):
    def test_versions(self):
        for suffix in ("", "rc1"):
            versions = {
                R.SDK: "0.6.0" + suffix,
                R.WORKFLOW: "0.6.0" + suffix,
                R.THERMAL: "0.6.0" + suffix,
                R.EM: "0.6.0" + suffix,
            }
            tag = "v" + versions[R.SDK]
            R.check_tag(tag, versions)
            for invalid in ("v0.7.9", tag + "-extra", "refs/heads/main", ""):
                with self.assertRaises(ValueError):
                    R.check_tag(invalid, versions)
            for name in versions:
                with self.assertRaises(ValueError):
                    R.check_tag(tag, {**versions, name: "0.6.0.dev1"})
            with self.assertRaises(ValueError):
                R.check_tag(
                    tag, {**versions, R.THERMAL: "0.6.0" if suffix else "0.6.0rc1"}
                )


class MainIndexTests(unittest.TestCase):
    def setUp(self):
        self.repo = "chihosin/coppertoys"
        commit = "a" * 40
        self.label = f"main-3-1-{commit}"
        self.digest = "b" * 64
        self.release = {
            "tag_name": "main-builds",
            "draft": False,
            "prerelease": True,
            "body": f"Current build [{self.label}](https://github.com/{self.repo}/commit/{commit})",
            "assets": [
                {
                    "name": self.label + ".zip",
                    "state": "uploaded",
                    "digest": "sha256:" + self.digest,
                },
                {
                    "name": f"main-4-1-{commit}.zip",
                    "state": "uploaded",
                    "digest": "sha256:" + "c" * 64,
                },
            ],
        }

    def test_published_pointer_selects_verified_asset(self):
        self.assertEqual(
            main_index.index(self.release, self.repo),
            {"schema": 1, "id": self.label, "sha256": self.digest},
        )
        first = {**self.release, "body": "Preparing the first Main build.\n"}
        self.assertIsNone(main_index.index(first, self.repo))

    def test_nightly_pointer_is_independent(self):
        release = deepcopy(self.release)
        release["tag_name"] = "nightly-builds"
        release["body"] = release["body"].replace("main-", "nightly-")
        for asset in release["assets"]:
            asset["name"] = asset["name"].replace("main-", "nightly-")
        result = main_index.index(release, self.repo, "nightly")
        self.assertEqual(result["id"], self.label.replace("main-", "nightly-"))
        with self.assertRaises(ValueError):
            main_index.index(release, self.repo)

    def test_invalid_pointer_archive_or_prerelease(self):
        for invalid in (
            {**self.release, "draft": True},
            {**self.release, "prerelease": False},
            {**self.release, "body": ""},
            {
                **self.release,
                "body": self.release["body"] + "\n" + self.release["body"],
            },
            {
                **self.release,
                "body": self.release["body"].replace(
                    "/commit/" + "a" * 40, "/commit/" + "d" * 40
                ),
            },
            {**self.release, "assets": self.release["assets"][1:]},
        ):
            with self.assertRaises(ValueError):
                main_index.index(invalid, self.repo)
        for changed in ({"state": "new"}, {"digest": None}, {"digest": "sha256:bad"}):
            invalid = deepcopy(self.release)
            invalid["assets"][0].update(changed)
            with self.assertRaises(ValueError):
                main_index.index(invalid, self.repo)

    def test_only_missing_release_is_optional(self):
        with patch.object(
            main_index.subprocess,
            "run",
            return_value=CompletedProcess([], 1, '{"status":"404"}', "Not Found"),
        ):
            self.assertIsNone(main_index.read_release(self.repo))
        with (
            patch.object(
                main_index.subprocess,
                "run",
                return_value=CompletedProcess([], 1, '{"status":"503"}', "Unavailable"),
            ),
            self.assertRaises(RuntimeError),
        ):
            main_index.read_release(self.repo)

    def test_prune_only_after_public_index_matches(self):
        release = deepcopy(self.release)
        release["assets"].append({"name": "unrelated.zip"})
        retired = "main-2-1-" + "d" * 40 + ".zip"
        release["assets"].append({"name": retired, "id": 123})
        raw = (
            json.dumps(main_index.index(release, self.repo), indent=2) + "\n"
        ).encode()
        digest = hashlib.sha256(raw).hexdigest()
        with (
            patch.object(main_index, "urlopen", return_value=io.BytesIO(raw)) as fetch,
            patch.object(
                main_index.subprocess,
                "run",
                return_value=CompletedProcess([], 0, "", ""),
            ) as command,
        ):
            main_index.retain_latest(release, self.repo, "f" * 64)
            fetch.assert_not_called()
            command.assert_not_called()
            main_index.retain_latest(release, self.repo, digest)
            command.assert_called_once_with(
                [
                    "gh",
                    "api",
                    "--method",
                    "DELETE",
                    f"repos/{self.repo}/releases/assets/123",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        with (
            patch.object(
                main_index, "urlopen", side_effect=lambda *a, **kw: io.BytesIO(b"{}")
            ) as fetch,
            patch.object(main_index.subprocess, "run") as command,
            patch.object(main_index.time, "sleep"),
            self.assertRaises(ValueError),
        ):
            main_index.retain_latest(release, self.repo, digest)
        command.assert_not_called()
        self.assertEqual(fetch.call_count, 6)

    def test_pages_retains_index_during_release_replacement(self):
        with (
            patch.object(main_index, "read_release", side_effect=[None, self.release]),
            patch.object(
                main_index,
                "public_index",
                return_value=main_index.index(self.release, self.repo),
            ),
            patch.object(main_index.time, "sleep"),
        ):
            self.assertEqual(
                main_index.deployment_index(self.repo),
                main_index.index(self.release, self.repo),
            )
        with (
            patch.object(main_index, "read_release", return_value=None),
            patch.object(
                main_index,
                "public_index",
                return_value=main_index.index(self.release, self.repo),
            ),
            patch.object(main_index.time, "sleep"),
            patch.object(main_index, "tag_exists", return_value=True),
            self.assertRaisesRegex(ValueError, "preserving"),
        ):
            main_index.deployment_index(self.repo)


class MainPublisherTests(unittest.TestCase):
    def setUp(self):
        self.repo = "chihosin/coppertoys"
        self.commit = "a" * 40
        self.label = f"main-6-1-{self.commit}"
        self.digest = "b" * 64
        self.stage = {
            "id": 2,
            "tag_name": "main-builds-staging",
            "draft": True,
            "prerelease": True,
            "name": "Main builds",
            "target_commitish": self.commit,
            "body": f"Current build [{self.label}](https://github.com/{self.repo}/commit/{self.commit})",
            "assets": [
                {
                    "name": self.label + ".zip",
                    "state": "uploaded",
                    "digest": "sha256:" + self.digest,
                }
            ],
        }
        self.previous = {
            **self.stage,
            "id": 1,
            "tag_name": "main-builds",
            "draft": False,
        }
        self.published = {
            **self.stage,
            "tag_name": "main-builds",
            "draft": False,
            "published_at": "2026-01-01T00:00:00Z",
        }

    def test_publisher_entry_point(self):
        result = subprocess.check_output(
            [sys.executable, "-EsB", main_publish.__file__, "--help"],
            text=True,
        )
        self.assertIn("unpublished draft", result)

    def test_promote_replaces_release_and_moves_tag(self):
        initial_tag = "c" * 40
        with (
            patch.object(
                main_publish,
                "read_release",
                side_effect=[self.previous, self.published],
            ),
            patch.object(
                main_publish,
                "remote_tag",
                side_effect=[initial_tag, self.commit, self.commit],
            ),
            patch.object(main_publish, "gh", side_effect=[self.commit, "", ""]) as gh,
            patch.object(
                main_publish.subprocess, "run", return_value=CompletedProcess([], 0)
            ) as command,
        ):
            self.assertTrue(
                main_publish.promote(self.repo, self.stage, self.previous, self.commit)
            )
        self.assertEqual(
            gh.call_args_list[1].args,
            ("api", "--method", "DELETE", f"repos/{self.repo}/releases/1"),
        )
        self.assertIn("tag_name=main-builds", gh.call_args_list[2].args)
        self.assertIn("draft=false", gh.call_args_list[2].args)
        self.assertIn(
            f"--force-with-lease=refs/tags/main-builds:{initial_tag}",
            command.call_args.args[0],
        )
        self.assertIn(f"{self.commit}:refs/tags/main-builds", command.call_args.args[0])

    def test_interrupted_replacement_recovers_stage(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / (self.label + ".zip")
            archive.write_bytes(b"candidate")
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.stage["assets"][0]["digest"] = "sha256:" + digest
            with (
                patch.object(
                    main_publish, "read_release", side_effect=[None, self.published]
                ),
                patch.object(main_publish, "read_stage", return_value=self.stage),
                patch.object(
                    main_publish, "download_assets", return_value={archive.name: digest}
                ),
                patch.object(main_publish, "verify_public_archive"),
                patch.object(main_publish, "promote", return_value=True) as promote,
                patch.object(main_publish, "remote_tag", return_value=self.commit),
            ):
                main_publish.publish(
                    self.repo, archive, Path(temp) / "notes.md", self.commit
                )
            promote.assert_called_once_with(self.repo, self.stage, None, None, "main")

    def test_staging_must_keep_public_archive(self):
        with (
            patch.object(
                main_publish,
                "public_index",
                return_value={"id": self.label, "sha256": self.digest},
            ),
            self.assertRaisesRegex(ValueError, "lacks"),
        ):
            main_publish.verify_public_archive({})


class DistributionTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        bundle = self.root / "bundle"
        self.downloads = self.root / "downloads"
        self.assets = self.root / "assets"
        for sub in R.ADDONS.values():
            (bundle / sub).mkdir(parents=True)
        for name, version in R.versions().items():
            base = bundle / R.ADDONS.get(name, "")
            for f in R.filenames(name, version):
                (base / f).write_text(f)
        R.stage(bundle, self.downloads)
        self.bundle = bundle

    def test_exact_contents(self):
        R.assemble(self.downloads, self.assets)
        expected = {
            "SHA256SUMS",
            "install.sh",
            "install.ps1",
            "constraints.txt",
        }
        for name, version in R.versions().items():
            expected.update(R.filenames(name, version))
        self.assertEqual({p.name for p in self.assets.iterdir()}, expected)
        self.assertEqual(
            (self.assets / "SHA256SUMS").read_text(), R.checksums(self.assets)
        )
        windows = (self.assets / "install.ps1").read_text(encoding="ascii")
        self.assertIn(f"$Version = '{R.versions()[R.SDK]}'", windows)
        self.assertIn((R.ROOT / "src/py/coppertoys/_manage.py").read_text(), windows)

    def test_missing_package(self):
        (self.downloads / R.THERMAL).rename(self.root / "missing")
        with self.assertRaisesRegex(ValueError, R.THERMAL):
            R.assemble(self.downloads, self.root / "retry")

    def test_corruption_or_extra_file(self):
        folder = self.downloads / R.SDK
        (folder / "dist" / "other.whl").touch()
        (folder / "SHA256SUMS").write_text(R.checksums(folder))
        with self.assertRaises(ValueError):
            R.assemble(self.downloads, self.assets)
        (folder / "dist" / "other.whl").unlink()
        (folder / "SHA256SUMS").write_text(R.checksums(folder))
        next((folder / "dist").glob("*.whl")).write_text("changed")
        with self.assertRaises(ValueError):
            R.assemble(self.downloads, self.root / "retry")
