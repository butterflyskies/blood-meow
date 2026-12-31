#!/bin/sh
set -eu
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT
python3 -B rv64/test_frames.py
./build.sh "$work/meow"
for opt in -O0 -O2; do
    sh rv64/build.sh MEOW/julia.meow "$work/julia.elf" "$opt"
    timeout 10 sh rv64/boot.sh "$work/julia.elf" > "$work/serial"
    python3 rv64/check.py "$work/serial" MEOW/boot.txt tests/julia.tsv
done

# Control: change the cancelled PID in MEOW, never the runtime.
sed '/^call 30$/i drop\nnum 3' MEOW/julia.masm > "$work/other.masm"
"$work/meow" -a "$work/other.masm" > "$work/other.meow"
"$work/meow" "$work/other.meow" > "$work/expected"
sh rv64/build.sh "$work/other.meow" "$work/other.elf"
timeout 10 sh rv64/boot.sh "$work/other.elf" > "$work/serial"
grep -Fx 'killed 3' "$work/serial"
grep -Fx '[4] vacuum  WHIRRR' "$work/serial"
sed -e 's/^cancel\t4$/cancel\t3/' -e 's/^resume\t3$/resume\t4/' \
    -e 's/^fault\t3$/done\t4/' tests/julia.tsv > "$work/other.tsv"
python3 rv64/check.py "$work/serial" "$work/expected" "$work/other.tsv"
sh rv64/build.sh MEOW/julia.meow "$work/julia.bin"
timeout 10 sh rv64/boot.sh "$work/julia.bin" > "$work/serial"
python3 rv64/check.py "$work/serial" MEOW/boot.txt tests/julia.tsv
