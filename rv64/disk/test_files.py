"""Look files up through the file server (MEOW/files) and root's files.begin and files.step."""
import os
import subprocess
import sys
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory

from layout import layout

ROOT = 129 * 512

# Image 0 looks the app's file up twice in one boot, so a second life of the
# server reuses the first one's slot. Each lookup prints the sector requests,
# n, and then n bytes of root's buffer. 123 checks root's stack at the end.
RECIPE = """adopt "files"
num 123
num 512
bytes
save 0
num 2
store 0
label again
num 1
num 2
launch
dup
num 4096
num 0
limit
drop
global 0
call files.begin
label looking
unless looked
call files.step
jump looking
label looked
store 1
say
drop
load 1
say
num 0
store 2
label byte
load 2
load 1
lt
unless next
global 0
load 2
get
emit
load 2
num 1
add
store 2
jump byte
label next
load 0
num 1
sub
dup
store 0
unless done
jump again
label done
say
ret
"""


def assemble(source, name):
    out = work / f"{name}.meow"
    out.write_bytes(subprocess.check_output([work / "meow", "-a", source, "MEOW/lib"]))
    return out


def server(name, recipe):
    source = work / f"{name}.masm"
    source.write_text(recipe)
    return assemble(source, name)


def lookup(name, image, requests, n, data=b"", *, files=None):
    subprocess.run([sys.executable, "tools/pack_archive.py", work / "boot",
                    f"root={work / 'root.meow'}", f"files={files or work / 'files.meow'}",
                    f"app={work / 'app.meow'}", "--grant", "app=HELLO.TXT"], check=True)
    args = [
        "qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M",
        "-bios", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
        "-nic", "none", "-kernel", "kitchen.bin", "-initrd", "boot",
        "-global", "virtio-mmio.force-legacy=false",
    ]
    if image is not None:
        (work / "test.img").write_bytes(image)
        args += ["-drive", "file=test.img,format=raw,if=none,id=hd0",
                 "-device", "virtio-blk-device,drive=hd0"]
    out = subprocess.check_output(args, cwd=work, stdin=subprocess.DEVNULL, timeout=30)
    expected = (f"{requests}\n{n}\n".encode() + data) * 2 + b"123\n"
    if out != expected:
        raise SystemExit(f"{name}: expected {expected!r}, got {out!r}")
    if image is not None and (work / "test.img").read_bytes() != image:
        raise SystemExit(f"{name}: the disk changed")
    print(f"PASS files: {name}")


def busy(loops, then):
    # Eight instructions a loop, `label` included: 3840 loops is 7.5 slices
    # of 4096 instructions, so 7 cuts before `then`; 4352 is 8.5, so 8.
    return (f"num {loops}\nstore 0\nlabel busy\nload 0\nnum 1\nsub\ndup\nstore 0\n"
            "unless then\njump busy\nlabel then\n" + then)


def asks(count, then):
    # A server that asks for sector 0 count times, then runs `then`.
    return ("num 512\nbytes\n" + f"num {count}\nstore 0\n" + "label ask\nload 0\nunless then\n"
            "give_back\nnum 0\nyield_value\nload 0\nnum 1\nsub\nstore 0\njump ask\n"
            "label then\n" + then)


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(["sh", "rv64/kitchen.sh", work / "kitchen.bin"],
                   env={**os.environ, "MEOW_DISK": "1"}, check=True)
    subprocess.run(["./build.sh", work / "meow"], check=True)
    subprocess.run([sys.executable, "rv64/disk/scenic_fixture.py", work / "fixture.img"], check=True)
    template = (work / "fixture.img").read_bytes()
    (work / "root.masm").write_text(RECIPE)
    assemble(work / "root.masm", "root")
    assemble("MEOW/files/files.masm", "files")
    server("app", "ret\n")

    note = b"Mochi took the scenic route.\n"
    # Boot sector, FAT header, the root's sectors up to the entry, then the
    # FAT entry. Root reads the file's sector itself.
    lookup("first entry", layout(template, 1, [2], note), 4, len(note), note)
    # Sectors 0, 1, 129, 130, then 64 for the last cluster's FAT entry.
    # Root reads 16383.
    lookup("relocated", layout(template, 18, [16224], note), 5, len(note), note)
    lookup("65th entry", layout(template, 64, [300], note), 8, len(note), note)
    full = bytes(range(256)) * 2
    lookup("512th entry, 512 bytes", layout(template, 511, [16224], full), 35, 512, full)
    lookup("one byte", layout(template, 1, [256], b"A"), 4, 1, b"A")

    # Both walk every root sector: 34 requests. Only one is a file.
    empty = layout(template, 511, [2], b"x")
    pack_into("<HI", empty, ROOT + 511*32 + 26, 0, 0)
    for fat in (512, 65 * 512):
        pack_into("<H", empty, fat + 4, 0)
    lookup("empty file in the last slot", empty, 34, 0)
    missing = layout(template, 511, [2], note)
    missing[ROOT + 511*32 + 10] = ord("Z")
    lookup("missing name", missing, 34, -1)

    lookup("513 bytes", layout(template, 1, [2, 4], b"B" * 513), 3, -3)
    outside = layout(template, 1, [2], note)
    pack_into("<H", outside, ROOT + 32 + 26, 16226)
    lookup("cluster outside the volume", outside, 3, -2)
    unsigned = layout(template, 1, [2], note)
    unsigned[510] = 0
    lookup("bad signature", unsigned, 1, -2)
    lookup("no disk", None, 0, -2)

    # Servers that break the protocol. Root's answer never depends on what
    # she says about herself.
    plain = layout(template, 1, [2], note)
    data = 65536 + 161
    refuse = "num 0\nnum 1\nsub\nyield_value\nret\n"
    cases = [
        ("a 36th request", asks(36, "ret\n"), 35, -6, b""),
        ("35 requests, then root's own read", asks(35, f"num {data}\nyield_value\ndrop\n"
         f"num {131072 + len(note)}\nyield_value\nret\n"), 35, len(note), note),
        ("a sector past the disk", "num 512\nbytes\ngive_back\nnum 60000\nyield_value\nret\n",
         1, -2, b""),
        ("spins before her first request", "label spin\njump spin\n", 0, -6, b""),
        ("spins after her last allowed request", asks(35, "label spin\njump spin\n"),
         35, -6, b""),
        ("answers after 7 cuts in a row", busy(3840, refuse), 0, -1, b""),
        ("stopped at the 8th cut in a row", busy(4352, refuse), 0, -6, b""),
        ("dies mid-lookup", asks(1, "text \"boom\"\nfail\n"), 1, -5, b""),
        ("a length with no file sector", "num 131073\nyield_value\nret\n", 0, -6, b""),
        ("a file sector with length 0", f"num {data}\nyield_value\ndrop\n"
         "num 131072\nyield_value\nret\n", 0, -6, b""),
        ("513 bytes claimed", f"num {data}\nyield_value\ndrop\nnum {131072 + 513}\n"
         "yield_value\nret\n", 0, -6, b""),
        ("two file sectors", f"num {data}\nyield_value\ndrop\nnum {data}\nyield_value\nret\n",
         0, -6, b""),
        # Ari: a sector request after the file's sector would overwrite its bytes.
        ("a sector after the file's sector", f"num 512\nbytes\nnum {data}\nyield_value\ndrop\n"
         f"give_back\nnum 0\nyield_value\ndrop\nnum {131072 + len(note)}\nyield_value\nret\n",
         0, -6, b""),
        ("an unknown refusal", "num 0\nnum 4\nsub\nyield_value\nret\n", 0, -6, b""),
        ("a plain yield", "yield\nret\n", 0, -6, b""),
        ("ends without answering", "ret\n", 0, -6, b""),
    ]
    for name, recipe, requests, n, payload in cases:
        lookup(name, plain, requests, n, payload, files=server("liar", recipe))
