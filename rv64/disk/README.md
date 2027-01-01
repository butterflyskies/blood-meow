# First disk: what survives a cold boot?

From the repository root, with Python 3, clang, LLD and qemu-system-riscv64:

    python3 rv64/disk/test_disk.py

The test creates **disposable** raw images in a temporary directory. Never
attach a real disk: the write command overwrites the first and last sectors.
There is no partition table or filesystem. This standalone, single-hart
M-mode test has no MEOW interpreter, workers or shell.

One RV64 ELF boots in a new QEMU process for each command. The first boot
gets a fresh stamp over serial, embedded zero and FF bytes, all 256 byte
values and a final A5 byte. The host checks the entire 8 MiB image after
shutdown. The next boot only gets R. The host compares both returned sectors
with the original payload and its inverse, then tries a blank twin and an
odd-sized image. Further boots try malformed input, a read-only device,
and QEMU blkdebug failures on read, write and flush.

## One boot by hand

In a fresh scratch directory after building from the repository root with
`sh rv64/disk/build.sh /path/to/scratch/disk.elf`:

    truncate -s 8M scratch.img
    qemu-system-riscv64 -machine virt -smp 1 -m 128M -bios none \
      -display none -monitor none -serial stdio -nic none -kernel disk.elf \
      -global virtio-mmio.force-legacy=false \
      -drive file=scratch.img,format=raw,if=none,id=hd0 \
      -device virtio-blk-device,drive=hd0

After READY and a decimal count of 512-byte sectors, send one command
without a newline. Both commands check that the first out-of-range sector
is refused. Attach exactly one disk. It must be writable and have at least two sectors.

* R prints sector zero and the last sector as two lines of lowercase hex.
* W followed by 1024 hex digits writes those bytes to sector zero and
  their bitwise inverse to the last sector, then requests a flush.

OK means success and exit 0. FAIL means exit 1, **not** rollback.
A clean shutdown and reopen do not simulate loss of host power.

## Ownership

Only the trusted driver publishes physical addresses. The device gets a
fixed queue, header, status byte and one 512-byte transfer buffer, never
the caller's array. This assumes a trusted QEMU device and coherent memory;
there is no IOMMU. Capacity is fixed at initialization. No hotplug.

A write copies in before submission. A read copies out only after a complete,
successful response. Polling is synchronous. A transport failure or timeout
takes the driver offline; DMA storage stays reserved until the VM exits.
Timeout is not proof the device stopped.

For a later asynchronous worker interface, retire the worker separately
from the request. A dead owner's request still occupies the slot until
completion or verified quiescence. Discard its result, clear the buffer
before reuse and never deliver to a replacement life. Test delayed completion
after slot reuse before claiming that behavior; this demo has no worker death.
