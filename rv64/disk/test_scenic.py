"""Boot a single read-only MEOW recipe against disposable FAT16 volumes."""
import os
import subprocess
import sys
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory


def boot(name, image, expected):
    disk = work / "test.img"
    disk.write_bytes(image)
    output = subprocess.check_output([
        "qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M",
        "-bios", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
        "-nic", "none", "-kernel", "kitchen.bin", "-initrd", "scenic.meow",
        "-global", "virtio-mmio.force-legacy=false",
        "-drive", "file=test.img,format=raw,if=none,id=hd0",
        "-device", "virtio-blk-device,drive=hd0",
    ], cwd=work, stdin=subprocess.DEVNULL, timeout=10)
    if output != expected:
        raise SystemExit(f"{name}: unexpected output {output!r}")
    if disk.read_bytes() != image:
        raise SystemExit(f"{name}: disk changed")
    print(f"PASS scenic: {name}")


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(["sh", "rv64/kitchen.sh", work / "kitchen.bin"],
                   env={**os.environ, "MEOW_DISK": "1"}, check=True)
    subprocess.run(["./build.sh", work / "meow"], check=True)
    code = subprocess.check_output([work / "meow", "-a", "MEOW/scenic.masm"])
    (work / "scenic.meow").write_bytes(code)

    fixture = work / "fixture.img"
    expected = b"Hello from Curiosity!\n" + b"." * 489 + b"\nMochi took the scenic route.\n"
    for options, name in [([], "2 -> 4"), (["--relocated"], "263 -> 523")]:
        subprocess.run([sys.executable, "rv64/disk/scenic_fixture.py", fixture, *options], check=True)
        image = fixture.read_bytes()
        boot(name, image, expected)
        if not options:
            original = image

    # Move both the FAT and the data area. Use a single 65-sector FAT,
    # two reserved sectors and a 256-entry root. Read all four clusters,
    # including every supported character and a last byte other than LF.
    volume = bytearray(len(original))
    volume[:512] = original[:512]
    pack_into("<HBH", volume, 14, 2, 1, 256)
    pack_into("<H", volume, 22, 65)
    volume[2*512:3*512] = original[512:1024]
    volume[67*512:68*512] = original[129*512:130*512]
    data = (b"\n" + bytes(range(32, 127))) * 21 + b"~" * 32
    pack_into("<I", volume, 67*512 + 32 + 28, len(data))
    for i, (cluster, link) in enumerate([(2, 4), (4, 5), (5, 6), (6, 0xfff8)]):
        pack_into("<H", volume, 2*512 + 2*cluster, link)
        offset = (83 + cluster - 2) * 512
        volume[offset:offset+512] = data[i*512:(i+1)*512]
    boot("different BPB, 2048 bytes, no final LF", volume, data)

    # Corrupt one field at a time. Even a late error must not leak a prefix.
    bad = b"disk: invalid, unsupported or unreadable\n"
    missing = b"disk: HELLO.TXT not found\n"
    entry = 129*512 + 32
    for name, offset, patch, outcome in [
        ("no signature", 510, b"\0", bad),
        ("wrong cluster size", 13, b"\x02", bad),
        ("short FAT", 22, b"\x01", bad),
        ("capacity mismatch", 19, b"\x01", bad),
        ("deleted", entry, b"\xe5", missing),
        ("wrong extension", entry+10, b"X", missing),
        ("directory", entry+11, b"\x10", missing),
        ("too long", entry+28, b"\x01\x08", bad),
        ("short chain", 516, b"\xff\xff", bad),
        ("bad cluster", 516, b"\xf7\xff", bad),
        ("cycle", 520, b"\x02\0", bad),
        ("binary last byte", 163*512 + 28, b"\0", bad),
        ("below space", 163*512 + 28, b"\x1f", bad),
        ("DEL", 163*512 + 28, b"\x7f", bad),
    ]:
        image = bytearray(original)
        image[offset:offset+len(patch)] = patch
        boot(name, image, outcome)
