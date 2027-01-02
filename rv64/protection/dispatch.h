// Included by runtime.c. One hart, no nested app turns. The only writable
// window holds this turn's values below the interpreter's native stack.
#include "app.h"
extern word user_turn(word *, const void *, void *, word);
static _Alignas(APP_PAGE) union {
    struct app_state state;
    word words[APP_PAGE/sizeof(word)];
} window;
_Static_assert(sizeof(struct app_state)<=APP_PAGE/2, "leave room for U stack");
_Static_assert(sizeof window.state.stack==sizeof tasks[0].stack &&
               sizeof window.state.slot==sizeof globals.slot, "app ABI mismatch");

// Keep machine addresses (including text and diagnostic pointers) out of U.
// A token indexes a value this task actually held at the start of this turn.
#define TOKEN (1UL<<63)
#define APP_BATCH 4096 // most MEOW instructions per U entry, whatever her slice
static word refs[STACK+SLOTS], nrefs;
static word encode_value(word v) {
    if (v+0x80000000UL<=0xffffffffUL) return v;
    refs[nrefs]=v;
    return TOKEN+nrefs++;
}
static word decode_value(word v) {
    if (v+0x80000000UL<=0xffffffffUL) return v;
    if (v-TOKEN>=nrefs) trip("invalid app reference");
    return refs[v-TOKEN];
}

word app_dispatch(word *pc, const struct instruction *page, word base, word limit) {
    Task *t=task();
    if (!current || !t->isolated || !t->image) panic();
    Frame *f=&t->frames[t->fp];
    // An endless life always has a quantum of her own (sys43).
    word budget=t->endless ? t->left : t->fuel;
    if (slice_of(t) && t->left<budget) budget=t->left;
    // One U batch stays well inside the watchdog; a batch that ends on its
    // budget returns APP_BOUNDARY and the loader simply enters again.
    if (budget>APP_BATCH) budget=APP_BATCH;
    // begin_instruction owns the ordering of slice cuts and fuel faults.
    if (!budget) {
        begin_instruction(kitchen_line,kitchen_op,0,*pc);
        panic(); // An isolated task with no budget cannot continue.
    }

    for (word i=0; i<APP_PAGE/sizeof(word); ++i) window.words[i]=0;
    struct app_state *s=&window.state;
    s->pc=*pc;
    s->sp=t->sp;
    s->valid=f->valid;
    nrefs=0;
    for (word i=0;i<t->sp;++i) s->stack[i]=encode_value(t->stack[i]);
    for (word i=0;i<SLOTS;++i)
        if (f->valid & (1UL<<i)) s->slot[i]=encode_value(f->slot[i]);

    word regs[32];
    for (word i=0;i<32;++i) regs[i]=0;
    regs[0]=(word)app_run;
    regs[2]=(word)&window+APP_PAGE;
    regs[10]=(word)s;
    regs[11]=(word)page;
    regs[12]=base;
    regs[13]=limit;
    regs[14]=budget;
    // Hardware interrupts resume the exact native PC. MEOW scheduling
    // still uses instruction counts, independent of the host clock.
    word ticks=0, cause;
    do {
        if (++ticks>64) trip("app turn timed out");
        cause=user_turn(regs,page,&window,10000);
    } while (cause==3);
    if (cause) trip("app protection fault");
    word why=regs[10];
    if (s->done>budget || s->sp>STACK || s->valid>>SLOTS ||
        why>APP_UNSET || (why==APP_BOUNDARY ? !s->done :
        (s->done==budget || s->pc<base || s->pc>=limit)))
        trip("invalid app return");

    for (word i=0;i<s->sp;++i) t->stack[i]=decode_value(s->stack[i]);
    for (word i=0;i<SLOTS;++i)
        if (s->valid & (1UL<<i)) f->slot[i]=decode_value(s->slot[i]);
    t->sp=s->sp;
    f->valid=s->valid;
    if (!t->endless) t->fuel-=s->done;
    if (slice_of(t)) t->left-=s->done;
    *pc=s->pc;
    return why;
}
