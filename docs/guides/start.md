# Install and run Orbit

## Managed installation

Install the [stable release](https://github.com/chihosin/coppertoys/releases/latest) as a regular user. It includes Python 3.12, the SDK, Cruncher, KiTherm and the openEMS adapter. The [Pro desktop client and openEMS solver](../GettingStarted.md#optional-native-tools) are separate installations.

### Linux and macOS

```sh
curl -fsSL https://github.com/chihosin/coppertoys/releases/latest/download/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
coppertoys doctor --install
```

Add the `export PATH` line to your shell profile for future sessions. Linux ARM64 supports thermal model conversion only.

### Windows x64

Use PowerShell 5.1 or 7 with a local NTFS profile.

```powershell
irm https://github.com/chihosin/coppertoys/releases/latest/download/install.ps1 | iex
coppertoys doctor --install
```

Add `%USERPROFILE%\.local\share\coppertoys\managed\current\commands` to your user PATH for new terminals.

## Quick start

Generate a two-layer test board without opening the editor. Keep this terminal open for the [Orbit walkthrough](../Orbit.md).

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

Open `board.svg` and `copper.svg` in the printed directory. Expect 73 pads, 152 track segments, 33 vias and zero shorts, disconnected nets or open ends.

## Updates

Run `coppertoys status` to see the active channel and package versions. New installations use Stable. Run `coppertoys upgrade --check` to check for updates and `coppertoys upgrade` to install them on the current channel.

To try a [tested Main build](https://github.com/chihosin/coppertoys/releases/tag/main-builds), run `coppertoys upgrade --channel main`. Switch back with `coppertoys upgrade --channel stable`. Main can contain changes beyond the latest release. Check the commit in `status` before following a development-only example. To follow the [Nightly build](https://github.com/chihosin/coppertoys/releases/tag/nightly-builds) produced by scheduled CI each night, run `coppertoys upgrade --channel nightly`.

Stable, Main and Nightly can check for updates without GitHub REST access. Downloads still need a network connection. See [channel selection and rollback](../GettingStarted.md#release-channels).
