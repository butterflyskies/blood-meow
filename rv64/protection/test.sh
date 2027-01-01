#!/bin/sh
# Opt in from the repository root with sh rv64/protection/test.sh.
set -eu
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT
sh rv64/protection/build.sh "$work/first-paw.elf"
timeout 10 sh rv64/boot.sh "$work/first-paw.elf" > "$work/serial"
cmp - "$work/serial" <<'EXPECTED'
worker U: wrote 73, store to sibling trapped (cause 7)
sibling U: read 7, wrote 8, returned (cause 8)
EXPECTED
cat "$work/serial"
