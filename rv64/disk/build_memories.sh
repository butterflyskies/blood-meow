#!/bin/sh
# From the repository root, build an opt-in disk shell in a scratch directory.
set -eu
out=${1:?usage: sh rv64/disk/build_memories.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
./build.sh "$out/meow"
MEOW_DISK=1 sh rv64/kitchen.sh "$out/kitchen.bin"
# Only this variant can decode disk calls. Keep ordinary Curiosity portable.
# The disk boot is still the one-image prompt until step 5 of #100: with the
# FAT16 reader (351 instructions), grants (80) and bytes (123), a split root
# would be about 2,390 of 2,048. Those leave root for the file server then.
test "$(grep -cx '#disk' MEOW/curiosity-alone.masm)" = 1
test -s MEOW/grants-root.masm
sed -e 's/^#disk //g' -e '/^#disk$/r MEOW/grants-root.masm' MEOW/curiosity-alone.masm > "$out/shell.masm"
"$out/meow" -a "$out/shell.masm" MEOW/lib > "$out/shell.meow"
"$out/meow" -a tests/archive/hello.masm > "$out/hello.meow"
"$out/meow" -a MEOW/memories.masm > "$out/memories.meow"
python3 tools/pack_archive.py "$out/boot" shell="$out/shell.meow" \
    hello="$out/hello.meow" memories="$out/memories.meow" --grant memories=2026.TXT
