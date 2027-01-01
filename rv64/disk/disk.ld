OUTPUT_ARCH(riscv)
ENTRY(_start)
MEMORY {
    ram (rwx) : ORIGIN = 0x80000000, LENGTH = 128M
}
SECTIONS {
    .text : { KEEP(*(.text.init)) *(.text .text.*) } >ram
    .rodata : { *(.rodata .rodata.* .srodata .srodata.*) } >ram
    .data : { *(.data .data.* .sdata .sdata.*) } >ram
    .bss (NOLOAD) : {
        . = ALIGN(8);
        __bss_start = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(8);
        __bss_end = .;
    } >ram
    __stack_top = ORIGIN(ram) + LENGTH(ram);
    ASSERT(__bss_end <= __stack_top - 1M, "disk image leaves less than 1 MiB of stack")
    /DISCARD/ : { *(.eh_frame .eh_frame.* .comment) }
}
