// Host-only mailbox test: what a failed take keeps, and where endpoints end.
#include <assert.h>
#include <setjmp.h>
#include "runtime.c"

static jmp_buf tripped;
_Noreturn void panic(void) { longjmp(tripped,1); }
_Noreturn void kitchen_throw(word resume) { (void)resume; panic(); }
word resolve(word label) { return label; }
void event(word kind, word pid) { (void)kind; (void)pid; }
void clock_mode(void) { panic(); }
void kitchen_idle(word deadline) { (void)deadline; panic(); }
word kitchen_now(void) { panic(); }
word kitchen_wait(word deadline) { (void)deadline; panic(); }
word key(void) { panic(); }
void uart(word byte) { (void)byte; panic(); }

#define FAULTS(x) do { word sp_=task()->sp; \
    if (!setjmp(tripped)) { x; assert(!"expected a fault"); } task()->sp=sp_; } while (0)

int main(void) {
    // One free word and a message waiting: the take faults and keeps it.
    Task *root=task();
    root->mail=5;
    root->has_mail=1;
    root->sp=STACK-1;
    FAULTS(op(TAKE,0,0));
    assert(root->has_mail && root->mail==5);
    root->sp=STACK-2;
    op(TAKE,0,0);
    assert(pop()==1 && pop()==5 && !root->has_mail);
    root->sp=0;

    // A stray 0 or a negative endpoint faults; it never reads as "mine".
    push(0); push(1); FAULTS(op(POST,0,0));
    push(0UL-1); push(1); FAULTS(op(POST,0,0));

    // The last generation that fits a positive 32-bit endpoint, then none.
    tasks[1]=(Task){.generation=0x7fffff,.in_use=1};
    children=1;
    push(handle_for(1)); op(ENDPOINT,0,0);
    word e=pop();
    assert(e==0x7fffff01UL);
    push(e); push(3); op(POST,0,0);
    assert(pop()==1 && tasks[1].mail==3);
    tasks[1].generation++;
    tasks[1].has_mail=0;
    push(handle_for(1)); FAULTS(op(ENDPOINT,0,0));
    push(e); push(4); op(POST,0,0);
    assert(pop()==0 && !tasks[1].has_mail); // the old life's endpoint is stale
    return 0;
}
