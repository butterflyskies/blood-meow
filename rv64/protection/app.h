#ifndef KITCHEN_APP_H
#define KITCHEN_APP_H
#include "../images.h"
#include "../instruction.h"

// Only the current frame travels with the operand stack. Non-integers
// are opaque references for this turn, never machine addresses.
struct app_state {
    word pc, done, sp, valid, stack[32], slot[8];
};
enum {
    APP_BOUNDARY, APP_SERVICE,
    APP_UNDERFLOW, APP_OVERFLOW, APP_INTEGER, APP_UNSET
};

void app_run(struct app_state *s, const struct instruction *page,
             word base, word limit, word budget);
#ifdef USER_APPS
enum { APP_PAGE=4096, APP_WORDS=APP_PAGE/sizeof(struct instruction) };
word app_dispatch(word *pc, const struct instruction *page, word base, word limit);
#endif
#endif
