#!/bin/sh
# Compare raw bytes; neither text decoding nor shell variables preserve NUL.
set -eu
work=$1
"$work/meow" -a tests/bytes-lt.masm > "$work/bytes.meow"
sed 's/^emit$/sys38/; s/^lt$/sys39/' tests/bytes-lt.masm > "$work/numeric.masm"
"$work/meow" -a "$work/numeric.masm" | cmp - "$work/bytes.meow"
"$work/meow" -d "$work/bytes.meow" > "$work/listing"
grep -qx emit "$work/listing"
grep -qx lt "$work/listing"
python3 -c 'import sys; sys.stdout.buffer.write(b"[" + bytes(range(256)) + b"]\n1\n0\n0\n")' > "$work/bytes.expected"
"$work/meow" "$work/bytes.meow" > "$work/bytes.out"
cmp "$work/bytes.expected" "$work/bytes.out"
timeout 10 sh rv64/boot.sh "$work/kitchen.bin" "$work/bytes.meow" > "$work/bytes.out"
cmp "$work/bytes.expected" "$work/bytes.out"
for opt in -O0 -O2; do
    sh rv64/build.sh "$work/bytes.meow" "$work/bytes.elf" "$opt"
    timeout 10 sh rv64/boot.sh "$work/bytes.elf" > "$work/bytes.out"
    cmp "$work/bytes.expected" "$work/bytes.out"
done
echo 'PASS emit and lt: all 256 bytes and signed extremes on host, kitchen and AOT'
