#!/bin/sh
# Offline tests. Python 3 reads the CLI's JSON and raw bytes, not MEOW instructions.
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d "${TMPDIR:-/tmp}/meow-cli.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
sh vm/test-vm.sh
TMPDIR="$work" ./build.sh "$work/meow"
python3 -B tests/cli.py "$work"
sh hairball/test.sh "$work/meow" "$PWD/MEOW/julia.meow"
sh tools/inspector/test.sh "$work/meow" "$PWD/MEOW/julia.meow"
./meow-build MEOW/julia.meow -o "$work/julia"
(cd "$work" && env -i ./julia > boot)
cmp MEOW/boot.txt "$work/boot"
echo 'PASS standalone Julia boot'
for p in wait resume; do
    "$work/meow" llvm "probes/$p.meow" > "$work/$p.ll"
    for opt in 0 2; do
        clang -O"$opt" -Wall -Wextra -Werror -Wno-override-module llvm/replay.c "$work/$p.ll" -o "$work/probe"
        "$work/probe" "$p" < tests/julia.tsv
    done
done
