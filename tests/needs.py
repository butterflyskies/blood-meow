"""An archive that needs more than the kitchen has is refused in words, before its root starts. A full one boots.

usage: needs.py MEOW HOST_KITCHEN KITCHEN.bin
"""
import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, "..")
sys.path.insert(0, os.path.join(root, "tools"))
from manifest import check, limits, load, needs
from pack_archive import IMAGE_LIMIT, LIMIT, pack
meow, host, board = map(os.path.abspath, sys.argv[1:])
split, room = load(os.path.join(root, "MEOW", "curiosity-split.toml")), limits()
assert needs(split) == {"TASKS": 11, "FONDS": 18, "GRANTS": 4}, needs(split)

def sized(tasks=2, fonds=1, grants=1):
    """A system that needs exactly that many: one big role, and one who may write to some of it."""
    role = lambda count: dict(count=count, lifetime=4096, quantum=0)
    m = {"keep_reports": fonds-(tasks-1), "role": {"root": {"count": 1}, "cat": role(grants)},
         "asks": [{"from": "root", "to": "cat", "for": "x", "waits": False, "if_full": "lost"}]}
    if tasks-1-grants: m["role"]["job"] = role(tasks-1-grants)
    assert needs(m) == {"TASKS": tasks, "FONDS": fonds, "GRANTS": grants}
    return m

T, F, G = room["TASKS"], room["FONDS"], room["GRANTS"]
words = lambda needs, what, has: f"this archive needs {needs} {what}, and this kitchen has {has}\n"
with tempfile.TemporaryDirectory() as work:
    at = lambda name: os.path.join(work, name)
    open(at("root.masm"), "w").write('text "root is up"\nsay\nret\n')
    open(at("root.meow"), "wb").write(subprocess.run([meow, "-a", at("root.masm")], check=True, capture_output=True).stdout)
    open(at("none"), "wb").close()
    # An empty manifest says nothing about what it needs, so it must not pass for one that does.
    open(at("empty.toml"), "w").write("# nothing here\n")
    run = subprocess.run([sys.executable, os.path.join(root, "tools", "pack_archive.py"), at("boot"), f"root={at('root.meow')}",
                          "--needs", at("empty.toml")], capture_output=True, text=True)
    assert run.returncode == 2 and "keep_reports: needs a whole number" in run.stderr and not os.path.exists(at("boot")), run
    # Root keeps eight reports and pats three cats whatever the manifest says, so one that asks for less room is refused.
    stock = open(os.path.join(root, "MEOW", "curiosity-split.toml")).read()
    assert stock.count("keep_reports = 8\n") == 1
    last = stock.rindex("[[asks]]")
    assert 'from = "root"\nto = "cat"' in stock[last:]
    for text, why in ((stock.replace("keep_reports = 8\n", "keep_reports = 5\n"), "keep_reports is 5, and Curiosity keeps 8"),
                      (stock.replace("keep_reports = 8\n", "keep_reports = 9\n"), "keep_reports is 9, and Curiosity keeps 8"),
                      (stock[:last], "nobody has more than 1 send rights, and root needs 3 for the cats")):
        open(at("short.toml"), "w").write(text)
        run = subprocess.run(["sh", "rv64/curiosity.sh", meow, "MEOW/curiosity.masm", at("built")], cwd=root, capture_output=True, text=True,
                             env={**os.environ, "MANIFEST": at("short.toml")})
        assert run.returncode and why in run.stderr, run
    plain = pack([f"root={at('root.meow')}"])
    # Blank lines are MEOW too. Root, three of the longest images and one with what is left fill an archive.
    def padded(name, size):
        open(at(name), "wb").write(b"MeOw\n".ljust(size, b"\n"))
        return f"{name}={at(name)}"
    long = [f"root={at('root.meow')}", *(padded(name, IMAGE_LIMIT) for name in "abc")]
    left = LIMIT - len(pack(long)) - len("\0\0\0d")
    full = pack([*long, padded("d", left)])
    assert len(full) == LIMIT
    for images, why in (([*long, padded("d", left+1)], f"archive exceeds {LIMIT} bytes"),
                        ([long[0], padded("e", IMAGE_LIMIT+1)], f"e: an image can be {IMAGE_LIMIT} bytes, and {at('e')} is longer")):
        try: sys.exit(f"packed {len(pack(images))} bytes, and wanted: {why}")
        except ValueError as error: assert str(error) == why, error
    # Every image is read before root starts, the last one past 64 KiB too. `mEOW meow` jumps to a label that isn't there.
    good = pack([*long, padded("last", 100)])
    assert good.rindex(b"MeOw") > 65536 and good[good.rindex(b"MeOw")+4:][:2] == b"\n\n"
    bad = good[:-95] + b"mEOW meow\n".ljust(95, b"\n")
    newer = bytearray(plain); newer[5] = 4
    cases = [("no needs", plain, None), ("a full archive", full, None),
             ("the last image is fine", good, None), ("the last image is broken", bad, "image last, line 2: no such label\n"), ("the split", split, None), ("exactly full", sized(T, F, G), None),
             ("one slot over", sized(T+1, F+1, G), words(T+1, "task slots", T)),
             ("one record over", sized(T, F+1, G), words(F+1, "crash records", F)),
             ("one right over", sized(T, F, G+1), words(G+1, "send rights in one life", G)),
             ("a newer archive", newer, "this archive is version 4, and this kitchen reads up to 3\n")]
    for name, system, refusal in cases:
        if isinstance(system, dict):
            assert bool(check(system, room)[0]) == bool(refusal), f"{name}: manifest.py disagrees"
            system = pack([f"root={at('root.meow')}"], manifest=system)
        open(at("boot"), "wb").write(system)
        for where, command in (("host", [host, at("boot"), at("none")]),
                               ("QEMU", ["sh", os.path.join(root, "rv64", "boot.sh"), board, at("boot")])):
            run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
            said = run.stdout.decode()
            if refusal: ok = run.returncode == 1 and said.startswith(refusal+"!\n") and "root is up" not in said
            else: ok = run.returncode == 0 and said.startswith("root is up\n")
            if not ok: sys.exit(f"{name}, {where}: exit {run.returncode}, said {said!r}")
print(f"PASS needs: {len(cases)} archives on the host kitchen and QEMU, each booted or refused in words")
