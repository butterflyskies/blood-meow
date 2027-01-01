# First disk: what survives a cold boot?

From the repository root, with Blood, Python 3, clang, LLD and qemu-system-riscv64:

    python3 rv64/disk/test_disk.py

The test creates **disposable** raw images in a temporary directory. Never
attach a real disk: the write command overwrites the first and last sectors.
[The MEOW cartridge](../../MEOW/disk.masm) interprets the command,
selects the sectors, builds both payloads and emits the response. This
first test uses no filesystem or shell. The host swaps in a second recipe with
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
| sys230 | bytes sector → success bit (read into that buffer) |
| sys231 | bytes sector → success bit (write from that buffer) |

Indices outside 0..511 and bytes outside 0..255 fault. An invalid sector
returns 0. A failed read leaves scratch unchanged. A new boot starts empty.
No driver initialization is needed for byte access alone.

`sys230` and `sys231` take a root buffer made with `bytes` instead of the
scratch, so a recipe can hold several sectors at once (a FAT sector and a
data sector, say). The buffer must be exactly 512 bytes: any other size
returns 0 and changes neither buffer nor disk. The driver still copies
through its own DMA buffer; the device never sees the caller's buffer.
`sys227`/`sys228` and the scratch are unchanged.

## The scenic route: read a fragmented file

[scenic.masm](../../MEOW/scenic.masm) finds `HELLO.TXT` in a FAT16 root
directory and prints exactly its file bytes. The first cluster ends with
a newline. The next **physical** sector says `WRONG CLUSTER! LINEAR READ!`.
Follow the FAT instead and the file ends with `Mochi took the scenic route.`
All filesystem logic is in MEOW. The recipe uses only `sys224`, `sys225`
and `sys227` for disk access.

With Hypothesis installed, run `python3 rv64/disk/test_scenic.py` from the
repository root. In addition to fixed cases, it boots pairs of FAT16 images
with the same generated text in different root slots and disjoint cluster
chains. Each boot must print exactly that text and leave the image unchanged.
A pinned pair takes a backwards step from cluster 256 to 255 across a FAT
sector boundary. Try the two original routes by hand with one kernel and
one cartridge:

```sh
work=$(mktemp -d)
./build.sh "$work/meow"
MEOW_DISK=1 sh rv64/kitchen.sh "$work/kitchen.bin"
"$work/meow" -a MEOW/scenic.masm > "$work/scenic.meow"
for option in '' --relocated; do
    python3 rv64/disk/scenic_fixture.py "$work/test.img" $option
    qemu-system-riscv64 -machine virt -smp 1 -m 128M -bios none \
        -display none -monitor none -serial stdio -nic none \
        -kernel "$work/kitchen.bin" -initrd "$work/scenic.meow" \
        -global virtio-mmio.force-legacy=false \
        -drive "file=$work/test.img,format=raw,if=none,id=hd0" \
        -device virtio-blk-device,drive=hd0
done
```

The two fixtures put the same 541 bytes at clusters 2 → 4 and 263 → 523.
The latter puts the entry in the second root sector. The BIOS parameter
block supplies the reserved area, FAT sizes and root bounds. The first FAT
supplies each next cluster. The last 29 bytes come from the final sector;
the other 483 bytes are not printed.

This is a **bounded text reader**, not a filesystem checker. It assumes a
stable, unpartitioned disk with 512-byte sectors, one sector per cluster,
a 16-bit total sector count, one or two FATs (first authoritative), and
16–512 root entries in whole sectors. It requires a clean `ffff` second FAT
entry and data clusters below `fff0`. It reads the first matching regular
short name, 1–2048 bytes of printable ASCII or LF. It checks the chain
and text before printing, then rereads those sectors. A missing entry or
rejected input prints a `disk:` diagnostic and returns normally; discard
partial output on a device failure during the second pass.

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

## A note for the next boot

From the repository root, choose a **new** image path:

    python3 rv64/disk/keepsake.py 2026.img

The host preallocates a 42-byte, zero-filled `2026.TXT` on a temporary
8 MiB FAT16 volume. [The writer](../../MEOW/keepsake.masm) updates the
first 42 bytes of sector 161 and flushes. **Only run this writer on that
fixture.** It knows the sector, not how to allocate a file or update a FAT.
The note includes the literal text `\x00\xff` and ends with LF.

A second QEMU process boots the scenic reader with only its filename changed.
The script checks the whole image after each boot, including the unused tail
of the sector, and saves the verified disk without overwriting existing files.
To check the result independently with mtools and dosfstools:

    mtype -i 2026.img ::2026.TXT
    fsck.fat -n 2026.img

To read that note in Curiosity, follow the instructions below. Run
`cp 2026.img "$work/note.img"` just before `cd "$work"` and skip the `dd` step.

## A keepsake at the Curiosity prompt

`run memories` is an opt-in, fixed-location demo, **not** a FAT lookup.
Use a disposable image with a 42-byte note (including LF) at the start of
sector 161. On the keepsake disk this is the preallocated `2026.TXT`.
Only attach a trusted fixture: the child emits those bytes verbatim.

From the repo root, run `python3 rv64/disk/test_memories.py` for the
automated boots. To try a note of your own:

    work=$(mktemp -d)
    sh rv64/disk/build_memories.sh "$work"
    cd "$work"
    printf '%s\n' 'First memory: a cat sleeps near the fire.' | dd of=note.img bs=512 seek=161 conv=sync
    qemu-system-riscv64 -machine virt -smp 1 -m 128M -bios none \
      -display none -monitor none -serial stdio -nic none \
      -kernel kitchen.bin -initrd boot -global virtio-mmio.force-legacy=false \
      -drive file=note.img,format=raw,if=none,id=hd0,snapshot=on \
      -device virtio-blk-device,drive=hd0

Try `ls`, `run memories`, `run hello`, then `quit`.

The build expands the `#disk` markers in Curiosity before assembly; the
ordinary shell cartridge is unchanged. For the exact foreground name
`memories`, the [root fragment](../../MEOW/memories-root.masm) reads
sector 161 once with `sys227`. It launches the [isolated child](../../MEOW/memories.masm)
with length 42 and passes one byte per `sys21`. The child emits it and
answers with the remaining count via `sys20`, returning after the final
byte. No disk or buffer handle crosses. A failed read launches no child.
An unexpected yield or wrong count stops the transfer; bytes already
printed stay printed. Background `spawn memories` is refused.
