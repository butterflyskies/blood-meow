"""An archive that needs more than the kitchen has is refused in words, before its root starts.

usage: needs.py MEOW HOST_KITCHEN KITCHEN.bin
"""
import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, "..")
sys.path.insert(0, os.path.join(root, "tools"))
from manifest import check, limits, load, needs
from pack_archive import pack
meow, host, board = map(os.path.abspath, sys.argv[1:])
split, room = load(os.path.join(root, "MEOW", "curiosity-split.toml")), limits()
assert needs(split) == {"TASKS": 11, "FONDS": 18, "GRANTS": 3}, needs(split)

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
    # Root keeps eight reports whatever the manifest says, so one that asks for room for fewer is refused.
    stock = open(os.path.join(root, "MEOW", "curiosity-split.toml")).read()
    assert stock.count("keep_reports = 8\n") == 1
    for kept in 5, 9:
        open(at("kept.toml"), "w").write(stock.replace("keep_reports = 8\n", f"keep_reports = {kept}\n"))
        run = subprocess.run(["sh", "rv64/curiosity.sh", meow, "MEOW/curiosity.masm", at("built")], cwd=root, capture_output=True, text=True,
                             env={**os.environ, "MANIFEST": at("kept.toml")})
        assert run.returncode and f"keep_reports is {kept}, and Curiosity keeps 8" in run.stderr, run
    plain = pack([f"root={at('root.meow')}"])
    newer = bytearray(plain); newer[5] = 4
    cases = [("no needs", plain, None), ("the split", split, None), ("exactly full", sized(T, F, G), None),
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
