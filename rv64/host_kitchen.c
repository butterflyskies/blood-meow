// The kitchen on the host, for tests that boot thousands of recipes: the real
// runtime.c and loader.c with a scripted serial port. It has no board,
// interrupts or native image, and its clock stands still.
// usage: host_kitchen RECIPE.meow
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include "runtime.c"

static jmp_buf caught;
// loader.c declares kitchen_catch(void) and calls kitchen_catch(); setjmp has
// to run in the caller's frame, so the call becomes one and the rest stays.
#define kitchen_catch(x) CATCH_##x
#define CATCH_void board_catch(void)
#define CATCH_ ((word)setjmp(caught))
#include "archive.c"
#include "loader.c"

static byte source[MAX_SOURCE+1];
static size_t length;
void initrd(const void *dtb, const byte **begin, const byte **end) {
    (void)dtb;
    *begin=source;
    *end=source+length;
}
_Noreturn void panic(void) {
    printf("!\n@line:%lu\n",kitchen_line);
    exit(1);
}
_Noreturn void kitchen_throw(word resume) { longjmp(caught,(int)resume); }
void event(word kind, word pid) { (void)kind; (void)pid; }
void clock_mode(void) {}
word kitchen_now(void) { return 0; }
void kitchen_idle(word deadline) { (void)deadline; }
word kitchen_wait(word deadline) { (void)deadline; return ~0UL; }
word key(void) { return ~0UL; }
word kitchen_waited; // the board sets this after a real wait; here it stays 0
void uart(word c) { putchar((int)c); }

int main(int argc, char **argv) {
    FILE *f=argc==2 ? fopen(argv[1],"rb") : 0;
    if (!f) return 2;
    length=fread(source,1,sizeof source,f);
    fclose(f);
    julia(0);
    return 0;
}
