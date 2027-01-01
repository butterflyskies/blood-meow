# Single hart, QEMU virt -bios none. No interrupts, paging or firmware.
    .section .text.init,"ax",@progbits
    .globl _start
_start:
    csrw mie, zero
    csrci mstatus, 8
    la t0, failed
    csrw mtvec, t0
    la sp, __stack_top
    la t0, __bss_start
    la t1, __bss_end
1:  bgeu t0, t1, 2f
    sd zero, 0(t0)
    addi t0, t0, 8
    j 1b
2:  call main
    bnez a0, failed
    li t1, 0x5555
    j stop
    .balign 4
failed:
    li t1, 0x13333
stop:
    li t0, 0x10000000
1:  lbu t2, 5(t0)
    andi t2, t2, 0x40
    beqz t2, 1b
    li t0, 0x100000
    sw t1, 0(t0)
2:  j 2b
