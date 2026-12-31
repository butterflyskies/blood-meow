#!/bin/sh
set -eu
exec qemu-system-riscv64 -machine virt -smp 1 -m 128M -bios none -display none \
    -monitor none -serial stdio -nic none -kernel "${1:-out/julia.elf}"
