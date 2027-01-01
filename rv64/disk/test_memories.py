"""One disk kitchen and boot archive. Only the attached raw disk changes."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def boot(work, name, image, answer):
    args = [
        "qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M",
        "-bios", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
        "-nic", "none", "-kernel", "kitchen.bin", "-initrd", "boot",
        "-global", "virtio-mmio.force-legacy=false",
    ]
    if image is not None:
        disk = work / "test.img"
        disk.write_bytes(image)
        args += ["-drive", "file=test.img,format=raw,if=none,id=hd0",
                 "-device", "virtio-blk-device,drive=hd0"]
    keys = b"run memories\nspawn memories\nrun memories\nrun hello\nquit\n"
    out = subprocess.check_output(args, cwd=work, timeout=30, input=keys)
    turn = b"curiosity> run memories\n" + answer
    expected = (b"the kitchen is warm. type help\n" + turn
                + b"curiosity> spawn memories\ntry run memories\n" + turn
                + b"curiosity> run hello\nHello, butterfly!\nhello done\n"
                  b"curiosity> quit\ngoodnight!\n")
    # Compare raw bytes up to the clock trace, including the very next prompt.
    if not out.startswith(expected + b"@clock:mtime:10000000\n"):
        raise SystemExit(f"{name}: expected {expected!r} before trace, got {out!r}")
    if image is not None and disk.read_bytes() != image:
        raise SystemExit(f"{name}: run memories changed the disk")
    print(f"PASS memories: {name} twice, spawn refused, then run hello")


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(["sh", "rv64/disk/build_memories.sh", work], check=True)
    # Sector 161 is the last valid sector. Distinct non-text bytes on either
    # side of the message expose a wrong offset or a read into sector slack.
    prefix = b"\xff" * (161 * 512)
    for note in (b"First memory: a cat sleeps near the fire.\n",
                 b"Other memory: a cat wakes before sunrise!\n"):
        if len(note) != 42:
            raise ValueError("fixture must be 42 bytes including LF")
        boot(work, note.decode().strip(), prefix + note.ljust(512, b"\xa5"), note)
    error = b"memories: disk read failed\n"
    boot(work, "sector 161 absent", prefix, error)
    boot(work, "no disk", None, error)

    # A plain yield isn't an acknowledgement. Sending the next byte with
    # sys21 would fault the shell. Stop the child and keep the prompt instead.
    source = work / "silent.masm"
    source.write_text("yield\nret\n")
    child = work / "silent.meow"
    with child.open("wb") as out:
        subprocess.run([work / "meow", "-a", source], stdout=out, check=True)
    subprocess.run([sys.executable, "tools/pack_archive.py", work / "boot",
                    f"shell={work / 'shell.meow'}", f"hello={work / 'hello.meow'}",
                    f"memories={child}"], check=True)
    boot(work, "plain yield", prefix + bytes(512), b"memories: transfer failed\n")
