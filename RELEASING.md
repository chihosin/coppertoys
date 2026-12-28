# Releasing CopperToys

The [CI workflow](.github/workflows/coppertoys.yml) runs on pushes to
main, pull requests and manual requests. New commits supersede older checks
on the same PR or main. Manual and tag runs have independent job groups.
CI and Release use Linux x86_64. The runner uploads four Python
distributions, each with one wheel and one source archive. Every upload
includes checksums. The [macOS qualification](#optional-macos-qualification) runs separately.

The [Release workflow](.github/workflows/release.yml) runs the same CI checks
and collects their artifacts by default. **Run workflow** in
[Actions](https://github.com/chihosin/coppertoys/actions/workflows/release.yml)
is a rehearsal, including when a tag is selected. It stops after verifying
and retaining the candidate in Actions. A new matching version tag on
the upstream repository creates a **GitHub Release draft** with the tested
files. Publishing the draft requires a separate manual decision. The workflow
never creates a tag. Obtain separate authorization for commits, tags and publication.

GitHub Releases is the distribution channel for the four project packages. The build and installers fetch third-party
dependencies as needed. The
[installation guide](docs/GettingStarted.md#install-from-github-releases)
covers the individual wheels. For the complete suite, use the [managed installer](docs/GettingStarted.md#managed-installation).

## Main and Nightly builds

The [Main workflow](.github/workflows/main-builds.yml) accepts successful upstream push CI runs for main. It downloads the exact run, verifies and assembles the files, adds the build identity and tests a disposable install. The publisher and the post-deployment cleanup job can write Main release assets. The `main-builds` tag tracks the current verified commit. The [Nightly workflow](.github/workflows/nightly-builds.yml) runs the same SDK qualification every night at 02:23 China Standard Time (18:23 UTC) and can also be dispatched manually. It publishes its independently verified snapshot through the shared rolling build workflow under `nightly-builds`, using `channels/nightly.json`. Both development releases retain only the latest publicly indexed archive. This rolling prerelease is never promoted to Latest. The publisher uploads and reads back the new ZIP and the archives required by the existing Pages index in an unpublished staging release. It then deletes the old release, moves the rolling tag and publishes the staged release under `main-builds`, with a fresh publication date and notes for the current build. An interrupted replacement can be resumed from the verified staging draft. The [Pages workflow](.github/workflows/pages.yml) uses that published build and its uploaded asset digest to generate `channels/main.json` in the site artifact. The JSON contains `schema` (1), `id` (the build label) and `sha256` (the ZIP digest). After the [public static index](https://coppertoys.chihosin.ink/channels/main.json) matches the current release, the cleanup job retains only that ZIP. A pending or failed Pages deployment preserves downloads until the index switches. The installer refreshes a retired Main archive's index and retries with the newer build. Rerun a failed publisher or Pages deployment before tagging. Stable clients read the latest release's `SHA256SUMS` and pin all further downloads to the version it identifies. The ZIP includes source archives. GitHub's automatic source archives follow the rolling tag.

For the initial v0.6.0 release, run the local installer and channel checks before publication. Once the matching public Main and Stable builds are available, select `check_main` on the Release rehearsal and Windows installer workflow to verify public snapshot selection and channel switching. On macOS set `COPPERTOYS_TEST_MAIN_SHA` to the corresponding full SHA before running `bash tools/verify-managed.sh assets`. The channel exercise supplies Main and Nightly local snapshots for repeatable upgrade, rollback and cleanup checks. The public exercise verifies both channels with the REST API blocked.

## Installer checks

Assembly embeds the SDK [manager](src/py/coppertoys/_manage.py) in the
[shell bootstrap](tools/bootstrap.sh) and [PowerShell bootstrap](tools/bootstrap.ps1).
Both pin uv by version and platform digest. Review both when changing uv. The release script selects its
own SDK version. Verify that the four wheels, four source archives, both installers and constraints match the eleven digests. Check the
[installation guide](docs/GettingStarted.md#managed-installation) on Linux
and macOS with isolated home directories before release. For Windows x64,
run the manual [Windows installer workflow](.github/workflows/windows.yml)
on the same commit with the numeric ID of a successful Release rehearsal.
It downloads the exact candidate and [tests it](tools/verify-managed.ps1)
in temporary profiles with Windows PowerShell 5.1 and PowerShell 7.
Keep the quick starts on the latest stable assets and pin both installers
in each release's notes.
After publishing a stable release, download each pinned and latest URL without credentials.
Compare the scripts with the verified draft and test the quick start in a
fresh home directory. If a stable release exists, verify that a prerelease leaves the latest stable URL unchanged.

## Optional macOS qualification

Open [macOS Qualification](https://github.com/chihosin/coppertoys/actions/workflows/macos.yml),
select **Run workflow** and choose the branch or tag to check. Confirm the
commit SHA on the run page. The manual workflow runs the Python qualification
suite on Apple silicon. Record its result before release qualification for
that platform. The Linux CI artifacts are used to assemble releases.

## Release access

The final GitHub Release job has `contents: write`. It creates a draft for
an existing version tag after candidate verification. Use repository tag
rulesets to restrict creation, updates and deletion of release tags to the
release owner. Review pinned action revisions and the diff of every script
used by the tag before authorizing a release. Version tags remain immutable. The rolling `main-builds` tag follows the verified Main publication procedure above.

## Prepare a version

1. Choose fresh versions for the release assets. Match the SDK
   [version](src/py/coppertoys/_version.py) and
   [Cruncher version](packages/coppertoys_cruncher/pyproject.toml). The [thermal version](packages/coppertoys_kitherm/pyproject.toml)
   and [openEMS version](packages/coppertoys_openems/pyproject.toml) must have the
   same release type as the SDK. Never reuse a tag.
   Stable releases use three numeric components. Development versions can
   be rehearsed locally and manually in Actions.
2. Review the minimum tested SDK dependencies, run `uv lock --python 3.12`
   and review the lock diff. Review the index major version and target support.
   Update the [changelog](CHANGELOG.md), README examples and compatibility
   notes. Review third-party licenses and verify all intended files are
   tracked. Do not include board files or private acceptance records.
3. Run the local checks below. For a candidate, validate the proposed name
   with `python3 -IB tools/release.py check --tag "$TAG"`, setting `TAG` to the
   selected version including its leading `v`. This only compares strings against source metadata.
4. After review and integration, run **Release** manually on main. To avoid
   repeating qualification, set `ci_run` to the numeric run ID of a successful
   **CopperToys** push to main at the same commit. Preflight rejects
   other workflows, PRs and different commits. Assembly still verifies the
   file lists and checksums and runs both installation tests. Leave the field
   blank for a full rebuild or if the artifacts expired. Check
   Linux qualification, the installation log and the downloaded
   `release-assets` checksums. Review the four package descriptions,
   version pins, release notes and [independent acceptance records](#review-independent-acceptance-records).
   Record the commit and run URL.
5. Only after tag approval, push one new tag of the form `vX.Y.ZrcN`
   or `vX.Y.Z` pointing to the reviewed commit on main. The tag must match
   the SDK and Cruncher versions. The tag run checks ancestry and builds
   its own candidate once. Stable publication requires a new version set
   and a separate tag run.

## Follow a tag run

1. CI runs [qualification](tools/qualify.sh) on Linux. [Packaging](tools/package.sh) reuses the qualified
   archives. The candidate job
   verifies the complete file lists and SHA-256 digests, adds the self-contained `install.sh`, `install.ps1` and
   `constraints.txt` to the eight package archives and writes `SHA256SUMS`.
   It tests [manual installation](tools/verify-install.sh) and the
   [managed installation](tools/verify-managed.sh) with an isolated HOME.
2. The draft job downloads `release-assets`, verifies the checksums again
   and checks that the existing tag still resolves to the reviewed commit.
   It uses [gh release create](https://cli.github.com/manual/gh_release_create)
   with `--verify-tag --draft`. Candidate tags also set `--prerelease`.
3. Open the draft in [Releases](https://github.com/chihosin/coppertoys/releases).
   Compare all twelve attachments against the candidate, including the matching
   thermal source archive. Check that the generated install commands use the
   attached wheels. No external solver binaries are included.
4. Leave the draft unpublished until approval. After publication, download
   the assets into a fresh directory. Verify `SHA256SUMS` and test the
   installation notes, installed versions and Skill.

### Recover a failed run

Check the existing tag, candidate checksums and any partial draft before
retrying. Reuse the retained candidate if possible. Never mix files from
different builds. A new build can produce different bytes. Do not overwrite
a published release or move its tag.

## Build a candidate locally

Run from the repository root with the [development tools](CONTRIBUTING.md). Use a new directory each time. Copy the results
directory printed by qualification into QUALIFIED to reuse those archives.

```sh
bash tools/qualify.sh
QUALIFIED="/path/to/coppertoys-qualification.example"
WORK="$(mktemp -d)"
bash tools/package.sh "$WORK/packages" "$QUALIFIED"
(cd "$WORK/packages" && shasum -a 256 -c SHA256SUMS)
mkdir "$WORK/wheels"
cp "$WORK"/packages/*.whl "$WORK"/packages/{thermal,openems}/*.whl "$WORK/wheels/"
bash tools/verify-install.sh "$WORK/wheels"
```

Omit the second argument to tools/package.sh to rebuild the distributions.
The script checks dependency direction, entry points, resources, licenses
and paths. Retain the bundled license and third-party notice files when distributing packages.

Qualification installs the [openEMS adapter](packages/coppertoys_openems/README.md) wheel without native bindings and exercises its synthetic cases. Run solver checks separately with a trusted interpreter and review the [experimental scope and evidence](engineering/plans/completed/coppertoys-openems/evidence.md#operator-review) before release.

Qualification tests the [thermal adapter](packages/coppertoys_kitherm/README.md)
in a clean environment before adding the optional solver and running a mesh
solve. On Linux check the [Gmsh runtime libraries](docs/GettingStarted.md#local-installation). Test Metal voxel cases separately.
When refreshing KiTherm, compare the vendored modules with the pinned Git
revision. Update the version, revision, [notices](packages/coppertoys_kitherm/NOTICE.md),
tests and adapter README together. Check conversion against the source
and reopen a sample with the pinned upstream reader.

## Verify in a fresh environment

Use Bash at the repository root. Install the SDK and Cruncher wheels together with the extras needed for native export checks. The independent thermal wheel and source archive are under the packages/thermal directory created above. Set BUNDLE to the absolute path of the packages directory. Use a saved single-board project and keep real inputs and all outputs outside the repository.

```sh
WORK="$(mktemp -d)"
uv venv --no-project --python 3.12 "$WORK/env"
SDK=("$BUNDLE"/coppertoys-*.whl)
uv pip install --python "$WORK/env" "coppertoys[design,films,solid,production] @ file://${SDK[0]}" "$BUNDLE"/coppertoys_cruncher-*.whl
uv pip check --python "$WORK/env"
"$WORK/env/bin/coppertoys" native-index --path "$MANIFEST" > "$WORK/sdk.json"
"$WORK/env/bin/python" -IB contracts/generated/index_v1.py "$WORK/sdk.json"
"$WORK/env/bin/ctc" design --path "$MANIFEST" -o "$WORK/review"
"$WORK/env/bin/ctc" fab --path "$MANIFEST" -o "$WORK/films"
"$WORK/env/bin/ctc" fab --path "$MANIFEST" -o "$WORK/films" --verify
uv pip uninstall --python "$WORK/env" coppertoys-cruncher coppertoys
```

Record platform, input and package digests, exit codes and readback. Confirm uninstallation removes both commands and modules. For Pro, follow the [native acceptance record](tests/desktop/DELIVERY_ACCEPTANCE.md) for each target. Independent fab verification alone cannot qualify native delivery.

## Review independent acceptance records

Regular CI covers installed packages and local fixtures. Authorized operators separately verify external scripts, upstream, customer projects and Pro sessions. Freeze each version's interface matrix, logs, failures and recovery steps, raw timings and per-project evidence. Store the inventory SHA-256 separately in the review record. The reviewer selects both permitted read roots.

```sh
python -IB tests/sdk_parity/qualification.py "$INDEX" "$RUN_ROOT" "$UPSTREAM" --sha256 "$PIN"
```

The inventory uses `sdk-qualification/1`. version identifies the installed package. upstream and files store relative paths and SHA-256 values under the upstream and evidence roots respectively. units covers SDK00 through SDK19. Each evidence record lists inputs, tests, real, failure, performance and report as nonempty lists of paths in files. A verified unit has an empty remaining list. A partial unit must give reasons. Exit 3 means reviewable evidence with outstanding items. Exit 0 confirms acceptance within the inventory scope and intact references. Review assertions and authorization separately from file digests. On missing files, version mismatch, path escape or digest changes, stop, preserve the run and retry from an unchanged snapshot.

For a full local build, set `COPPERTOYS_EVIDENCE_INDEX`, `COPPERTOYS_EVIDENCE_ROOT`, `COPPERTOYS_REFERENCE_ROOT` and `COPPERTOYS_EVIDENCE_SHA256` together. Without an inventory only the build and tests run. The check neither accesses online projects nor starts Pro.

## Local Python regression baseline

The bundled Skill follows the SDK wheel version. The baseline includes committed sources, locks, existing tests and the [qualification script](tools/qualify.sh). Follow [contributing](CONTRIBUTING.md) for routine regression tests. Manage saved real-project evidence separately.

Check the development environment, wheels installed into a clean environment and commands on the user's PATH separately. Editable source and distribution metadata can fall out of sync. After a version change, run these commands from the root to refresh the workspace and verify metadata.

```sh
uv sync --locked --python 3.12 --all-packages --all-extras --inexact --reinstall-package coppertoys --reinstall-package coppertoys-cruncher --reinstall-package coppertoys-kitherm --reinstall-package coppertoys-openems
.venv/bin/python -IB -c 'from importlib.metadata import version; import coppertoys as sdk; assert sdk.__version__ == version("coppertoys")'
.venv/bin/ctc --build-info
```

After a user-level install, run `coppertoys --version` and `coppertoys skill path` outside the development environment. Confirm the agent's Skill directory points to this installation and compare all files including references. Avoid maintaining a second copy.
