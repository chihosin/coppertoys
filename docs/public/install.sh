#!/bin/sh
# Wait for a complete download before starting the stable release installer.
set -eu
installer=$(curl -fsSL https://github.com/chihosin/coppertoys/releases/latest/download/install.sh)
printf '%s\n' "$installer" | sh -s -- "$@"
