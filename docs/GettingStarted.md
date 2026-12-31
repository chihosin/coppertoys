# Getting started

[Documentation](README.md) · [Orbit walkthrough](Orbit.md) · [Project home](../README.md)

This guide covers v0.7.0. The short commands install the latest published stable release. Use the [local installation](#local-installation) to work from source.

- **Explore a finished layout.** Follow the [Simcom A7680C Shield case study](Simcom-A7680C-Shield.md) from schematic to RF, USB and thermal analysis.
- **Try a project without an editor.** Run [Orbit](../README.md#quick-start) with the managed installation and one example script.
- **Use your own board.** Install the [managed Python tools](#managed-installation) and [read a saved project](#inspect-a-board-without-opening-the-editor).
- **Contribute or run all examples.** Set up the [local workspace](#local-installation).
- **Use a coding agent.** Install the SDK first, then [link the Skill](#use-with-a-coding-agent).

| Choose a tool | What it does | License |
| --- | --- | --- |
| `coppertoys` | Python SDK, offline index, design tools, Pro bridge and bundled Skills | [MIT](../LICENSE) · [Third-party notices](../THIRD_PARTY_NOTICES.md) |
| `coppertoys-cruncher` (`ctc`) | Review drawings, assembly tables, manufacturing files and desktop workflows | [MIT](../packages/coppertoys_cruncher/LICENSE) · [Third-party notices](../packages/coppertoys_cruncher/THIRD_PARTY_NOTICES.md) |
| `coppertoys-openems` | [Experimental transmission-line and field analysis](../packages/coppertoys_openems/README.md) from a wheel or checkout. Install openEMS separately | [MIT](../packages/coppertoys_openems/LICENSE) |
| `coppertoys-kitherm` | Convert saved copper into a thermal model. Add `[solver]` to solve it | [GPL-3.0-or-later](../packages/coppertoys_kitherm/NOTICE.md) |

## Managed installation

Choose [Linux or macOS](#linux-and-macos) or [Windows x64](#windows-x64). For an existing managed installation, see [updates and removal](#updates-and-removal).

Both installers run as a regular user. They verify a pinned uv archive, download a private Python 3.12 runtime and check all four wheels and the dependency constraints against the release's `SHA256SUMS`. The suite includes the MIT SDK, Cruncher and openEMS adapter plus [KiTherm under GPL-3.0-or-later](../packages/coppertoys_kitherm/NOTICE.md). It includes thermal solver dependencies except on Linux ARM64, where KiTherm supports conversion only. [The Pro client and native openEMS solver](#optional-native-tools) are separate installations.

After installation, run `coppertoys status` to check package versions. Run your scripts with `coppertoys python design.py` to use the managed interpreter. To enable a [coding agent](#use-with-a-coding-agent), run `coppertoys skill install` and open a new session.

### Linux and macOS

Use a POSIX shell with curl, tar, gzip and either sha256sum or shasum. Run the [latest stable installer](https://github.com/chihosin/coppertoys/releases/latest) or download and review the [v0.7.0 shell script](https://github.com/chihosin/coppertoys/releases/download/v0.7.0/install.sh) and run `sh install.sh`.

```sh
curl -fsSL https://coppertoys.chihosin.ink/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
coppertoys doctor --install
```

Add the `export PATH` line to your shell profile to keep commands available. The installer leaves shell profiles unchanged. Review any conflicting command before removing it with its original installation method.

On minimal Ubuntu 24.04 x86_64 systems, Gmsh also needs graphics libraries and OpenMP. If `doctor --install` reports missing system libraries, ask the administrator to install `libglu1-mesa libgl1 libxcursor1 libxft2 libxinerama1 libgomp1`. The installer never runs sudo.

### Windows x64

Use 64-bit Windows PowerShell 5.1 or PowerShell 7 and a local NTFS user profile. Run the following commands for the latest stable release or download and review the [v0.7.0 PowerShell script](https://github.com/chihosin/coppertoys/releases/download/v0.7.0/install.ps1) and run `.\install.ps1`.

```powershell
irm https://coppertoys.chihosin.ink/install.ps1 | iex
coppertoys doctor --install
```

The installer sets PATH for the current PowerShell session. For future sessions, add `%USERPROFILE%\.local\share\coppertoys\managed\current\commands` to your user PATH and restart the terminal and agent. The installer leaves your permanent PATH and Python registry settings unchanged. The [Skill](#use-with-a-coding-agent) uses an NTFS directory junction under `%USERPROFILE%\.agents\skills`.

**Windows native dependencies.** Install EasyEDA Pro or JLCEDA Pro separately and use `coppertoys install easyeda` to check discovery. For a custom location pass `--client PATH` before the command. Register an existing solver environment with `coppertoys install openems --python C:\path\to\python.exe`. The automatic desktop download and solver build below target Linux and macOS.

### Optional native tools

Choose only the tools you need. The commands below work on Linux and macOS. For Windows, follow the [Windows x64 instructions](#windows-x64). Use `doctor --install` to check the Python suite alone.

```sh
coppertoys install easyeda
coppertoys install openems
coppertoys doctor --all
```

**Desktop client.** The first command checks for an existing Pro CLI. With no client installed it downloads EasyEDA Pro 4.1.128 from the vendor. To install JLCEDA Pro instead, use `coppertoys install easyeda --edition mainland` on the first run. The installer verifies the platform archive against a pinned SHA-256 digest, checks the macOS app signature and tests the CLI before making it discoverable. It prints the executable path. It leaves existing installations alone. When multiple clients exist, select one with the global `--client /absolute/path` option before each command.

Use a regular desktop account. Linux needs `unzip`, the desktop runtime libraries and a working Chromium sandbox. If the host restricts the sandbox, use an administrator-configured installation. Open the application yourself for first-run consent, activation and mode selection. The installer never changes the editor mode.

**openEMS.** The manager reuses a trusted `openems-python` on PATH or builds openEMS 0.37.0 and CSXCAD 0.7.0 in their own environment. To register another existing interpreter, use `coppertoys install openems --python /absolute/path/to/python`. The probe loads the solver, CSXCAD, NumPy and h5py. The [openEMS adapter](../packages/coppertoys_openems/README.md) uses the registered interpreter for `geometry` and `run`. An explicit `--python` overrides it for one command.

To build from source even with a wrapper on PATH, use `coppertoys install openems --build` on the first run. The build verifies the downloaded source archives and takes several minutes. To install the prerequisites manually, use the following packages.

- On macOS, install the Xcode Command Line Tools and run `brew install cmake boost cgal vtk hdf5`.
- On Ubuntu 24.04, install `build-essential cmake libboost-all-dev libcgal-dev libvtk9-dev libhdf5-dev libtinyxml-dev`.

**Automatic dependency checks.** Before downloading solver sources, the installer checks the C/C++ toolchain, Make, CMake, Boost, CGAL, VTK and the HDF5 C and HL components. Linux also needs TinyXML. Reusing an existing solver skips the build checks.

On macOS, install Homebrew and the Xcode Command Line Tools first. On Debian and Ubuntu, the installer uses APT. Other Linux distributions get diagnostics for manual installation. In a terminal the installer shows the proposed commands and waits for approval. Press Enter to decline. The package manager can install transitive dependencies, upgrade packages and consume several GB. APT refreshes its package lists and may request sudo authentication. Only the APT commands use sudo. System packages remain installed after CopperToys removal.

Choose one command for your workflow.

| Command | Behavior |
| --- | --- |
| `coppertoys install openems --check-deps` | Check build dependencies only. Exit with a nonzero status if anything is missing. |
| `coppertoys install openems` | Reuse an existing interpreter or ask before installing missing system packages for a build. |
| `coppertoys install openems --install-deps` | Authorize the listed package manager operations for this build. Recheck dependencies before compiling. |
| `coppertoys install openems --no-install-deps` | Build only if dependencies are ready. Never prompt or install system packages. |

Without an interactive terminal the default is to stop and print the proposed commands if dependencies are missing. Use `--install-deps` only when authorized. Non-interactive sudo requires permission without a password prompt. Combine either installation policy with `--build` to skip automatic interpreter discovery. Use `--python` separately to register an existing interpreter.

**If CMake cannot find HDF5 on macOS.** When the CSXCAD configuration reports `Could NOT find HDF5` with missing `C HL` components, check the Homebrew dependencies and point this build at the HDF5 installation. The Python package `h5py` alone cannot supply these native development files.

```sh
brew install cmake boost cgal vtk hdf5
HDF5_ROOT="$(brew --prefix hdf5)" coppertoys install openems --build
```

This sets the path for one command. For a custom HDF5 build, use its installation prefix instead. A failed managed build cleans up its temporary files automatically.

**Checks and removal.** `doctor --all` checks the suite, Pro executable and solver bindings. Use `doctor --native-only` separately to test the running desktop bridge. On Linux ARM64 the pinned Gmsh wheel is unavailable. The installer keeps KiTherm conversion available and warns about unavailable mesh solving. The full check reports this as a problem.

Managed tools live under `~/.local/share/coppertoys/managed` across Python upgrades and rollbacks. Close the managed desktop or finish solver jobs first. Remove a component before switching its configuration. External applications and interpreters stay in place. Omitting the component from `uninstall --yes` removes the entire suite.

```sh
coppertoys uninstall openems --yes
coppertoys uninstall easyeda --yes
```

### Give feedback

With the bundled Skill, an agent can offer a draft when a capability is missing, a workflow is difficult or a tool fails. You can also generate a local outline yourself.

```sh
coppertoys feedback missing
coppertoys feedback usability
coppertoys feedback bug
```

These commands only print a template with platform, Python and package versions. They do not inspect the design, collect logs or contact GitHub. The agent should fill in a small synthetic example, show the exact public title and body, then let you approve, edit or skip. Approval applies to one draft. You can also use the [issue forms](https://github.com/chihosin/coppertoys/issues/new/choose) directly. Keep designs, customer data, paths and credentials private. Report security concerns [privately](../SECURITY.md).

### Release channels

New installs use Stable. Use Stable for routine work. Choose [Main](https://github.com/chihosin/coppertoys/releases/tag/main-builds) to try merged changes after CI and the Linux installation check. A failing or pending commit may be newer than the published build. Main receives less cross-platform testing than Stable. Choose [Nightly](https://github.com/chihosin/coppertoys/releases/tag/nightly-builds) for the development build produced by scheduled CI each night.

All three channels work without a GitHub token or REST API access. Downloads still need network access. Plain upgrades can reuse a validated index for 15 minutes on Stable or 5 minutes on Main and Nightly. Checks and explicit switches always request the index again. Development builds refresh the index and retry with the newer build if the cached archive has been retired. A failed refresh leaves the installation unchanged. The optional `--pre` release candidate search still uses GitHub REST.

| Task | Command |
| --- | --- |
| Check now without installing | `coppertoys upgrade --check` |
| Upgrade without the local cache | `coppertoys upgrade --refresh` |
| Preview a switch without changing the active environment | `coppertoys upgrade --channel main --check` |
| Switch to Main | `coppertoys upgrade --channel main` |
| Switch to Nightly | `coppertoys upgrade --channel nightly` |
| See the installed channel and development commit without a network request | `coppertoys status` |
| Follow the current channel | `coppertoys upgrade` |
| Return to the latest stable release, including an older package version | `coppertoys upgrade --channel stable` |
| Swap the current and previous environments and their channels | `coppertoys rollback` |

The four packages and linked Skill switch together. Restart agent and Python sessions after switching. Use `ctc --build-info` or `coppertoys.installation_info()` to distinguish development builds with identical package versions. The native solver and Pro installation are separate.

For a fresh development install, download the latest stable script above and run `sh install.sh --channel main` or `.\install.ps1 -Channel main`, using `nightly` to select Nightly. To recover if a development build cannot launch, rerun the latest stable installer without arguments. This also works when there is no previous installation. Keep managed environments outside your project directory.

### Updates and removal

Run these commands individually. Plain upgrades follow the active channel. Use `--pre` to include public candidates or `--version` with a published version to select a particular managed release. Drafts are unavailable through the public installer.

```sh
coppertoys upgrade --check
coppertoys upgrade
coppertoys upgrade --pre
coppertoys rollback
```

Each version has an isolated environment under `~/.local/share/coppertoys/managed/versions`. The installer verifies a new environment before switching the `current` link. Rollback swaps the active installation with the previous one. Stable environments are retained. After an upgrade, the manager removes obsolete development environments except the active and previous ones. Busy SDK environments are deferred. An explicit release or RC selection follows Stable on subsequent plain upgrades. Restart agent sessions after switching.

For a trusted local candidate, verify all release files in an empty download directory with `shasum -a 256 -c SHA256SUMS`. Run `sh install.sh --from-dir "$PWD"` in Bash or `.\install.ps1 -FromDir .` in PowerShell. Alternatively, use `coppertoys upgrade --from-dir "$PWD"` from an existing managed installation. This still needs network access for the runtime and uncached dependencies.

To remove the managed runtime, cached files, version directories and owned command and Skill links, run `coppertoys uninstall --yes`. On Windows, close other CopperToys sessions first. Removal finishes after the launcher exits. Remove any PATH entry you added manually. Keep projects outside the managed directory. Desktop receipts and unrelated links are preserved. Manual wheel installations use their original package manager for updates and removal.

## Install from GitHub Releases

The manual installation option allows selecting individual packages from GitHub Releases.

Choose one version from [GitHub Releases](https://github.com/chihosin/coppertoys/releases). Its notes include commands with exact filenames. Download the attachments into an empty directory. A release contains 12 files including four wheels, four source distributions, `install.sh`, `install.ps1`, `constraints.txt` and `SHA256SUMS`. Skip GitHub's automatic source archives. Open Bash there and stop if any checksum fails.

```sh
shasum -a 256 -c SHA256SUMS
```

Use Python 3.12 and [uv](https://docs.astral.sh/uv/). Install the local SDK and Cruncher wheels together. Third-party dependencies still come from your normal Python index.

```sh
uv venv --python 3.12 .venv
. .venv/bin/activate
sdk=(./coppertoys-*.whl)
uv pip install "${sdk[0]}[design,solid,films,typeface,profile]" ./coppertoys_cruncher-*.whl
coppertoys --version
ctc version
```

For [thermal analysis](../packages/coppertoys_kitherm/README.md), install KiTherm in the same environment. Omit `[solver]` for conversion only.

```sh
thermal=(./coppertoys_kitherm-*.whl)
uv pip install "${thermal[0]}[solver]"
coppertoys-kitherm --help
```

For [electromagnetic analysis](../packages/coppertoys_openems/README.md#try-a-reference-line), install the adapter. Solving requires a separate openEMS installation.

```sh
uv pip install ./coppertoys_openems-*.whl
coppertoys-openems --help
uv pip check
```

## Local installation

Clone the [repository](https://github.com/chihosin/coppertoys) and
run these commands from the root. No real board or editor is needed.
The LED example cross-checks three LED circuit components, seven pins and
three nets against the PCB constraints. J1 must stay locked.

```sh
uv sync --locked --python 3.12 --all-packages --all-extras
. .venv/bin/activate
python examples/check_led.py
```

The full workspace including Gerbonara film readback supports Python
3.12–3.14. Python 3.11 can install the base SDK and workflow packages.
The full sync includes SciPy and Gmsh. On Linux the Gmsh runtime may
need libGLU.

## Inspect a board without opening the editor

Keep the entire folder containing the `.eprj3` manifest together.
Offline commands see the last saved state. Native checks and writeback
need the EasyEDA Pro desktop client. Work on fresh HALF_OFFLINE copies.
This independent project does not ship the editor or customer designs.

Set `MANIFEST` to the absolute path to the saved manifest. Run from outside
its folder. This reads the complete directory and prints the digest and
available boards. Record the digest before making a copy.

```sh
export MANIFEST="/path/to/project/board.eprj3"
coppertoys native-index --path "$MANIFEST"
```

The same inspection from Python uses only the base SDK.

```python
import os
from coppertoys import Project

project = Project.read(os.environ["MANIFEST"])
print(project.digest)
for board in project.boards.values():
    print(board.uuid)
```

## Review a single-board project

Set MANIFEST to the absolute path of a saved manifest. Use a project with linked schematics and run these commands outside its folder. OUT is a fresh temporary directory. The first query computes the directory digest. The remaining steps inspect the project, generate navigable drawings, export Gerbers and drills, then recalculate from the same inputs for verification.

```sh
OUT="$(mktemp -d)"
coppertoys native-index --path "$MANIFEST" > "$OUT/summary.json"
ctc health --path "$MANIFEST"
ctc design --path "$MANIFEST" --out "$OUT/review"
ctc fab --path "$MANIFEST" --out "$OUT/films"
ctc fab --path "$MANIFEST" --out "$OUT/films" --verify
```

For multiple boards, find the Board UUID in the summary and pass `--board` where supported. Independent film generation and Pro verification are separate workflows. Before factory handoff, follow the [production package checks](Fabrication.md) to bind the saved revision, native receipts and assembly plan. Review supplier codes, ERC warnings, hand-soldered parts and unpopulated positions.

## Use with a coding agent

Run one command to link both Skills under `~/.agents/skills`. Open a new session in Codex or another agent that reads this directory.

```sh
coppertoys skill install
```

Use `$coppertoys` for design work. For guidance, try `$coppertoys-help I have a schematic. What should I check before layout?` See the [agent guide](guides/agent.md) for more examples.

To install just one Skill, add `--name coppertoys` or `--name coppertoys-help`. Use `--agent claude` for `~/.claude/skills` or `--dir /path/to/skills` for another directory. Existing files, unrelated links and legacy Codex installations under `~/.codex/skills` are protected. If either destination conflicts, the command rolls back links created in that run.

Each directory link keeps its references together and follows managed upgrades and rollbacks. For a manual installation it points directly to the installed SDK. Run `coppertoys skill path` to locate the current SKILL.md. Add `--name coppertoys-help` to locate the bundled guide even when unlinked. The Python equivalents are `coppertoys.skill_path()` and `coppertoys.skill_path(name="coppertoys-help")`.

`skill status` and `skill uninstall` still target `coppertoys` by default. Select the guide with `coppertoys skill status --name coppertoys-help` or `coppertoys skill uninstall --name coppertoys-help`. Supply the same `--agent` or `--dir` when applicable. When switching to a build without help, the updated manager removes its registered help links and reports their locations. Run `coppertoys skill install` again after returning to a compatible build. Older installers cannot manage these links. Remove help with the supporting manager before using an older installer.

The Skill directs agents to group temporary copies, scripts, checks and artwork in one directory per task under `~/.cache/coppertoys/`. Files inside the project affect its digest even when Git ignores them. For files you want to keep, specify a delivery directory outside the project.

Use the same Python environment for the SDK and CLI. Start a new agent session with the environment available. Try this request
after setting MANIFEST.

> Use `$coppertoys` to inspect the saved project at `$MANIFEST`. Report its
> layers, available copper evidence and unconnected nets. List any checks
> that need Pro. Show me the layout rules and fixed components to confirm
> before placement. Keep this review read-only.

## Native operation limits

Use the installed official Pro client and the SDK JavaScript Bridge. Run `coppertoys doctor --native-only` first. Write only to fresh HALF_OFFLINE copies. Verify path, session, board and saved digest before and after each operation. Offline results exclude unsaved changes. Preserve originals and user windows.

- Native production package verification covers two-layer boards. Inner and outer film checks for multilayer through-hole boards cannot qualify blind or buried vias or authorize multilayer production.
- [Assembly variants](Assembly.md) use external configuration. [3D exports](SOLID.md) use bound models. Outlines without models cannot establish assembly clearance. Official model embedding, native variant persistence and standalone plugin installation remain unverified.
- A [saved project index](../contracts/README.md) cannot establish continuity. [Physical copper checks](Stackup.md) and native DRC still require electrical testing on actual boards.

## Python scripts and state

Import the SDK using `from coppertoys import EasyEDADesign`. Run `coppertoys` or `python -m coppertoys`. Run `coppertoys skill install` in this environment to link both Skills.

Desktop receipts default to the platform's `coppertoys` state directory. Set `COPPERTOYS_STATE_DIR` to override the location.
