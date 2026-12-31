#!/bin/sh
# Offline tests. Python 3 reads the CLI's JSON and raw bytes, not MEOW instructions.
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d "${TMPDIR:-/tmp}/meow-cli.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
sh vm/test-vm.sh
TMPDIR="$work" ./build.sh "$work/meow"
python3 -B tests/cli.py "$work"
./meow-build MEOW/julia.meow -o "$work/julia"
(cd "$work" && env -i ./julia > boot)
cmp MEOW/boot.txt "$work/boot"
echo 'PASS standalone Julia boot'
