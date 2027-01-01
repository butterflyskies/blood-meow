"""Cold boots, one kitchen. Readback boots get no expected data."""
import os
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def run(image, command, *, readonly=False, error=None, recipe="disk.meow", kernel="kitchen.bin"):
    mode = ",readonly=on" if readonly else ""
    name = image.name
    if error:
        (work / "inject.conf").write_text(f'[inject-error]\nevent = "{error}"\nerrno = "5"\n')
        name = "blkdebug:inject.conf:" + name
        mode = ",werror=report,rerror=report"
    result = subprocess.run([
        "qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M",
        "-bios", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
        "-nic", "none", "-kernel", kernel, "-initrd", recipe,
        "-global", "virtio-mmio.force-legacy=false",
        "-drive", f"file={name},format=raw,if=none,id=hd0{mode}",
        "-device", "virtio-blk-device,drive=hd0",
    ], input=command, stdout=subprocess.PIPE, timeout=10, cwd=work)
    return result


def boot(image, command, expected, **options):
    sectors = image.stat().st_size // 512
    result = run(image, command, **options)
    transcript = f"READY {sectors}\n{expected}OK\n".encode()
    if expected is None:
        transcript = b"FAIL\n" if options.get("readonly") else f"READY {sectors}\nFAIL\n".encode()
    if result.returncode or result.stdout != transcript:
        raise SystemExit(f"{image.name} {command[:1]!r} exit {result.returncode}: {result.stdout!r}")


def readback(image, expected):
    first, last = expected[:512], expected[-512:]
    boot(image, b"R", f"{first.hex()}\n{last.hex()}\n")
    if image.read_bytes() != expected:
        raise SystemExit("read changed the disk")


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(["sh", "rv64/kitchen.sh", work / "kitchen.bin"],
                   env={**os.environ, "MEOW_DISK": "1"}, check=True)
    subprocess.run(["./build.sh", work / "meow"], check=True)

    def assemble(name, source):
        path = work / (name + ".masm")
        path.write_text(source)
        code = subprocess.check_output([work / "meow", "-a", path])
        (work / (name + ".meow")).write_bytes(code)

    assemble("disk", Path("MEOW/disk.masm").read_text())
    disk, blank = work / "saved.img", work / "blank.img"
    size = 8 * 1024 * 1024
    zero = bytes(size)
    disk.write_bytes(zero)
    blank.write_bytes(zero)
    prefix = b"meow\x00\xffmeow " + secrets.token_hex(12).encode() + b"\n" + bytes(range(256))
    first = prefix.ljust(511, b".") + b"\xa5"
    last = bytes(b ^ 255 for b in first)
    expected = first + zero[512:-512] + last
    boot(disk, b"W" + first.hex().encode(), "")
    if disk.read_bytes() != expected:
        raise SystemExit("write did not change exactly the two expected sectors")
    print("PASS saved sectors 0 and 16383:", first.splitlines()[0])
    readback(disk, expected)
    readback(blank, zero)
    print("PASS same kitchen read 1024 bytes after restart; blank twin read zeroes")
    # Non-power-of-two capacity, unrelated end sectors, no prior guest write.
    odd = bytes(reversed(first)) + bytes(511 * 512) + first
    blank.write_bytes(odd)
    readback(blank, odd)
    print("PASS 513-sector disk: read 0 and 512")
    boot(blank, b"W" + b"00" * 511 + b"0?", None)
    boot(blank, b"R", None, readonly=True)
    if blank.read_bytes() != odd:
        raise SystemExit("failed boot changed the disk")
    print("PASS malformed last digit and read-only device refused")
    boot(blank, b"?", None)
    boot(blank, b"W" + first.hex().upper().encode(), "")
    readback(blank, first + bytes(511 * 512) + last)
    # No command byte, no hex, no end sectors. Only the cartridge changes.
    assemble("inside", """
sys224
say
num 511
num 241
sys226
num 161
sys228
say
sys229
say
num 163
sys227
say
num 511
sys225
say
num 161
sys227
say
num 511
sys225
say
ret
""")
    before = bytearray(blank.read_bytes())
    before[163 * 512 + 511] = 37
    blank.write_bytes(before)
    result = run(blank, b"", recipe="inside.meow")
    before[161 * 512 + 511] = 241
    answers = b"513\n1\n1\n1\n37\n1\n241\n"
    if result.returncode or result.stdout != answers or blank.read_bytes() != before:
        raise SystemExit(f"interior sector swap failed: {result.stdout!r}")
    print("PASS MEOW alone selects 161 and 163 and constructs a different payload")
    # A failed flush is not a promise that earlier writes were undone.
    boot(blank, b"R", None, error="read_aio")
    for event in ("write_aio", "flush_to_disk"):
        boot(blank, b"W" + first.hex().encode(), None, error=event)
    print("PASS device read, write and flush errors reach the caller")

    for bad in ("num 512\nsys225", "num 0\nnum 256\nsys226"):
        assemble("bounds", bad + "\nret\n")
        result = run(blank, b"", recipe="bounds.meow")
        if result.returncode != 1 or b"@line:" not in result.stdout:
            raise SystemExit(f"expected buffer fault: {result.stdout!r}")
    assemble("child", "num 1\nnum 0\nsys2\nresume\nsay\ndrop\nret\nlabel 1\nsys224\nret\n")
    result = run(blank, b"", recipe="child.meow")
    if result.returncode or result.stdout != b"-1\n":
        raise SystemExit(f"expected child fault: {result.stdout!r}")
    print("PASS byte bounds and root-only access")
