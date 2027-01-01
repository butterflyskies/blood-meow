// One command per boot, on a disposable test disk only. W takes exactly
// 1024 hex digits without a terminator. R prints the two independent reads.
#include "driver.h"

enum { SECTOR_BYTES = 512 };
static unsigned char first[SECTOR_BYTES], last[SECTOR_BYTES];

static void print(const char *s) {
    while (*s) uart(*s++);
}

static void decimal(unsigned long n) {
    char digits[20];
    unsigned i = 0;
    do {
        digits[i++] = '0' + n % 10;
        n /= 10;
    } while (n);
    while (i) uart(digits[--i]);
}

static int nibble(unsigned char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static void dump(const unsigned char *sector) {
    const char *hex = "0123456789abcdef";
    for (unsigned i = 0; i < SECTOR_BYTES; ++i) {
        uart(hex[sector[i] >> 4]);
        uart(hex[sector[i] & 15]);
    }
    uart('\n');
}

int main(void) {
    if (!disk_init()) goto fail;
    unsigned long count = disk_capacity();
    if (count < 2) goto fail;
    print("READY ");
    decimal(count);
    uart('\n');

    unsigned char command = receive();
    if (command != 'W' && command != 'R') goto fail;
    // count is the first invalid sector, not the last valid one.
    if (disk_read(count, first) || disk_write(count, last)) goto fail;
    if (command == 'W') {
        for (unsigned i = 0; i < SECTOR_BYTES; ++i) {
            int hi = nibble(receive());
            if (hi < 0) goto fail;
            int lo = nibble(receive());
            if (lo < 0) goto fail;
            first[i] = (hi << 4) | lo;
            last[i] = (unsigned char)~first[i];
        }
        if (!disk_write(0, first) || !disk_write(count - 1, last) || !disk_flush())
            goto fail;
    } else {
        if (!disk_read(0, first) || !disk_read(count - 1, last)) goto fail;
        dump(first);
        dump(last);
    }
    print("OK\n");
    return 0;
fail:
    print("FAIL\n");
    return 1;
}
