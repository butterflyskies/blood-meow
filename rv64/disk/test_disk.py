"""Cold boots, one ELF. Only the first boot gets the payload."""
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def boot(image, command, expected, *, readonly=False, error=None):
    sectors = image.stat().st_size // 512
    mode = ",readonly=on" if readonly else ""
    name = image.name
    if error:
        (work / "inject.conf").write_text(f'[inject-error]\nevent = "{error}"\nerrno = "5"\n')
        name = "blkdebug:inject.conf:" + name
        mode = ",werror=report,rerror=report"
    result = subprocess.run([
        "qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M",
        "-bios", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
        "-nic", "none", "-kernel", "disk.elf", "-global", "virtio-mmio.force-legacy=false",
        "-drive", f"file={name},format=raw,if=none,id=hd0{mode}",
        "-device", "virtio-blk-device,drive=hd0",
    ], input=command, stdout=subprocess.PIPE, timeout=10, cwd=work)
    transcript = f"READY {sectors}\n{expected}OK\n".encode()
    if expected is None:
        transcript = b"FAIL\n" if readonly else f"READY {sectors}\nFAIL\n".encode()
    if result.returncode != (1 if expected is None else 0) or result.stdout != transcript:
        raise SystemExit(f"{image.name} {command[:1]!r} exit {result.returncode}: {result.stdout!r}")


def readback(image, expected):
    first, last = expected[:512], expected[-512:]
    boot(image, b"R", f"{first.hex()}\n{last.hex()}\n")
    if image.read_bytes() != expected:
        raise SystemExit("read changed the disk")


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(["sh", "rv64/disk/build.sh", work / "disk.elf"], check=True)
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
    print("PASS same ELF read 1024 bytes after restart; blank twin read zeroes")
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
    # A failed flush is not a promise that earlier writes were undone.
    boot(blank, b"R", None, error="read_aio")
    for event in ("write_aio", "flush_to_disk"):
        boot(blank, b"W" + first.hex().encode(), None, error=event)
    print("PASS device read, write and flush errors reach the caller")
