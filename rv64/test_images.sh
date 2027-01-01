#!/bin/sh
# Test one unchanged kitchen with two archives, swapping only hello.
set -eu
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT
clang -std=c11 -O2 -Wall -Wextra -Werror rv64/test_archive.c -o "$work/check"
"$work/check"
./build.sh "$work/meow"
sh rv64/kitchen.sh "$work/kitchen.bin"
for f in supervisor hello hello-alt counter crash; do
    "$work/meow" -a "tests/archive/$f.masm" > "$work/$f.meow"
done
for variant in pair swapped; do
    hello=hello
    if [ "$variant" = swapped ]; then hello=hello-alt; fi
    python3 tools/pack_archive.py "$work/boot" supervisor="$work/supervisor.meow" \
        hello="$work/$hello.meow" counter="$work/counter.meow" crash="$work/crash.meow"
    timeout 10 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" > "$work/out"
    # Silence until both workers yield; each returns through its own call.
    expected=tests/archive/$variant.expected
    {
        printf '4\nsupervisor\nhello\ncounter\ncrash\n0\n0\n0\n-1\n1\n1\n'
        sed -n '1,2p' "$expected"
        echo 0
        sed -n '3,4p' "$expected"
        echo 0
        echo 'crash:line 3 (drop): pop from empty list'
    } > "$work/expected"
    diff -u "$work/expected" "$work/out"
    echo "PASS archive $variant: $(head -1 "$expected")"
done

# A full image ending in yield must not spill into its neighbour when
# resumed. The child's fault must refer to yield, not the parent's resume.
printf 'num 1\nnum 0\nsys34\nsave 1\nglobal 1\nresume\nsay\nglobal 1\nresume\nsay\nsay\nret\n' > "$work/root.masm"
# Seven blank lines distinguish the source line from the instruction count.
{ awk 'BEGIN { for(i=0;i<7;i++) print ""; for(i=0;i<1023;i++) print "label " i }'; echo yield; } > "$work/edge.masm"
for f in root edge; do
    "$work/meow" -a "$work/$f.masm" > "$work/$f.meow"
done
python3 tools/pack_archive.py "$work/boot" root="$work/root.meow" edge="$work/edge.meow" next="$work/hello.meow"
timeout 10 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" > "$work/out"
printf '1\n-1\nedge:line 1031 (yield): fell off image\n' | cmp - "$work/out"
echo 'PASS suspended image boundary'

# Even a valid target cannot be launched from inside a worker.
printf 'num 2\nnum 0\nsys34\nret\n' > "$work/child.masm"
printf 'num 1\nnum 0\nsys34\nresume\nsay\nsay\nret\n' > "$work/root.masm"
for f in root child; do
    "$work/meow" -a "$work/$f.masm" > "$work/$f.meow"
done
python3 tools/pack_archive.py "$work/boot" root="$work/root.meow" child="$work/child.meow" next="$work/hello.meow"
timeout 10 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" > "$work/out"
printf '%s\n' -1 'child:line 3 (sys34): only the root may launch an image' | cmp - "$work/out"
echo 'PASS root-only image launch'

# Same child in both archives: answer with the word on top, then print the
# reply. A plain first turn must fault the child, not the supervisor.
printf '%s\n' sys20 say ret > "$work/phone.masm"
"$work/meow" -a "$work/phone.masm" > "$work/phone.meow"
for turn in plain valued; do
    {
        printf '%s\n' 'num 1' 'num 7' sys34
        if [ "$turn" = plain ]; then
            printf '%s\n' resume say say
        else
            printf '%s\n' dup 'num 42' sys21 say say 'num 17' sys21 say
        fi
        printf '%s\n' 'text "still here"' say ret
    } > "$work/root.masm"
    "$work/meow" -a "$work/root.masm" > "$work/root.meow"
    python3 tools/pack_archive.py "$work/boot" root="$work/root.meow" phone="$work/phone.meow"
    timeout 10 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" > "$work/out"
    if [ "$turn" = plain ]; then
        printf '%s\n' -1 'phone:line 1 (sys20): value yield to a plain resume' 'still here' | cmp - "$work/out"
    else
        printf '%s\n' 2 42 17 0 'still here' | cmp - "$work/out"
    fi
done
echo 'PASS archive phone: plain resume contains the fault, sys21 exchanges both words'
