#!/bin/sh
# Compile once. No MEOW application is an input to this link.
set -eu
out=${1:-out/kitchen.bin}
mkdir -p "$(dirname "$out")"
set --
if [ "${MEOW_DISK:-0}" = 1 ]; then
    set -- -DMEOW_DISK rv64/disk/driver.c
fi
clang -DMEOW_TEST_KEYWAIT="${MEOW_TEST_KEYWAIT:-0}" -DMEOW_TEST_TURNS="${MEOW_TEST_TURNS:-0}" \
    -DMEOW_TEST_REST_MISS="${MEOW_TEST_REST_MISS:-0}" -DMEOW_TEST_REST_MISSES="${MEOW_TEST_REST_MISSES:-2}" \
    --target=riscv64-unknown-elf -march=rv64im_zicsr -mabi=lp64 -mcmodel=medany \
    -DUSER_APPS -Os -ffreestanding -fno-jump-tables -fno-stack-protector \
    -Wall -Wextra -Werror -nostdlib -T rv64/link.ld -T rv64/protection/user.ld \
    -fuse-ld=lld -Wl,--oformat=binary rv64/entry.S rv64/board.c rv64/runtime.c \
    rv64/fdt.c rv64/archive.c rv64/loader.c \
    rv64/protection/switch.S rv64/protection/app.c "$@" -o "$out"
