"""Observe privilege at the real Curiosity prompt, not in a special supervisor.

Curiosity's shell is an app too, so her calls from U mix with the app's, and how
many she makes depends on how the keys happen to arrive. Each app's own calls
are counted exactly under the one-image prompt (MEOW/curiosity-alone.masm),
whose root edits the line in M. The two-image prompt runs the same apps, with
the same screen, only U calls, and at least the app's own.

Run from the repository root: python3 -B rv64/protection/test_apps.py
"""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "disk"))
import keepsake


def pack(work, entries, recipes):
    for name, source in recipes.items():
        if isinstance(source, str):
            path = work / f"{name}.masm"
            path.write_text(source)
            source = path
        target = work / f"{name}.meow"
        target.write_bytes(subprocess.check_output([work / "meow", "-a", source]))
        entries.append(f"{name}={target}")
    subprocess.run([sys.executable, "tools/pack_archive.py", work / "boot", *entries],
                   check=True)


def fault(name, detail):
    return name, (name + b" crashed! " + name + b":line " + detail +
                  b"\neveryone else is fine. crash report 1\n")


def boot(work, turns, ecalls, *, disk=False, least=False):
    keys = b"".join(b"run " + name + b"\n" for name, _ in turns) + b"quit\n"
    expected = b"the kitchen is warm. type help\n" + b"".join(
        b"curiosity> run " + name + b"\n" + answer for name, answer in turns
    ) + b"curiosity> quit\ngoodnight!\n@clock:mtime:10000000\n"
    run(work, keys, expected, ecalls, disk=disk, least=least)


def both(work, apps, turns, ecalls):
    """Exactly the app's calls under the one-image prompt, then the same apps
    under Curiosity's two images, where the shell adds calls of her own."""
    used = {name: apps[name] for name in sorted({name.decode() for name, _ in turns} - {"hello"})}
    pack(work, ["shell=MEOW/curiosity-alone.meow", f"hello={work}/hello.meow"], used)
    boot(work, turns, ecalls)
    pack(work, [f"curiosity={work}/split/curiosity.meow", f"shell={work}/split/shell.meow", f"keeper={work}/split/keeper.meow",
                f"hello={work}/hello.meow"], used)
    boot(work, turns, ecalls, least=True)


def run(work, keys, expected, ecalls, *, disk=False, least=False):
    args = [
        "qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M",
        "-bios", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
        "-nic", "none", "-kernel", "kitchen.bin", "-initrd", "boot",
        "-icount", "shift=0,align=off,sleep=off", "-d", "int", "-D", "traps",
    ]
    if disk:
        args += ["-global", "virtio-mmio.force-legacy=false",
                 "-drive", "file=test.img,format=raw,if=none,id=hd0",
                 "-device", "virtio-blk-device,drive=hd0"]
    out = subprocess.check_output(args, cwd=work, timeout=30, input=keys)
    if not out.startswith(expected):
        raise SystemExit(f"{keys!r}: expected {expected!r}, got {out!r}")

    # QEMU records the originating privilege in the synchronous ECALL cause:
    # 8 from U, 11 from M. Ignore asynchronous timer and UART interrupts.
    log = (work / "traps").read_text()
    causes = [int(c, 16) for c in re.findall(r"async:0, cause:([0-9a-f]+)", log)]
    if any(c != 8 for c in causes):
        raise SystemExit(f"{keys!r}: unexpected synchronous causes: {causes}")
    if len(causes) < ecalls if least else len(causes) != ecalls:
        raise SystemExit(f"{keys!r}: expected {'at least ' if least else ''}{ecalls} U ecalls, saw {len(causes)}")
    print(f"PASS {keys!r}: {len(causes)} U ecalls{' with the shell' if least else ''}")


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    # Reuse the production disk shell, archive and assembler: still the
    # one-image prompt until step 5 of #100. The only app here requests its
    # granted bytes, resumes with a private copy and prints it.
    subprocess.run(["sh", "rv64/disk/build_memories.sh", work], check=True)
    image = keepsake.blank(work)
    image[keepsake.DATA:keepsake.DATA + len(keepsake.NOTE)] = keepsake.NOTE
    (work / "test.img").write_bytes(image)
    boot(work, [(b"memories", keepsake.NOTE)], 87, disk=True)
    if (work / "test.img").read_bytes() != image:
        raise SystemExit("run memories changed the disk")

    subprocess.run(["sh", "rv64/kitchen.sh", work / "kitchen.bin"], check=True)
    # Jump past a full page of decoded instructions carrying a computed value.
    extra = {
        "across": ("drop\nnum 20\nnum 22\nadd\njump 42\n" + "drop\n" * 256
                   + "label 42\nsay\nret\n"),
        "short": "add\nret\n",  # only the initial word is on the stack
        "empty": "load 0\nret\n",
        "overflow": "num 2147483647\nnum 1\nadd\nret\n",
    }
    apps = {"counter": Path("tests/archive/counter.masm"),
            "crash": Path("tests/archive/crash.masm"), **extra}
    subprocess.run(["sh", "rv64/curiosity.sh", work / "meow", "MEOW/curiosity.masm", work / "split",
                    *(f"foreground:{name}" for name in apps)],
                   check=True)
    hello = (b"hello", b"Hello, butterfly!\nhello done\n")
    counter = (b"counter", b"counter\n1\n")
    crash = fault(b"crash", b"3 (drop): pop from empty list")
    # No launcher-only evidence: boot the same archive without an app, then
    # isolate each app. Both normal returns cross a yield inside a nested call.
    # Count every service, not just entry: counter has three before the
    # yield returns to root (call, text, yield) and four after it resumes.
    both(work, apps, [], 0)
    both(work, apps, [hello], 8)
    both(work, apps, [counter], 7)
    both(work, apps, [crash], 1)
    both(work, apps, [counter, crash, hello, counter], 23)
    both(work, apps, [(b"across", b"42\n")], 3)
    both(work, apps, [fault(b"short", b"1 (add): pop from empty list")], 1)
    both(work, apps, [fault(b"empty", b"1 (load): slot is empty")], 1)
    both(work, apps, [fault(b"overflow", b"3 (add): integer out of range")], 1)

    # Curiosity uses plain resume. Exercise sys37 on the same launch path:
    # cut in the loop, print 42 on instruction 4096, cut again *before*
    # reporting exhausted fuel. The next say must never print 99.
    pack(work, [], {
        "root": ("num 2048\nsys37\nnum 1\nnum 682\nlaunch\n"
                 "dup\nresume\nsay\ndup\nresume\nsay\nresume\nsay\nsay\nret\n"),
        "fuel": ("label 1\nlabel 2\nnum 1\nsub\ndup\nunless 3\njump 2\n"
                 "label 3\nnum 99\nnum 42\nsay\nsay\nret\n"),
    })
    run(work, b"", b"3\n42\n3\n-1\nfuel:line 12 (say): worker out of fuel\n", 2)

    # sys43 on the same path: an endless life with her own quantum of 50
    # outlives 4096 instructions in U mode (3000 * 6 + 5), cut every 50.
    pack(work, [], {
        "root": ("num 1\nnum 3000\nlaunch\nsave 1\nglobal 1\nnum 50\nnum 0\nlimit\nsay\n"
                 "num 0\nsave 2\nlabel 1\nglobal 1\nresume\ndup\nnum 3\neq\nunless 2\n"
                 "drop\nglobal 2\nnum 1\nadd\nsave 2\njump 1\nlabel 2\nsay\nglobal 2\nsay\nret\n"),
        "endless": ("label 1\nnum 1\nsub\ndup\nunless 2\njump 1\nlabel 2\nsay\nret\n"),
    })
    run(work, b"", b"1\n0\n0\n360\n", 362)

    # A large quantum is still one turn: 18,000,005 instructions under a
    # quantum of 20,000,000 finish without a cut and without the watchdog.
    # U entries run at most 4096 instructions each, so 4,395 of them plus say.
    pack(work, [], {
        "root": ("num 1\nnum 3000000\nlaunch\nsave 1\nglobal 1\nnum 20000000\nnum 0\nlimit\nsay\n"
                 "num 0\nsave 2\nlabel 1\nglobal 1\nresume\ndup\nnum 3\neq\nunless 2\n"
                 "drop\nglobal 2\nnum 1\nadd\nsave 2\njump 1\nlabel 2\nsay\nglobal 2\nsay\nret\n"),
        "endless": ("label 1\nnum 1\nsub\ndup\nunless 2\njump 1\nlabel 2\nsay\nret\n"),
    })
    run(work, b"", b"1\n0\n0\n0\n", 4396)

    # Quantum 0 with a long finite life: the same batches, and root still sees
    # one turn with no cut, because a batch boundary is not a yield.
    pack(work, [], {
        "root": ("num 1\nnum 3000000\nlaunch\nsave 1\nglobal 1\nnum 0\nnum 20000000\nlimit\nsay\n"
                 "num 0\nsave 2\nlabel 1\nglobal 1\nresume\ndup\nnum 3\neq\nunless 2\n"
                 "drop\nglobal 2\nnum 1\nadd\nsave 2\njump 1\nlabel 2\nsay\nglobal 2\nsay\nret\n"),
        "endless": ("label 1\nnum 1\nsub\ndup\nunless 2\njump 1\nlabel 2\nsay\nret\n"),
    })
    run(work, b"", b"1\n0\n0\n0\n", 4396)
