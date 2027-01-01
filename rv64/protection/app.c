// Ordinary MEOW applications. The decoded page is read-only; pc and
// decoded branch targets are absolute, even across a page change.
#include "app.h"

static inline __attribute__((always_inline)) int is_integer(word x) {
    return x+0x80000000UL<=0xffffffffUL; // sign-extended i32
}

__attribute__((section(".usertext")))
void app_run(struct app_state *s, const struct instruction *page,
             word base, word limit, word budget) {
    register word reason __asm__("a0");
    while (s->pc>=base && s->pc<limit && s->done<budget) {
        const struct instruction *ins=&page[s->pc-base];
        word next=s->pc+1, a=ins->arg, x, y;
        switch (ins->opcode) {
        case 0: // num
            x=a;
            goto push;
        case 2: // load (the decoder restricts slot numbers to 0..7)
            if (!(s->valid & (1UL<<a))) {
                reason=APP_UNSET;
                goto stop;
            }
            x=s->slot[a];
            goto push;
        case 3: // store
            if (!s->sp) goto empty;
            s->slot[a]=s->stack[--s->sp];
            s->valid|=1UL<<a;
            break;
        case 6: break; // label
        case 7: next=a; break; // jump
        case 8: // unless
            if (!s->sp) goto empty;
            x=s->stack[--s->sp];
            if (!is_integer(x)) goto range;
            if (!x) next=a;
            break;
        case 13: // dup
            if (!s->sp) goto empty;
            x=s->stack[s->sp-1];
            goto push;
        case 14: // drop
            if (!s->sp) goto empty;
            --s->sp;
            break;
        case 15: case 16: case 17: case 70: // add, sub, eq, lt
            // Fond retains the stack at the fault. Pop and check each
            // operand in order, just like integer(pop()) in the kitchen.
            if (!s->sp) goto empty;
            y=s->stack[--s->sp];
            if (!is_integer(y)) goto range;
            if (!s->sp) goto empty;
            x=s->stack[--s->sp];
            if (!is_integer(x)) goto range;
            if (ins->opcode==15) x+=y;
            else if (ins->opcode==16) x-=y;
            else if (ins->opcode==17) x=x==y;
            else x=(long)x<(long)y;
            if (!is_integer(x)) goto range;
push:
            if (s->sp>=sizeof s->stack / sizeof s->stack[0]) {
                reason=APP_OVERFLOW;
                goto stop;
            }
            s->stack[s->sp++]=x;
            break;
        default:
            reason=APP_SERVICE;
            goto stop;
        }
        s->pc=next;
        ++s->done;
    }
    reason=APP_BOUNDARY;
    goto stop;
empty:
    reason=APP_UNDERFLOW;
    goto stop;
range:
    reason=APP_INTEGER;
stop:
    // A service or fault still points at its uncharged instruction.
    __asm__ volatile ("ecall\n1: j 1b" : : "r"(reason) : "memory");
    __builtin_unreachable();
}
