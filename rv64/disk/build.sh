#!/bin/sh
# From the repository root. Standalone; no dependency on a cartridge.
set -eu
out=${1:-out/disk.bin}
mkdir -p "$(dirname "$out")"
case "$out" in *.bin) set -- -Wl,--oformat=binary;; *) set --;; esac
clang --target=riscv64-unknown-elf -march=rv64im_zicsr -mabi=lp64 -mcmodel=medany \
    -mno-relax -Os -ffreestanding -Wall -Wextra -Werror -nostdlib -fuse-ld=lld \
    -T rv64/disk/disk.ld "$@" rv64/disk/start.S rv64/disk/driver.c rv64/disk/main.c -o "$out"
