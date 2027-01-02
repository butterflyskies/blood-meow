"""Boot the split Curiosity for the disk kitchen: root, shell, keeper and the file server.

`run` of a file app looks her file up through the server first (MEOW/files), so a
failed lookup never launches her. Each boot runs `run memories`, then `run hello`
to show the shell still works, then quits.
"""
import os
import re
import subprocess
import sys
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory

from layout import layout

ROOT = 129 * 512
NAME = b"2026    TXT"


def assemble(source, out):
    out.write_bytes(subprocess.check_output([work / "meow", "-a", source, "MEOW/lib"]))
    return out


def recipe(name, text):
    (work / f"{name}.masm").write_text(text)
    return assemble(work / f"{name}.masm", work / f"{name}.meow")


def pack(*, files=None, app=None, grant=True, built="built"):
    """--needs: the kitchen refuses before the prompt if it lacks the slots the split manifest counts."""
    images = [f"{image}={work / built / (image + '.meow')}" for image in ("curiosity", "shell", "keeper")]
    images += [f"files={files or work / built / 'files.meow'}", f"hello={work / 'hello.meow'}",
               f"memories={app or work / 'memories.meow'}"]
    grants = ["--grant", "memories=2026.TXT"] if grant else ["--file-app", "memories"]
    subprocess.run([sys.executable, "tools/pack_archive.py", work / "boot", *images, *grants,
                    "--needs", "MEOW/curiosity-split.toml"], check=True)


def boot(name, image, answer, *, turns=None, full=False, **packing):
    """turns: (command, what it prints) in order; by default one `run memories`."""
    turns = turns or [(b"run memories", answer)]
    pack(**packing)
    args = ["qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M", "-bios", "none",
            "-display", "none", "-monitor", "none", "-serial", "stdio", "-nic", "none",
            "-kernel", "kitchen.bin", "-initrd", "boot", "-global", "virtio-mmio.force-legacy=false"]
    if image is not None:
        (work / "test.img").write_bytes(image)
        args += ["-drive", "file=test.img,format=raw,if=none,id=hd0", "-device", "virtio-blk-device,drive=hd0"]
    keys = b"".join(command + b"\n" for command, _ in turns)
    out = subprocess.check_output(args, cwd=work, input=keys + b"run hello\nquit\n", timeout=60)
    expected = (b"the kitchen is warm. type help\n"
                + b"".join(b"curiosity> " + command + b"\n" + said for command, said in turns)
                + b"curiosity> run hello\nHello, butterfly!\nhello done\ncuriosity> quit\ngoodnight!\n")
    if not out.startswith(expected + b"@clock:mtime:10000000\n"):
        raise SystemExit(f"{name}: expected {expected!r}, got {out!r}")
    if image is not None and (work / "test.img").read_bytes() != image:
        raise SystemExit(f"{name}: the disk changed")
    # The kitchen counts the children root really entered between two of its
    # rests, the file server and the app's give included. Whether a rest
    # refilled is #134's question; this is root's own count.
    # full: a run long enough that root must reach 64 and rest, so a dead
    # counter (always 0) or a rest taken early can't pass (Ari).
    peak = re.search(rb"^@turns:(\d+)$", out, re.M)
    peak = peak and int(peak[1])
    if not peak or peak > 64 or (full and peak != 64):
        raise SystemExit(f"{name}: root gave at most {peak} turns between two rests, "
                         f"{'not exactly 64' if full else 'outside 1 to 64'}")
    print(f"PASS split: {name}")


def at(slot, payload, chain=(2,)):
    image = layout(template, slot, list(chain), payload)
    image[ROOT + slot*32:ROOT + slot*32 + 11] = NAME
    return image


# A server that asks for sector 0 count times, then runs `then`.
def asks(count, then):
    return ("num 512\nbytes\n" + f"num {count}\nstore 0\n" + "label ask\nload 0\nunless then\n"
            "give_back\nnum 0\nyield_value\nload 0\nnum 1\nsub\nstore 0\njump ask\nlabel then\n" + then)


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    env = {**os.environ, "MEOW_DISK": "1"}
    subprocess.run(["sh", "rv64/kitchen.sh", work / "kitchen.bin"], env={**env, "MEOW_TEST_TURNS": "1"}, check=True)
    subprocess.run(["./build.sh", work / "meow"], check=True)
    subprocess.run(["sh", "rv64/curiosity.sh", work / "meow", "MEOW/curiosity.masm", work / "built"], env=env, check=True)
    assemble("tests/archive/hello.masm", work / "hello.meow")
    assemble("MEOW/memories.masm", work / "memories.meow")
    subprocess.run([sys.executable, "rv64/disk/scenic_fixture.py", work / "fixture.img"], check=True)
    template = (work / "fixture.img").read_bytes()

    note = b"meow from the disk\n"
    boot("first entry, twice, then spawn refused", at(1, note), None,
         turns=[(b"run memories", note), (b"run memories", note), (b"spawn memories", b"try run memories\n")])
    # A found file used to leave its fault, 0, on root's stack, and the 28th run faulted root (Ari).
    boot("40 runs in a row", at(1, note), None, full=True, turns=[(b"run memories", note)] * 40)
    # 35 sector requests. With the old lifetime of 4,096 the server ran out (Ari).
    full = bytes(range(32, 127)) * 5 + b"\n" * 37
    boot("512th entry, 512 bytes", at(511, full, (16224,)), full)

    missing = at(1, note)
    missing[ROOT + 32 + 10] = ord("Z")
    boot("missing", missing, b"memories: file not found\n")
    boot("40 misses in a row", missing, None, full=True, turns=[(b"run memories", b"memories: file not found\n")] * 40)
    boot("513 bytes", at(1, b"B" * 513, (2, 4)), b"memories: file too large\n")
    boot("no disk", None, b"memories: disk read failed\n")
    empty = at(1, note)
    pack_into("<HI", empty, ROOT + 32 + 26, 0, 0)
    for fat in (512, 65 * 512):
        pack_into("<H", empty, fat + 4, 0)
    boot("empty", empty, b"")
    boot("no grant", at(1, note), b"memories: no file granted\n", grant=False)
    boot("40 with no grant in a row", at(1, note), None, grant=False, full=True,
         turns=[(b"run memories", b"memories: no file granted\n")] * 40)

    # The app starts with n and drops the 0 above it. She prints both, top first.
    words = recipe("words", "say\nsay\nret\n")
    boot("one byte: 0 then 1", at(1, b"A"), b"0\n1\n", app=words)
    # On a miss the app gets no slot: this one would say so first thing.
    told = recipe("told", 'text "started"\nsay\ndrop\ndrop\nret\n')
    boot("a miss never starts the app", missing, b"memories: file not found\n", app=told)
    boot("a hit does", at(1, note), b"started\n", app=told)

    # The app must ask once, for exactly n.
    greedy = recipe("greedy", "drop\nnum 512\nyield_value\nsize\nsay\nret\n")
    boot("asks for more than n", at(1, note), b"memories: transfer failed\n", app=greedy)
    boot("40 transfer failures in a row", at(1, note), None, app=greedy,
         turns=[(b"run memories", b"memories: transfer failed\n")] * 40)
    twice = recipe("twice", "drop\ndup\nyield_value\ndrop\nyield_value\nret\n")
    boot("asks twice", at(1, note), b"memories: transfer failed\n", app=twice)
    beggar = recipe("beggar", "drop\ndrop\nnum 1\nyield_value\nret\n")
    boot("asks with an empty file", empty, b"memories: transfer failed\n", app=beggar)

    # Servers that break the protocol: the app never starts, and the shell goes on.
    data = 65536 + 161
    liar = recipe("liar", f"num {131072 + 5}\nyield_value\nret\n")
    boot("a length with no file sector", at(1, note), b"memories: service unavailable\n", files=liar, app=told)
    spin = recipe("spin", "label spin\njump spin\n")
    boot("server spins", at(1, note), b"memories: service unavailable\n", files=spin, app=told)
    late = recipe("late", asks(35, "label spin\njump spin\n"))
    boot("server spins after 35", at(1, note), b"memories: service unavailable\n", files=late, app=told)
    dies = recipe("dies", asks(1, 'text "boom"\nfail\n'))
    boot("server dies mid-lookup, report kept", at(1, note),
         b"files crashed! files:line 18 (fail): boom\neveryone else is fine. crash report 1\n"
         b"memories: service unavailable\n", files=dies, app=told)

    # crash_report = "retire": the same crash, and no report kept.
    manifest = Path("MEOW/curiosity-split.toml").read_text()
    assert manifest.count('crash_report = "keep"') == 1
    (work / "retire.toml").write_text(manifest.replace('crash_report = "keep"', 'crash_report = "retire"'))
    subprocess.run(["sh", "rv64/curiosity.sh", work / "meow", "MEOW/curiosity.masm", work / "retired"],
                   env={**env, "MANIFEST": str(work / "retire.toml")}, check=True)
    boot("server dies mid-lookup, report retired", at(1, note),
         b"files crashed! files:line 18 (fail): boom\neveryone else is fine.\nmemories: service unavailable\n",
         files=dies, app=told, built="retired")
