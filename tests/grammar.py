"""Both .meow readers against parser/meow.grammar.
usage: grammar.py MEOW [HOST_KITCHEN]   (from the repository root)
"""
import random
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path

MEOW, *KITCHEN = sys.argv[1:]
WORK = tempfile.TemporaryDirectory()
SOURCE = Path(WORK.name, "case.meow")
COMPILE = ["awk", "-v", "lang=c", "-f", "parser/grammar.awk"]


def meow(*args, data=None):
    SOURCE.write_bytes(data)
    return subprocess.run([MEOW, *args, SOURCE], capture_output=True, timeout=20)


def compile_grammar(text):
    path = Path(WORK.name, "case.grammar")
    path.write_text(text)
    return subprocess.run([*COMPILE, path], capture_output=True, text=True, timeout=60)


# The C table is checked in, so a kitchen builds without awk.
grammar = Path("parser/meow.grammar").read_text()
made = compile_grammar(grammar)
assert made.returncode == 0, made.stderr
header = Path("rv64/grammar.h").read_text()
assert made.stdout == header, "rv64/grammar.h is stale: run parser/grammar.awk (see parser/meow.grammar)"

# Grammars the compiler has to refuse: one byte with two meanings, a rule that
# uses itself, a missing rule and a stray bracket.
for bad, why in [("file = 'a':0 | 'a':1 'b'", "could mean"), ("file = a\na = 'x' a", "uses itself"),
                 ("file = nope", "unknown"), ("file = ('a'", "missing )"), ("file = 'a' )", "stray")]:
    ran = compile_grammar(bad + "\n")
    assert ran.returncode and why in ran.stderr, (bad, ran)

# num 65; say; ret, with the first line end replaced. By hand, not by assembler.
FIRST, REST = b"meow mEow meoW", b"MeOW\nMeOw\n"
KEPT = [b"\n", b"\r", b"\r\n", b"\n\n", b"\r\r\n", b" \t\n\t "]
REFUSED = [b"\x0b", b"\x0c", b"\x00", b"\x1c", b"\x85", "\x85".encode(), "\xa0".encode(),
           "\u2028".encode(), "\u3000".encode()]
for reader in [[MEOW], *([k] for k in KITCHEN)]:
    for end in KEPT + REFUSED:
        SOURCE.write_bytes(FIRST + end + REST)
        ran = subprocess.run([*reader, SOURCE], capture_output=True, timeout=20)
        if end in KEPT:
            assert (ran.returncode, ran.stdout) == (0, b"65\n"), (reader, end, ran)
        else:
            # The CLI explains on stderr, the kitchen on its console.
            if reader == [MEOW]:
                assert (ran.returncode, ran.stdout) == (1, b"") and b"malformed input at" in ran.stderr, (end, ran)
            else:
                assert (ran.returncode, ran.stdout) == (1, b"image main, line 1: not MEOW\n!\n@line:0\n"), (end, ran)
for end in [b"\x0b", b"\x0c", "\u2028".encode()]:
    ran = meow(data=b"\n" + FIRST + end + REST)
    assert b"malformed input at 2" in ran.stderr, (end, ran)

# The same byte spelled out inside text is text, and both readers say it.
for reader in [[MEOW], *([k] for k in KITCHEN)]:
    SOURCE.write_bytes(b"meoW meow MEow\nMeOW\nMeOw\n")
    ran = subprocess.run([*reader, SOURCE], capture_output=True, timeout=20)
    assert (ran.returncode, ran.stdout) == (0, b"\x0c\n"), (reader, ran)

# The loader holds MAX_CODE instructions. A full image loads with or without a
# final newline, and one more instruction is refused. A blank line leads, so the
# refusal must name the physical line (MAX_CODE + 2), not the instruction (Syne).
MAX_CODE = int(__import__("re").search(r"\bMAX_CODE=(\d+)", (Path(__file__).parent.parent / "rv64" / "loader.c").read_text())[1])
for kitchen in KITCHEN:
    for count, fits in [(MAX_CODE - 1, True), (MAX_CODE, True), (MAX_CODE + 1, False)]:
        for end in [b"", b"\n"]:
            filler = [b"MEOW meow"] * (count - 3)
            SOURCE.write_bytes(b"\n" + b"\n".join([FIRST, b"MeOW", b"MeOw", *filler]) + end)
            ran = subprocess.run([kitchen, SOURCE], capture_output=True, timeout=20)
            want = (0, b"65\n") if fits else (1, f"image main, line {MAX_CODE + 2}: more instructions than an image can hold\n!\n@line:0\n".encode())
            assert (ran.returncode, ran.stdout) == want, (count, end, ran)

# Whatever else the loader refuses, it names the line and says why. The CLI has its own limits.
def masm(*rows):
    nibble = lambda n: bytes(c - 32 * (n >> 3-i & 1) for i, c in enumerate(b"meow"))
    return b"".join(b" ".join(map(nibble, row)) + b"\n" for row in rows)
def num(n): return [0, *(int(d, 16) for d in f"{n:x}")]
def text(b): return [1, *(n for c in b for n in (c >> 4, c & 15))]
RET, CAN_HOLD = [10], "than an image can hold"
REASONS = [(masm(num(1), [15, 15, 0xf, 0xf]), 2, "this kitchen doesn't have that syscall"),
           (masm(num(0x7fffffff), RET), None, None), (masm(RET, num(0x80000000)), 2, "a number past 2147483647"),
           (masm(RET, [2, 7]), None, None), (masm([2, 8]), 1, "slots and globals go from 0 to 7"), (masm(RET, [5, 8]), 2, "slots and globals go from 0 to 7"),
           (masm([6, 1], RET, [6, 1]), 3, "that label is already here"), (masm(RET, RET, [7, 1]), 3, "no such label"),
           (masm(RET, text(b"a\0b")), 2, "a NUL in the text"), (masm(RET, text(b"x" * 4095)), None, None),
           (masm(RET, text(b"x" * 4096)), 2, "more text " + CAN_HOLD), (masm(RET, text(b"x" * 4095), text(b"")), 3, "more text " + CAN_HOLD),
           (b"\n\n", 3, "nothing to run"), (masm(RET) + b"MeO", 2, "it stops in the middle of an instruction"), (masm(RET) + b"cat\n", 2, "not MEOW")]
for kitchen in KITCHEN:
    for source, line, why in REASONS:
        SOURCE.write_bytes(source)
        ran = subprocess.run([kitchen, SOURCE], capture_output=True, timeout=20)
        want = b"image main, line %d: %s\n!\n@line:0\n" % (line, why.encode()) if why else b""
        assert (ran.returncode, ran.stdout) == (1 if why else 0, want), (source[-60:], why, ran)

# Swapping two names in a table
# survives every round trip, so these words are written out by hand.
HAND = [
    (b"meoW meow MEow", b'text "\\f"\n'),
    (b"MEOW MEOW meoW mEow", b"yield_value\n"),
    (b"MEOW MEOW meoW mEoW", b"resume_with\n"),
    (b"MEOW MEOW", b"fail\n"),
    (b"MEOW MEOW MeoW", b"ticks\n"),
    (b"MEOW meow", b"add\n"),
    (b"MEOw", b"drop\n"),
]
for words, name in HAND:
    ran = meow("-d", "--workload", data=words + b"\n")
    assert ran.stdout == name, (words, name, ran)
    assert meow("-a", "--workload", data=name).stdout == words + b"\n", name

# Walk the compiled table at random, then home by the shortest way. Everything
# it can spell, short of a duplicate or missing label, must come back unchanged.
lines = header.splitlines()
strings = [line.strip().strip(';').strip('"') for line in lines if line.startswith("    \"")]
kinds_of, accept, *rows = strings
DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-"
arrows = []
for cells in rows:
    steps = []
    for byte, kind in enumerate(kinds_of):
        at = 3 * DIGITS.index(kind)
        goal = 64 * DIGITS.index(cells[at]) + DIGITS.index(cells[at + 1])
        if goal:
            steps.append((byte, goal))
    arrows.append(steps)
home = {s: None for s, yes in enumerate(accept) if yes == "1"}
queue = deque(home)
while queue:
    goal = queue.popleft()
    for s, steps in enumerate(arrows):
        for byte, to in steps:
            if to == goal and s not in home:
                home[s] = (byte, to)
                queue.append(s)
assert len(home) == len(rows) - 1, "a state that can't finish"

LABELS = (b"mEOw", b"mEOW", b"Meow", b"MeoW")  # label, jump, unless, call


def plain(line):  # a number may be written with leading zeros
    words = line.split()
    if words[0] not in (b"meoW", b"MEOW"):
        while len(words) > 2 and words[1] == b"meow":
            del words[1]
    return b" ".join(words)


rng = random.Random(2027)
reached, whole = set(), 0
for _ in range(400):
    state, out = 1, bytearray()
    for _ in range(rng.randrange(400)):
        # Gaps are two bytes of six in most states. Prefer the letters.
        letters = [a for a in arrows[state] if a[0] > 32]
        byte, state = rng.choice(letters if letters and rng.random() < .8 else arrows[state])
        out.append(byte)
        reached.add(state)
    while home[state]:
        byte, state = home[state]
        out.append(byte)
        reached.add(state)
    # Leave out what the grammar doesn't decide: labels, jumps and huge numbers.
    wanted = []
    for line in out.splitlines():
        words = line.split()
        takes_number = words and words[0] not in (b"meoW", b"MEOW")
        if words and words[0] not in LABELS and not (takes_number and len(words) > 16):
            wanted.append(b" ".join(words))
    if not wanted:
        continue
    listing = meow("-d", data=b"\n".join(wanted) + b"\n")
    assert listing.returncode == 0, (wanted, listing)
    again = meow("-a", data=listing.stdout)
    assert again.returncode == 0, (wanted, listing, again)
    got = [w for w in again.stdout.split(b"\n") if w]
    assert got == [plain(w) for w in wanted], (wanted, again)
    whole += len(wanted)
print(f"PASS .meow grammar: {len(KITCHEN) + 1} readers, {whole} random lines round trip, "
      f"{len(reached)} of {len(rows) - 1} states reached")
