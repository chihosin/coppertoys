# ![CopperToys](https://raw.githubusercontent.com/chihosin/coppertoys/main/docs/images/logo-horizontal.svg)

**Make EasyEDA Pro programmable.**

Use Python, the command line or a coding agent to work with `.eprj3` projects. Trace a schematic pin to its PCB pads, preview a layout change and check the Gerbers and drill files before you order boards.

[简体中文](https://github.com/chihosin/coppertoys/blob/main/README.zh-CN.md) · [Website](https://coppertoys.chihosin.ink/) · [Install](#install) · [Quick start](#quick-start) · [Agents](https://coppertoys.chihosin.ink/docs/agent/) · [Docs](https://coppertoys.chihosin.ink/docs/)

![Simcom A7680C Shield, a four-layer LTE shield with an A7680C modem, USB-C, SIM socket, antenna and Arduino stacking headers](https://raw.githubusercontent.com/chihosin/coppertoys/main/docs/images/a7680c-shield-hero.png)

[**Simcom A7680C Shield**](https://coppertoys.chihosin.ink/examples/a7680c/) · [Routing](https://coppertoys.chihosin.ink/examples/a7680c/#routing-around-the-antenna) · [RF and USB](https://coppertoys.chihosin.ink/examples/a7680c/#rf-feed-and-usb) · [Thermals](https://coppertoys.chihosin.ink/examples/a7680c/#where-does-the-heat-go)

## What can I do with my board?

[Inspect a saved project](https://coppertoys.chihosin.ink/docs/project/) without opening the editor. If you don't have a project handy, [build the Orbit test board](#quick-start).

| Question | Where to start |
| --- | --- |
| Where does this signal go? | [Match schematic pins to PCB pads](https://coppertoys.chihosin.ink/docs/schematics/#match-a-net-to-its-pads) across sheets, then check the copper path. |
| What constrains a layout change? | [Reuse design rules](https://github.com/chihosin/coppertoys/blob/main/examples/README.md#reuse-layout-rules-before-placement), lock connectors and mounting holes, then [preview the change](https://coppertoys.chihosin.ink/docs/design/#preview-a-candidate). |
| Which traces need a closer look? | [Screen routing, copper and editable legends](docs/sdk/pcb-inspection.md#review-a-board-during-design) with `coppertoys pcb review --path "$MANIFEST"`. [Draw individual layers and check trace angles](https://coppertoys.chihosin.ink/docs/inspection/). Compare alternatives with [RF or thermal simulations](https://coppertoys.chihosin.ink/docs/simulation/). |
| Do the files match the board I want to order? | [Verify Gerbers and drills](https://coppertoys.chihosin.ink/docs/fabrication/), then review the [assembly tables](https://github.com/chihosin/coppertoys/blob/main/docs/Assembly.md) and [3D model](https://coppertoys.chihosin.ink/docs/fabrication/#3d-preview). |

## Install

The first stable release is [v0.6.0](https://github.com/chihosin/coppertoys/releases/tag/v0.6.0). See [local installation](docs/GettingStarted.md#local-installation) to work from source.

The installer sets up Python 3.12, the SDK, Cruncher, KiTherm and the openEMS adapter under `~/.local` for your user account.

Stable is the default. Switch to [Main or Nightly](https://coppertoys.chihosin.ink/docs/start/#updates) with `coppertoys upgrade --channel main` or `coppertoys upgrade --channel nightly`. Return with `coppertoys upgrade --channel stable`.

**Linux and macOS**

```sh
curl -fsSL https://coppertoys.chihosin.ink/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
coppertoys doctor --install
```

**Windows x64 · PowerShell 5.1 or 7**

```powershell
irm https://coppertoys.chihosin.ink/install.ps1 | iex
coppertoys doctor --install
```

To keep the commands available in new terminals, [set your user PATH](https://coppertoys.chihosin.ink/docs/start/#managed-installation).

- **Coding agents** · Run `coppertoys skill install` and start a new session in Codex or another agent that reads `~/.agents/skills`. Use `$coppertoys` for design work or [`$coppertoys-help`](src/py/coppertoys/skills/coppertoys-help/SKILL.md) for step-by-step guidance.
- **Desktop and RF simulation** · [Set up EasyEDA Pro and openEMS](https://coppertoys.chihosin.ink/docs/start/#managed-installation), then run `coppertoys doctor --all`. Windows uses separately installed native tools.
- **Thermal analysis** · The installer includes KiTherm solver dependencies except on Linux ARM64, which supports model conversion only.

## Quick start

Build **Orbit**, a two-layer test board you can inspect without EasyEDA Pro.

From a local checkout with the virtual environment active, set `OUT="$(mktemp -d)"` in Bash and run `python examples/orbit.py "$OUT/orbit"`. For a managed installation, use the download commands below.

**Linux and macOS**

```sh
OUT="$(mktemp -d)"
curl -fsSL https://raw.githubusercontent.com/chihosin/coppertoys/v0.6.0/examples/orbit.py -o "$OUT/orbit.py"
coppertoys python "$OUT/orbit.py" "$OUT/orbit"
echo "$OUT/orbit"
```

**Windows PowerShell**

```powershell
$OUT = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $OUT | Out-Null
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/chihosin/coppertoys/v0.6.0/examples/orbit.py -OutFile "$OUT\orbit.py"
coppertoys python "$OUT\orbit.py" "$OUT\orbit"
Write-Output "$OUT\orbit"
```

Open **board.svg** and **copper.svg** in the printed directory. The script checks 73 pads, 152 track segments and 33 vias. Expect zero shorts, disconnected nets and open track ends. Continue with [the 3D viewer, fabrication files and thermal simulation](https://coppertoys.chihosin.ink/examples/orbit/).

Already have a project? [Inspect a saved board](https://coppertoys.chihosin.ink/docs/project/).

## One net, three ways to inspect it

Which pads connect to USB D+? In Bash, [set the manifest path and Board UUID](https://coppertoys.chihosin.ink/docs/project/), then replace `USB_DP` with the net name on your board.

### Command line

Look for `pins` in the [CLI](https://coppertoys.chihosin.ink/docs/reference/#command-line) output. Each entry identifies a component, pin, pad and source location.

```sh
export NET="USB_DP"
coppertoys native-index --path "$MANIFEST" --board "$BOARD" --net "$NET"
```

### Python

Use the [Python SDK](https://coppertoys.chihosin.ink/docs/reference/#python-sdk) in the same terminal to print one row per pad.

```python
from os import environ
from coppertoys import Project

project = Project.read(environ["MANIFEST"])
pcb = project.board(environ["BOARD"]).pcb
for pin in pcb.connections(environ["NET"])["pins"]:
    print(pin["ref"], pin["pin"], pin["pad"])
```

### Work with a coding agent

The Python SDK includes a [Skill](https://github.com/chihosin/coppertoys/blob/main/src/py/coppertoys/skills/coppertoys/SKILL.md) with design and verification instructions. [Connect it to your agent](https://coppertoys.chihosin.ink/docs/agent/), then try a read-only review.

> Which pads belong to USB D+ on this board? List each component, pin and pad with its source file and line number. Tell me how to check the copper path. Leave the project unchanged.

Your agent can [draft feedback](https://coppertoys.chihosin.ink/docs/agent/#report-a-problem) about missing tools, confusing steps or errors. Review the title and body, then choose to submit publicly, edit or skip.

## How it works

1. **Identify the revision.** Offline tools read the last saved project folder. Use `coppertoys native-index` to record its digest and select the Board and PCB.
2. **Preview changes.** Query parts, nets and rules with the [Python SDK](https://coppertoys.chihosin.ink/docs/reference/#python-sdk). Review proposed edits and keep the original intact.
3. **Verify a copy.** Use a fresh **HALF_OFFLINE** copy in EasyEDA Pro. Refill copper, save and reopen. Run the editor's design rule check (DRC) and inspect the resulting copper independently.
4. **Review the outputs.** Use [Cruncher](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/README.md) commands such as `ctc fab` to generate manufacturing files. Check layer order, holes and the assembly variant.

The schematic tells you which pins should connect. A copper check tells you whether a conductive path joins them. Before ordering, review [what each check covers](https://coppertoys.chihosin.ink/docs/verification/) and your manufacturer's requirements.

## PCB design for the Simcom A7680C Shield

The shield started with a two-sheet circuit and fixed mechanical constraints. CopperToys helped place the components, route 41 nets and check the copper after refill. Follow the yellow RF feed on the top layer and the blue USB pair on the bottom.

![Simcom A7680C Shield top and mirrored bottom copper. Orange highlights the VBAT and 5 V pours. Blue marks USB and yellow marks RF.](https://raw.githubusercontent.com/chihosin/coppertoys/main/docs/images/a7680c-shield-routing.png)

A 45° branch on the STATUS net passed the editor's DRC. [See how the centerline check caught it](https://coppertoys.chihosin.ink/examples/a7680c/#a-junction-that-passed-drc).

## RF and USB

Follow the bright trace from the modem to the matching network. The [experimental openEMS adapter](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_openems/README.md) uses the saved copper and layer stack to show how the electric field changes with frequency.

![Electric field 0.4 mm above the Simcom A7680C Shield at 900 MHz, 1.8 GHz and 2.6 GHz on one relative scale](https://raw.githubusercontent.com/chihosin/coppertoys/main/docs/images/a7680c-shield-field.png)

The antenna pads are open in this simulation. [Inspect the feed and four-port USB results](https://coppertoys.chihosin.ink/examples/a7680c/#rf-feed-and-usb) or [try a reference line](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_openems/README.md#try-a-reference-line) without a board of your own.

## Thermal analysis

**Where would you put a temperature probe?** At the same 3 W heat load, the [KiTherm simulation](https://coppertoys.chihosin.ink/examples/a7680c/#where-does-the-heat-go) predicts a different hotspot for each supply path. With 5 V from the header, regulator U1 reaches 124.3 °C. On USB-C, diode D10 leads at 98.9 °C.

![Two simulated temperature fields at 25 °C ambient. The hotspot moves from the regulator near the antenna to the input diode near USB-C.](https://raw.githubusercontent.com/chihosin/coppertoys/main/docs/images/a7680c-shield-thermal.png)

The values are simulated package temperatures under sustained transmission. [Review the assumptions](https://coppertoys.chihosin.ink/examples/a7680c/#where-does-the-heat-go) or [run a thermal example locally](https://coppertoys.chihosin.ink/examples/orbit/#which-part-gets-hottest).

## Tools and licenses

CopperToys is an independent project. Original work © 2026 Chiho Sin. See the [third-party notices](https://github.com/chihosin/coppertoys/blob/main/THIRD_PARTY_NOTICES.md) for file-specific attribution and licenses.

The [Python SDK](https://coppertoys.chihosin.ink/docs/reference/#python-sdk) and [Cruncher CLI](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_cruncher/README.md) use the [MIT license](https://github.com/chihosin/coppertoys/blob/main/LICENSE). The [openEMS adapter](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_openems/README.md) is also MIT-licensed and requires a separate solver installation for simulation. The optional [thermal package](https://github.com/chihosin/coppertoys/blob/main/packages/coppertoys_kitherm/NOTICE.md) includes KiTherm under GPL-3.0-or-later. EasyEDA Pro is installed separately.

[Examples](https://coppertoys.chihosin.ink/examples/) · [Contribute](https://github.com/chihosin/coppertoys/blob/main/CONTRIBUTING.md) · [Report an issue](https://github.com/chihosin/coppertoys/issues/new/choose) · [Security](https://github.com/chihosin/coppertoys/blob/main/SECURITY.md) · [Changelog](https://github.com/chihosin/coppertoys/blob/main/CHANGELOG.md) · [Third-party notices](https://github.com/chihosin/coppertoys/blob/main/THIRD_PARTY_NOTICES.md)
