// The kitchen on the host, for tests that boot thousands of recipes: the real
// runtime.c and loader.c with a scripted serial port. It has no board,
// interrupts or native image. Its clock moves only when the recipe waits.
// usage: host_kitchen RECIPE.meow [KEYS]
// KEYS is what gets typed, all of it ready at once. A zero byte is a pause: one
// wait finds no key and lasts to its deadline. A byte 1 is for tests only: the
// next read that doesn't wait finds no key, once, and a wait skips it. With
// HOST_KITCHEN_ROOT set, it says the most turns root gave between two real waits
// as @turns:N, and
// says how many instructions the root ran, as @root:N on stderr, when it ends.
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#define begin_instruction runtime_begin_instruction
#include "runtime.c"
#undef begin_instruction
enum { MAX_KEYS=65536 };

// Root's instructions, and the most turns it gave children (resume, resume_with,
// give) between two real waits: the ones that refill its share.
// HOST_KITCHEN_TURN_TICKS=N moves the clock N ticks at each turn root gives, as
// if the child's work took that long. Without it the clock moves only at waits.
static unsigned long root_instructions, turns, peak;
static word now, turn_ticks;
void begin_instruction(word line, word opcode, word *shared_fuel, word here) {
    if (!current) {
        ++root_instructions;
        if (opcode==28 || opcode==52 || opcode==72) {
            if (++turns>peak) peak=turns;
            now+=turn_ticks;
        }
    }
    runtime_begin_instruction(line,opcode,shared_fuel,here);
}
static void count_root(void) { fprintf(stderr,"@root:%lu\n@turns:%lu\n",root_instructions,peak); }

static jmp_buf caught;
// loader.c declares kitchen_catch(void) and calls kitchen_catch(); setjmp has
// to run in the caller's frame, so the call becomes one and the rest stays.
#define kitchen_catch(x) CATCH_##x
#define CATCH_void board_catch(void)
#define CATCH_ ((word)setjmp(caught))
#include "archive.c"
#include "loader.c"

static byte source[ARCHIVE_BYTES+1];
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
static byte keys[MAX_KEYS];
static size_t typed, taken;
word kitchen_waited; // set after a wait that no key cut short, as on the board
word kitchen_now(void) { return now; }
void kitchen_idle(word deadline) {
    if (deadline<=now) return;
    now=deadline;
    kitchen_waited=1;
    turns=0;
}
enum { EMPTY_READ=1 };
word key(void) {
    if (taken<typed && keys[taken]==EMPTY_READ) { ++taken; return ~0UL; }
    return taken<typed && keys[taken] ? keys[taken++] : ~0UL;
}
word kitchen_wait(word deadline) {
    while (taken<typed && keys[taken]==EMPTY_READ) ++taken;
    word k=key();
    if (k!=~0UL) return k;
    kitchen_idle(deadline);
    if (taken<typed) ++taken; // that pause is over
    return k;
}
void uart(word c) { putchar((int)c); }

int main(int argc, char **argv) {
    FILE *f=argc==2 || argc==3 ? fopen(argv[1],"rb") : 0;
    if (!f) return 2;
    length=fread(source,1,sizeof source,f);
    fclose(f);
    if (argc==3) {
        if (!(f=fopen(argv[2],"rb"))) return 2;
        typed=fread(keys,1,sizeof keys,f);
        if (getc(f)!=EOF) return 2; // more than it holds: say so, don't lose the end
        fclose(f);
    }
    if (getenv("HOST_KITCHEN_ROOT")) atexit(count_root);
    if (getenv("HOST_KITCHEN_TURN_TICKS")) turn_ticks=strtoul(getenv("HOST_KITCHEN_TURN_TICKS"),0,10);
    julia(0);
    return 0;
}
