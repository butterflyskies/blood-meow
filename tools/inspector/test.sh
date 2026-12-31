#!/bin/sh
set -eu
cd "$(dirname "$0")"
meow=$1
julia=$2
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
check() {
    printf '%s\n' "$3" > "$work/cat.masm"
    "$meow" -a "$work/cat.masm" > "$work/cat"
    status=0
    (cd "$work" && "$meow" inspect cat) > "$work/log" || status=$?
    test "$status" = "$1"
    printf 'cat: %s\n' "$2" > "$work/expected"
    cmp "$work/expected" "$work/log"
}
check 0 '🐈 may come in' 'text "I just want to sit in this box."
say'
check 0 '🐈 may come in' 'num 1
unless 1
call 2
label 1
ret
label 2
ret'
check 1 '🫳 pushed off the table. line 2: chases its own tail (jumps back to line 1)' 'label 1
jump 1'
check 1 '🫳 pushed off the table. line 3: chases its own tail (jumps back to line 1)' 'label 1
num 0
unless 1'
check 1 "🫳 pushed off the table. line 3: calls backwards to line 2, so it might never come home" 'ret
label 1
call 1'
check 1 '🫳 pushed off the table. line 1: more than one cat in here (yield)' 'yield'
printf 'MEOW MEOW MeoW\n' > "$work/cat"
status=0
(cd "$work" && "$meow" inspect cat) > "$work/log" || status=$?
test "$status" = 1
printf "cat: 🫳 pushed off the table. line 1: wants a call it wasn't given at the door (sys9)\n" > "$work/expected"
cmp "$work/expected" "$work/log"
# Nine lives is a good cat, but it loops. Julia keeps more than one cat.
for src in "$PWD/nine-lives.meow" "$julia"; do
    status=0
    "$meow" inspect "$src" > "$work/log" || status=$?
    test "$status" = 1
done
printf 'woof\n' > "$work/dog"
status=0
(cd "$work" && "$meow" inspect dog) > "$work/log" || status=$?
test "$status" = 1
printf "dog: 🫳 pushed off the table. line 1: that isn't a meow program\n" > "$work/expected"
cmp "$work/expected" "$work/log"
# A bad byte is reported by its offset, not as a line.
printf 'meow meow\n\377' > "$work/fur"
status=0
(cd "$work" && "$meow" inspect fur) > "$work/log" || status=$?
test "$status" = 1
printf "fur: 🫳 pushed off the table. byte offset 10: that isn't UTF-8 text\n" > "$work/expected"
cmp "$work/expected" "$work/log"
status=0
"$meow" inspect "$work/missing" > "$work/log" 2> "$work/error" || status=$?
test "$status" = 2
test ! -s "$work/log"
echo 'PASS cat inspector'
