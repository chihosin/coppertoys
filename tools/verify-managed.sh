#!/usr/bin/env bash
# Exercise the generated installer on a disposable HOME with the exact candidate.
set -euo pipefail
dist="$(cd "${1:?expected candidate directory}" && pwd)"
tools="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
export HOME="$work/home" PATH="$work/home/.local/bin:$PATH"
mkdir -p "$HOME"
cd "$work"
unset VIRTUAL_ENV PYTHONPATH
if [[ -n "${COPPERTOYS_TEST_MAIN_SHA:-}" ]]; then
    sh "$dist/install.sh" --channel main
    coppertoys status > fresh.json
    grep -q "$COPPERTOYS_TEST_MAIN_SHA" fresh.json
fi
sh "$dist/install.sh" --from-dir "$dist"
coppertoys doctor --install
coppertoys feedback bug > feedback.json
grep -q local_draft feedback.json
coppertoys python -c 'import coppertoys, coppertoys_cruncher, coppertoys_kitherm, coppertoys_openems'
coppertoys skill install
test -s "$HOME/.agents/skills/coppertoys-help/SKILL.md"
test -s "$HOME/.agents/skills/coppertoys/SKILL.md"
if [[ ! -f "$dist/manifest.json" ]]; then
    COPPERTOYS_TEST_HOME="$HOME" coppertoys python -IB "$tools/verify_channels.py" "$dist"
fi
coppertoys uninstall --yes
test ! -L "$HOME/.local/bin/coppertoys"
test ! -L "$HOME/.agents/skills/coppertoys"
test ! -L "$HOME/.agents/skills/coppertoys-help"
test ! -e "$HOME/.local/share/coppertoys/managed"
