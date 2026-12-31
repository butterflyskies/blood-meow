// QEMU virt RV64, one hart, machine mode. No libc, interrupts or host calls.
typedef unsigned long word;
#define UART ((volatile unsigned char *)0x10000000UL)
#define FINISHER (*(volatile unsigned int *)0x100000UL)

static unsigned char last = '\n';

void uart(word byte) {
    while (!(UART[5] & 0x20)) {} // 16550 transmit holding register empty
    last = (unsigned char)byte;
    UART[0] = last;
}

static _Noreturn void stop(unsigned int result) {
    while (!(UART[5] & 0x40)) {} // transmitter empty
    FINISHER = result;
    for (;;) {}
}

_Noreturn void panic(void) {
    uart('!'); uart('\n');
    stop(0x13333); // SiFive test device FAIL, exit code 1
}

struct sample { word kind, pid, cycle; };
static struct sample events[256];
static word count;

void event(word kind, word pid) {
    if (count == sizeof events / sizeof events[0]) panic();
    word cycle;
    __asm__ volatile (".option push\n.option arch,+zicsr\nrdcycle %0\n.option pop"
                      : "=r"(cycle) :: "memory");
    events[count].kind = kind;
    events[count].pid = pid;
    events[count].cycle = cycle;
    ++count;
}

static void decimal(word n) {
    char digits[20];
    unsigned int used = 0;
    do {
        digits[used++] = '0' + n % 10;
        n /= 10;
    } while (n);
    while (used) uart(digits[--used]);
}

_Noreturn void finish(void) {
    if (count && last != '\n') uart('\n');
    for (word i = 0; i < count; ++i) {
        uart('@'); decimal(events[i].kind);
        uart(':'); decimal(events[i].pid);
        uart(':'); decimal(events[i].cycle);
        uart('\n');
    }
    stop(0x5555); // PASS
}
