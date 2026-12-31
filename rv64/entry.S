    .section .text.init,"ax",@progbits
    .globl _start
    .type _start,@function
_start:
    # QEMU virt, -bios none -smp 1. The reset stub enters in machine mode.
    .option push
    .option norelax
    la gp, __global_pointer$
    .option pop
    la sp, __stack_top
    # Only kitchen_idle opens a window for machine timer delivery.
    .option push
    .option arch,+zicsr
    csrci mstatus, 8
    csrw mie, zero
    la t0, kitchen_trap
    csrw mtvec, t0
    .option pop
    la t0, __bss_start
    la t1, __bss_end
1:
    bgeu t0, t1, 2f
    sd zero, 0(t0)
    addi t0, t0, 8
    j 1b
2:
    mv a0, a1                 # virt device tree for the cartridge loader
    call julia
    call finish
3:
    j 3b
    .size _start, .-_start
