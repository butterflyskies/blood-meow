"""What tools/manifest.py must accept, and what it must refuse and why."""
import copy, os, re, shutil, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "tools"))
from manifest import admit, check, image_size, keys, limits, load, may

ROOM = dict(TASKS=8, FONDS=16, GRANTS=4, WORKER_FUEL=4096, PER_LIFE=True)
today = load(os.path.join(here, "../MEOW/curiosity.toml"))
split = load(os.path.join(here, "../MEOW/curiosity-split.toml"))
def no(m, *why, **room):
    bad, _ = check(m, ROOM | room)
    assert len(bad) == len(why) and all(w in b for w, b in zip(why, bad)), (why, bad)
def but(**changes):
    m = copy.deepcopy(today)
    for path, value in changes.items():
        *where, last = path.split("__")
        at = m
        for key in where: at = at[key]
        at[last] = value
    return m
def asking(*asks): return but(asks=[dict(zip(("from", "to", "for", "waits", "if_full"), a)) for a in asks])

# Today's Curiosity fits the runtime in this tree, and exactly fills eight slots.
assert check(today, limits())[0] == []
no(today)
no(today, "task slots: needs 8, has 7", TASKS=7)
no(today, "crash records: needs 15, has 14", FONDS=14)
no(today, "send rights for root: needs 3, has 2 (3 cat)", GRANTS=2)

# The split needs more slots, and fits this tree's runtime.
assert check(split, limits())[0] == []
no(split, "task slots: needs 11, has 8", FONDS=18)
no(split, TASKS=12, FONDS=18)
# A runtime without sys43 gives every life 4096 and one quantum, so the split's
# endless shell, keeper and file server don't fit it, nor do differing quanta.
no(split, "shell: wants a lifetime of unlimited; the runtime gives every life 4096",
   "keeper: wants a lifetime of unlimited; the runtime gives every life 4096",
   "files: wants a lifetime of unlimited; the runtime gives every life 4096", TASKS=12, FONDS=18, PER_LIFE=False)
no(but(role__cat__quantum=7), "quantum: the runtime has one for everybody, and these differ", PER_LIFE=False)
no(split, "crash records: needs 18, has 17", "send rights for root: needs 3, has 2", TASKS=12, FONDS=17, GRANTS=2)
no(asking(("root", "cat", "x", False, "lost"), ("job", "cat", "y", True)), "send rights for root: needs 3, has 2", "send rights for job: needs 3, has 2", GRANTS=2)
# A request takes a send right as a note does, and two messages to one task share it. Root is asked without one.
no(asking(("job", "cat", "x", True), ("job", "cat", "y", False, "lost"), ("job", "root", "z", True)))
no(asking(("job", "cat", "x", True), ("job", "root", "z", True)), "send rights for job: needs 3, has 2 (3 cat)", GRANTS=2)
no(asking(("root", "cat", "x", True)), "root never waits")
# What root carries uses her send rights, not the asker's, and two who wait on each other through her are still stuck.
def carried(*asks):
    m = asking(*asks)
    for ask in m["asks"]: ask["via"] = "root"
    return m
no(carried(("job", "cat", "x", True)), "send rights for root: needs 3, has 2 (3 cat)", GRANTS=2)
no(carried(("job", "cat", "x", True), ("cat", "job", "y", True)), "circle: job -> cat -> job", GRANTS=6)
no(carried(("job", "cat", "x", True), ("cat", "job", "y", False, "lost")), GRANTS=6)
# What root brings as an answer takes no send right, but the one who waits for it still waits.
def answered(*asks):
    m = carried(*asks)
    m["asks"][0]["answers"] = True
    return m
asks_root = ("cat", "root", "anything new?", True)
def with_root(m, *asks): m["asks"] += asking(*asks)["asks"]; return m
no(with_root(answered(("job", "cat", "x", True)), asks_root), GRANTS=0)
no(with_root(answered(("job", "cat", "x", True), ("cat", "job", "y", True)), asks_root), "circle: job -> cat -> job", GRANTS=6)
# Mail to the same cat as well still takes one each, whichever comes first.
both = with_root(answered(("job", "cat", "x", True), ("job", "cat", "y", False, "lost")), asks_root)
no(both, "send rights for root: needs 3, has 2", GRANTS=2)
both["asks"].reverse(); no(both, "send rights for root: needs 3, has 2", GRANTS=2)
only = "answers can only be true, for what root brings to someone who asks her and waits"
no(answered(("job", "cat", "x", True)), only)                                                   # the cat never asks root
no(with_root(answered(("job", "cat", "x", True)), ("job", "root", "x", True)), only)            # somebody else does
m = with_root(asking(("job", "cat", "x", True)), asks_root); m["asks"][0]["answers"] = True; no(m, only)     # root doesn't bring it
m = with_root(answered(("job", "cat", "x", True)), asks_root); m["asks"][0]["answers"] = False; no(m, only)
no(carried(("job", "root", "x", True)), 'via can only be "root", between two others')
# An app that reads in mid-life would wait on files. If files then needs her, both are stuck.
stuck = copy.deepcopy(split)
stuck["asks"] += [dict(zip(("from", "to", "for", "waits", "via"), ask)) for ask in
                  [("foreground", "files", "more bytes", True, "root"), ("files", "foreground", "which ones?", True, "root")]]
no(stuck, "circle: foreground -> files -> foreground", TASKS=12, FONDS=18, GRANTS=5)
m = carried(("job", "cat", "x", True)); m["asks"][0]["via"] = "foreground"
no(m, 'via can only be "root"')

# Waiting in a circle, directly or the long way round. Notes may go round.
no(asking(("cat", "job", "x", True), ("job", "cat", "y", True)), "circle: cat -> job -> cat")
no(asking(("cat", "cat", "x", True)), "circle: cat -> cat")
no(asking(("foreground", "cat", "w", True), ("cat", "job", "x", True), ("job", "cat", "y", True)), "circle: cat -> job -> cat")
no(asking(("cat", "job", "x", True), ("job", "cat", "y", False, "lost")))
no(asking(("foreground", "cat", "w", True), ("foreground", "job", "x", True), ("cat", "job", "y", True)), GRANTS=6)

# Mistakes in the file.
no(but(role__cat__quantom=1), "cat: needs count, lifetime and quantum")
no(but(role__cat__count=True), "cat: count is how many")
no(but(role__cat__lifetime="unlimited"), "cat: an unlimited life needs a quantum")
no(but(role__cat__quantum=10))
no(but(role__cat__lifetime=100))
no(but(role__root__count=2), "root: there is exactly one")
no(but(role__root__count=True), "root: there is exactly one")
def turns(n): return but(**{f"role__{who}__quantum": n for who in ("cat", "job", "foreground")})
no(turns(2**31-1))
no(turns(2**31), *(f"{who}: quantum is a whole number" for who in ("cat", "job", "foreground")))
no(but(keep_report=8), "keep_report: not a field I know")
no(asking(("cat", "dog", "x", True)), "nobody here is called dog")
no(asking(("cat", "job", "x", False)), "a note also needs if_full")
no(asking(("cat", "job", "x", True, "lost")), "needs from, to, for and waits")
no(asking(("cat", "root", "x", False, "lost")), "root has no mailbox")
no(asking(("cat", "job", False, True)), "from, to and for are words")
no(asking(("cat", "job", " ", True)), "from, to and for are words")
no(asking((["cat"], "job", "x", True)), "from, to and for are words")
for asks in {}, ["abc"], "abc": no(but(asks=asks), "asks: needs an [[asks]] table")
for role in [], {"root": 1}, "abc": no(but(role=role), "role: needs a [role.NAME] table")
# Only the file server's crash report may be retired, and only by name.
files_role = dict(count=1, lifetime="unlimited", quantum=4096)
no(but(role__files=dict(files_role, crash_report="retire")), TASKS=9, FONDS=16)
no(but(role__files=dict(files_role, crash_report="drop")), 'files: crash_report is only for files, and is "keep" or "retire"', TASKS=9)
no(but(role__cat__crash_report="retire"), 'cat: crash_report is only for files')

# Who may launch what.
assert may(split, "shell", "job", "hello") and may(split, "shell", "foreground", "memories")
for who in ("shell", "job", "memories"), ("shell", "keeper", "hello"), ("keeper", "job", "hello"), ("root", "job", "hello"), ("job", "job", "hello"), ("nobody", "job", "hello"):
    assert not may(split, *who), who
no(but(role__cat__launches=["job"]), "cat: launches job, who has no images")
no(but(role__cat__launches=["dog"]), "cat: launches dog")
no(but(role__cat__launches=["root"]), "cat: launches root")
for names in [], "job", [1], ["job", "job"], [["job"]]: no(but(role__cat__launches=names), "cat: launches is a list of names")
for names in [], "hello", [1], ["a", "a"]: no(but(role__cat__images=names), "cat: images is a list of names")
for name in "", "9lives", 'a"b', "a\n", "x"*32: no(but(role__cat__images=[name]), "can't be an image's name")
for name in "", "tea\ntimer", "tea timer", "9": no(but(**{f"role__{name}": dict(count=1, lifetime=4096, quantum=0)}), "can't be a role's name", TASKS=9)
# Who gets the keyboard.
assert keys(split, "foreground", "alleycat")
for who in ("foreground", "hello"), ("job", "alleycat"), ("shell", "alleycat"), ("nobody", "alleycat"): assert not keys(split, *who), who
game = dict(images=["hello", "game"], console_input=["game"], lifetime=4096, quantum=0)
no(but(role__foreground=dict(game, count=1)))
no(but(role__foreground=dict(game, count=2)), "foreground: console_input is only for", TASKS=9, FONDS=17)
no(but(role__job=dict(game, count=1)), "job: console_input is only for")
no(but(role__foreground=dict(game, count=1, console_input=["hello", "chess"])), "console_input has chess, which isn't one of her images")
no(but(role__foreground=dict(count=1, lifetime=4096, quantum=0, console_input=["game"])), "console_input has game")
for names in [], "game", True, ["game", "game"]: no(but(role__foreground=dict(game, count=1, console_input=names)), "foreground: console_input is a list of names")
no(but(role__root__images=["hello"]), "root: there is exactly one")
# Image sizes: only LF ends a disassembly line; a text may hold U+0085, U+2028 and U+2029.
assert image_size('text "a\u2028b\u0085c\u2029"\nsay\nret\n') == (3, 12), image_size('text "a\u2028b\u0085c\u2029"\nsay\nret\n')
# Syne: the archive limit follows the packer, not the directory it is run from. A second
# checkout whose kitchen holds 1,024 bytes, and a 2,000-byte image: each packer, run by path
# from inside the other checkout, keeps its own limit.
tools, rv64 = os.path.join(here, "..", "tools"), os.path.join(here, "..", "rv64")
with tempfile.TemporaryDirectory() as other:
    os.makedirs(os.path.join(other, "tools")); os.makedirs(os.path.join(other, "rv64"))
    for name in "manifest.py", "pack_archive.py": shutil.copy(os.path.join(tools, name), os.path.join(other, "tools"))
    for name in "loader.c", "runtime.c": shutil.copy(os.path.join(rv64, name), os.path.join(other, "rv64"))
    small, changed = re.subn(r"\bARCHIVE_BYTES=\d+", "ARCHIVE_BYTES=1024", open(os.path.join(rv64, "images.h")).read())
    assert changed == 1
    open(os.path.join(other, "rv64", "images.h"), "w").write(small)
    image = os.path.join(other, "big.meow")
    open(image, "wb").write(b"MeOw\n" * 400)
    def pack(kit, cwd):
        return subprocess.run([sys.executable, os.path.join(kit, "tools", "pack_archive.py"), os.path.join(other, "boot"), f"curiosity={image}"],
                              cwd=cwd, capture_output=True, text=True)
    ours, theirs = pack(os.path.join(here, ".."), other), pack(other, os.path.join(here, ".."))
    assert ours.returncode == 0, ours.stderr
    assert theirs.returncode != 0 and "archive exceeds 1024 bytes" in theirs.stderr, theirs
print("PASS manifest")
