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

# The same swap, typed at the prompt. Same kitchen, Curiosity and keys both times.
# A cat is awake throughout, and the shell is still there after a crash.
# Curiosity is two images, root and the shell; the programs it may run are the
# manifest's and the ones these tests bring.
sh rv64/curiosity.sh "$work/meow" MEOW/curiosity.masm "$work/c" foreground:counter foreground:crash hello2 \
    foreground:abcdefghijkl job:nap
curiosity="curiosity=$work/c/curiosity.meow shell=$work/c/shell.meow keeper=$work/c/keeper.meow"
printf '%s\n' ls 'run hello' ls 'start mochi' 'run crash' 'run  counter ' 'run hell' 'run hellos' \
    'run shell' run report 'pet mochi' quit > "$work/keys"
for greeting in butterfly moon; do
    hello=hello
    if [ "$greeting" = moon ]; then hello=hello-alt; fi
    python3 tools/pack_archive.py "$work/boot" $curiosity \
        hello="$work/$hello.meow" counter="$work/counter.meow" crash="$work/crash.meow"
    timeout 30 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" < "$work/keys" > "$work/raw"
    sed '/^@clock/,$d' "$work/raw" > "$work/out"
    sed "s/^Hello, butterfly!$/Hello, $greeting!/" tests/archive/prompt.expected | diff -u - "$work/out"
    echo "PASS typed run: Hello, $greeting!"
done

# A name the prompt can't type must not launch a program whose name it can.
# With root, the shell and the keeper, eight images leave room for five more, so
# the near names come in two archives.
for near in "hello_=$work/crash.meow" "Hello=$work/crash.meow"; do
python3 tools/pack_archive.py "$work/boot" $curiosity hello="$work/hello.meow" \
    hello2="$work/counter.meow" "$near" \
    abcdefghijkl="$work/counter.meow" abcdefghijklm="$work/crash.meow"
for name in hello3 hello_ Hello abcdefghijklm 'hello 2' hell; do
    printf 'run %s\nrun abcdefghijkl\nquit\n' "$name" |
        timeout 30 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" > "$work/raw"
    sed '/^@clock/,$d; 1,2d' "$work/raw" > "$work/out"
    printf '%s\n' 'no such program. try ls' 'curiosity> run abcdefghijkl' counter 1 \
        'curiosity> quit' 'goodnight!' | diff -u - "$work/out"
done
done
printf 'run hello2\nquit\n' | timeout 30 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" > "$work/raw"
sed -n '3,4p' "$work/raw" | tr '\n' ' ' | grep -Fxq 'counter 1 '
echo 'PASS near names launch nothing'

# Background jobs, typed as the guest's own clock goes by.
printf 'label 1\nyield\njump 1\n' > "$work/nap.masm"
"$work/meow" -a "$work/nap.masm" > "$work/nap.meow"
python3 tools/pack_archive.py "$work/boot" $curiosity hello="$work/hello.meow" \
    hello2="$work/counter.meow" nap="$work/nap.meow"
timeout 60 python3 -B rv64/type_jobs.py "$work/kitchen.bin" "$work/boot"

# The last job ID root gives, 2^24 - 1, still reads back through kill.
sed '/^# The next job ID/{n;s/^num 1$/num 16777215/;}' MEOW/curiosity.masm > "$work/late.masm"
sh rv64/curiosity.sh "$work/meow" "$work/late.masm" "$work/late"
python3 tools/pack_archive.py "$work/boot" curiosity="$work/late/curiosity.meow" \
    shell="$work/late/shell.meow" keeper="$work/late/keeper.meow" hello="$work/hello.meow"
printf '%s\n' 'spawn hello' 'kill 16777215' 'spawn hello' ps 'run hello' quit |
    timeout 30 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" | tr '\r' '\n' |
    sed '/^@clock/,$d; /^ *$/d; /^curiosity> $/d; /^curiosity> /d; 1d' > "$work/out"
printf '%s\n' 'job 16777215, hello' 'job 16777215, hello stopped' 'that was the last job number' \
    'Hello, butterfly!' 'hello done' 'goodnight!' | diff -u - "$work/out"
echo 'PASS last job number'

# A child that asks for sys34 gets the same answer on both paths.
printf 'num 1\nnum 0\nsys2\nresume\nsay\nsay\nret\nlabel 1\nsys34\nret\n' > "$work/ask.masm"
"$work/meow" -a "$work/ask.masm" > "$work/ask.meow"
sh rv64/build.sh "$work/ask.meow" "$work/ask.elf"
for boot in "$work/kitchen.bin $work/ask.meow" "$work/ask.elf"; do
    timeout 10 sh rv64/boot.sh $boot > "$work/out"
    printf '%s\n' -1 'line 9 (sys34): pop from empty list' | diff -u - "$work/out"
done

# A full image ending in yield must not spill into its neighbour when
# resumed. The child's fault must refer to yield, not the parent's resume.
printf 'num 1\nnum 0\nsys34\nsave 1\nglobal 1\nresume\nsay\nglobal 1\nresume\nsay\nsay\nret\n' > "$work/root.masm"
# Seven blank lines distinguish the source line from the instruction count.
# She jumps over the filler, so it can be the shortest instruction there is:
# an image's length is two bytes in the archive, and MAX_CODE labels numbered
# one by one would be longer than that.
max_code=$(sed -n 's/.*\bMAX_CODE=\([0-9]*\).*/\1/p' rv64/loader.c)
{ awk -v n=$((max_code-3)) 'BEGIN { for(i=0;i<7;i++) print ""; print "jump 1"; for(i=0;i<n;i++) print "drop"; print "label 1" }'; echo yield; } > "$work/edge.masm"
for f in root edge; do
    "$work/meow" -a "$work/$f.masm" > "$work/$f.meow"
done
python3 tools/pack_archive.py "$work/boot" root="$work/root.meow" edge="$work/edge.meow" next="$work/hello.meow"
timeout 10 sh rv64/boot.sh "$work/kitchen.bin" "$work/boot" > "$work/out"
printf '1\n-1\nedge:line %d (yield): fell off image\n' $((max_code+7)) | cmp - "$work/out"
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
