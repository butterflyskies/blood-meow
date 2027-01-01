# First Paw: one store the hardware refuses

Run from the repository root with the same Clang, LLD and QEMU as the
kitchen. This boots a separate, single-hart RV64 image on QEMU `virt`:

```sh
sh rv64/protection/test.sh
```

Machine mode (M) gives each program two 4 KiB physical memory protection
(PMP) windows: its code is readable and executable, its data readable and
writable. Neither window covers the other program or the UART. The rules
are unlocked so M can change them on dispatch. See the RISC-V machine
[specification](https://github.com/riscv/riscv-isa-manual/blob/main/src/priv/machine.adoc)
on PMP and naturally aligned power-of-two ranges.

1. The worker runs in user mode (U). It stores 73 in its own page, then
   tries the same store in the sibling's page. M checks the previous
   privilege, cause 7, the exact store instruction and the fault address
   reported by QEMU. Both pages must have their expected values: 73 and 7.
2. M switches both windows. The sibling starts in U, increments its 7
   to 8 and calls M. M checks the U-mode call (cause 8), its location
   and the new value before reporting success.

To see QEMU's own trap log, build and run the image directly:

```sh
sh rv64/protection/build.sh
qemu-system-riscv64 -machine virt -smp 1 -m 128M -bios none -display none \
    -monitor none -serial stdio -nic none -kernel out/first-paw.elf -d int
```

This is a fixed pair of stackless assembly programs, not MEOW task
isolation. There is no general context switch, register scrubbing, timer,
Fond or restart policy in this image. The kitchen hasn't changed.
