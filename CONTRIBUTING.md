# Development and acceptance

Read the [development guidelines](AGENTS.md) and [architecture guide](ARCHITECTURE.md). Use Python 3.12, uv, Node 26 with npm. Check uv.lock and src/tsp/package-lock.json when changing dependencies.

## Propose a change

Follow the [code of conduct](CODE_OF_CONDUCT.md). Report security issues
[privately](SECURITY.md). For other problems, use the
[issue templates](https://github.com/chihosin/coppertoys/issues/new/choose).
Include the installed version, command, expected outcome and a sanitized
example. Explain the units and layer stack for geometric issues.
The [feedback commands](docs/GettingStarted.md#give-feedback)
prepare local drafts for bugs, missing capabilities and usability problems.
Review the exact text before sharing a public report.

1. Fork the repository, branch from main and follow the
   [local installation](docs/GettingStarted.md#local-installation). Keep each pull request
   focused on one problem.
2. Start protocol changes in [the TypeSpec source](src/tsp/main.tsp).
   Regenerate contracts using the [contract guide](contracts/README.md).
   Keep SDK behavior independent of the downstream packages.
3. Run the relevant [checks](#regression-checks). For public behavior changes,
   include the affected documentation, examples and Skill references in English.
   Review generated and agent-assisted changes yourself.
4. Open a pull request against main. Describe the impact, before and after
   behavior, tests run and remaining limits. Use synthetic examples only.

Keep attribution intact. The SDK, Cruncher and openEMS adapter use the
[MIT license](LICENSE). The separate thermal distribution uses
[GPL-3.0-or-later](packages/coppertoys_kitherm/NOTICE.md). Identify the source,
revision, license and changes for any third-party code in the
[third-party notices](THIRD_PARTY_NOTICES.md). Keep package-specific notices
in sync with the relevant entries. Keep release tags,
package uploads and GitHub releases separate from contribution work.
See the [release guide](RELEASING.md).

## PCB maintenance

Start with a concrete design, inspection or delivery task. Use the [existing entry points](README.md) on a digest-checked copy and record the expected result, observed behavior and affected objects. Keep board coordinates, routing choices and acceptance thresholds in project scripts.

Fix reusable behavior in the Python SDK and update its Skill and examples when usage changes. Keep repeated workflows in Cruncher. Retain the KiTherm adapter.

For a defect, capture the smallest synthetic case that reproduces it. Run the affected checks and repeat the original task on a fresh copy. Keep commercial inputs and receipts outside Git. Reuse verification results when the inputs and relevant code are unchanged. Run full qualification for changes spanning packages.

## Regression checks

Run the full offline suite from the repository root. Linux CI and the [manual macOS qualification](RELEASING.md#optional-macos-qualification) use the same entry point. Only Linux runs automatically. The script prints its private temporary directory and keeps logs and artifacts. Initial dependency installation requires network access. Tests do not access online projects automatically.

```sh
bash tools/qualify.sh
```

Linux CI runs on pull requests and pushes to main. Use **Run workflow** on
the branch for a check before opening a PR. Qualification tests installed wheels, and packaging reuses the exact qualified distributions.

Append one or more real project manifest paths to the first command for read-only SDK index regression checks. The default suite uses bundled cases. Cover each new feature with a positive case and a verifiable rejection. Check installed command exit codes, stdout, stderr, artifacts, repeat runs and files left after failure. Verify UI changes on copies with the [native checklist](tests/desktop/DELIVERY_ACCEPTANCE.md) and the actual host. Mocks alone are insufficient.

For targeted tests, activate the virtual environment from the [local installation guide](docs/GettingStarted.md#local-installation). Run the commands separately to avoid name collisions between package test directories.

```sh
python -IB -m pytest -q -p no:cacheprovider tests
python -IB -m pytest -q -p no:cacheprovider packages/coppertoys_cruncher/tests
python -IB -m pytest -q -p no:cacheprovider packages/coppertoys_kitherm/tests
python -IB -m pytest -q -p no:cacheprovider packages/coppertoys_openems/tests
node --test tests/*.test.mjs
```

For performance changes, use the same machine, project, options and outputs. Warm up, alternate versions for at least five runs each and compare results. Record medians, ranges and failure counts. Report cold starts and cache hits separately. Keep one-off measurements and source designs local.
