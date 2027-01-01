# First disk: what survives a cold boot?

From the repository root, with Blood, Python 3, clang, LLD and qemu-system-riscv64:

    python3 rv64/disk/test_disk.py

The test creates **disposable** raw images in a temporary directory. Never
attach a real disk: the write command overwrites the first and last sectors.
[The MEOW cartridge](../../MEOW/disk.masm) interprets the command,
selects the sectors, builds both payloads and emits the response. There
is no filesystem or shell here. The host swaps in a second recipe with
no command input to demonstrate that sectors 161 and 163 work as well.

One RV64 kitchen boots in a new QEMU process for each command. The first boot
gets a fresh stamp over serial, embedded zero and FF bytes, all 256 byte
values and a final A5 byte. The host checks the entire 8 MiB image after
shutdown. The next boot only gets R. The host compares both returned sectors
with the original payload and its inverse, then tries a blank twin and an
odd-sized image. Further boots try malformed input, a read-only device,
and QEMU blkdebug failures on read, write and flush.

## One boot by hand

From the repository root:

    work=$(mktemp -d)
    ./build.sh "$work/meow"
    "$work/meow" -a MEOW/disk.masm > "$work/disk.meow"
    MEOW_DISK=1 sh rv64/kitchen.sh "$work/kitchen.bin"
    cd "$work"

    truncate -s 8M scratch.img
    printf R | qemu-system-riscv64 -machine virt -smp 1 -m 128M -bios none \
      -display none -monitor none -serial stdio -nic none -kernel kitchen.bin -initrd disk.meow \
      -global virtio-mmio.force-legacy=false \
      -drive file=scratch.img,format=raw,if=none,id=hd0 \
      -device virtio-blk-device,drive=hd0

Supply one command on stdin without a newline. The recipe prints READY
and a decimal count of 512-byte sectors. It polls sys14 under the ordinary
instruction budget, so pipe the complete input rather than typing it. Both commands check that the first out-of-range sector
is refused. Attach exactly one disk. It must be writable and have at least two sectors.

* R prints sector zero and the last sector as two lines of lowercase hex.
* W followed by 1024 hex digits writes those bytes to sector zero and
  their bitwise inverse to the last sector, then requests a flush.

Check the final line: OK means success; FAIL means failure, **not** rollback.
Both are normal MEOW returns (exit 0). Discard partial output on failure.
A truncated input can exhaust the instruction budget instead.
A clean shutdown and reopen do not simulate loss of host power.

## Experimental root calls

Only the opt-in cartridge kitchen accepts these. The stock kitchen, AOT
and hosted interpreter do not implement them. The root gets a single
zeroed 512-byte scratch buffer, not a handle or a physical address.

| Call | Stack in → out |
| --- | --- |
| sys224 | → sector count, or 0 if offline or above 2147483647 |
| sys225 | index → byte |
| sys226 | index byte → nothing |
| sys227 | sector → success bit (read into scratch) |
| sys228 | sector → success bit (write from scratch) |
| sys229 | → success bit (flush) |

Indices outside 0..511 and bytes outside 0..255 fault. An invalid sector
returns 0. A failed read leaves scratch unchanged. A new boot starts empty.
No driver initialization is needed for byte access alone.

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
