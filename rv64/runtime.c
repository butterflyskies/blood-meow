// Freestanding RV64 helpers for the Julia MEOW subset. The compiled program
// chooses every task and queue operation. No allocator, scheduler or libc.
// Start with zeroed .bss. Integers and map keys in Julia fit in 32 bits;
// the high byte distinguishes handles and low-address string literals.
typedef unsigned long word;
_Static_assert(sizeof(word) == 8, "RV64 required");
extern void event(word kind, word pid);
extern void clock_mode(void), kitchen_idle(word deadline);
extern word kitchen_now(void);
extern void uart(word byte);
extern word key(void);
extern _Noreturn void panic(void);
extern word resolve(word label);

enum { STACK=32, SLOTS=8, FRAMES=8, TASKS=8, OBJECTS=16, WIDTH=16 };
enum { ENQUEUE, RESUME, CANCEL, YIELD, FAULT, DONE };
enum { KEY=45 }; // sys14
#define STRING (0x81UL << 56)
#define VECTOR (0x82UL << 56)
#define TABLE  (0x83UL << 56)
#define FIBER  (0x84UL << 56)
#define KIND(x) ((x) & (0xffUL << 56))
#define END (~0UL)
typedef struct { word back, valid, slot[SLOTS]; } Frame;
typedef struct {
    word dest, sp, fp, parent, pid, active, closed;
    word stack[STACK];
    Frame frames[FRAMES];
    char diagnostic[160];
} Task;
typedef struct { word len, kind, key[WIDTH], val[WIDTH]; } Object;
static Task tasks[TASKS];
static Object pool[OBJECTS];
static Frame globals;
static word current, children, used;

static char *decimal(char *p, word x);

// For panic: one line per task slot in use, then its stack, bottom first.
// @task:slot:pid:sp:fp:active:closed and @stack:slot[:value...], decimal.
void fond_tasks(void) {
    char buf[22];
    const char *s;
    for (word i=0; i<=children; i++) {
        Task *t=&tasks[i];
        word field[]={i,t->pid,t->sp,t->fp,t->active,t->closed};
        for (word k=0;k<6;k++) {
            s=k ? ":" : (i==current ? "@task*:" : "@task:");
            while (*s) uart((unsigned char)*s++);
            *decimal(buf,field[k])=0;
            for (s=buf;*s;) uart((unsigned char)*s++);
        }
        uart('\n');
        for (s="@stack:";*s;) uart((unsigned char)*s++);
        *decimal(buf,i)=0;
        for (s=buf;*s;) uart((unsigned char)*s++);
        for (word k=0;k<t->sp && k<STACK;k++) {
            uart(':');
            *decimal(buf,t->stack[k])=0;
            for (s=buf;*s;) uart((unsigned char)*s++);
        }
        uart('\n');
    }
}

static Task *task(void) { return &tasks[current]; }
word pc(void) { return task()->dest; }
void push(word x) {
    Task *t = task();
    if (t->sp >= STACK) panic();
    t->stack[t->sp++] = x;
}
word pop(void) {
    Task *t = task();
    if (!t->sp) panic();
    return t->stack[--t->sp];
}
void text(const char *s) {
    if (KIND((word)s)) panic();
    push(STRING | (word)s);
}
static const char *string(word x) {
    if (KIND(x) != STRING) panic();
    return (const char *)(x ^ STRING);
}
static char *decimal(char *p, word x) {
    char digits[20];
    word i=0;
    do { digits[i++] = (char)('0' + x%10); x /= 10; } while (x);
    while (i) *p++ = digits[--i];
    return p;
}
static void show(word x) {
    char buf[22], *p=buf;
    const char *s;
    if (KIND(x) == STRING) s=string(x);
    else {
        if (x>>63) { *p++='-'; x=0-x; }
        *decimal(p,x)=0;
        s=buf;
    }
    while (*s) uart((unsigned char)*s++);
}

static Object *object(word id) {
    word n=id ^ KIND(id);
    if (n >= used || pool[n].kind != KIND(id)) panic();
    return &pool[n];
}
static word find(Object *o, word key) {
    if (o->kind == VECTOR) return key;
    for (word i=0;i<o->len;i++) if (o->key[i]==key) return i;
    return o->len;
}
static void erase(Object *o, word i) {
    if (i >= o->len) panic();
    for (--o->len; i<o->len;i++) {
        o->key[i]=o->key[i+1];
        o->val[i]=o->val[i+1];
    }
}

// Match the cartridge arithmetic domain on both RV64 execution paths.
static word tick(word n) {
    if (n>0x7fffffffUL) panic();
    return n;
}
static word positive_pid(void) {
    word pid=tick(pop());
    if (!pid) panic();
    return pid;
}

static word inactive_child(word handle) {
    word child=handle ^ FIBER;
    if (KIND(handle)!=FIBER || !child || child>children || tasks[child].active) panic();
    return child;
}

static int timed;

void op(word opcode, word arg, word line) {
    (void)line;
    Task *t=task();
    // Explicit scheduler events: globals and collection layout are private
    // to the workload. Binding a PID leaves the same fiber on the stack.
    if (opcode==36 || opcode==37) {
        event(opcode==36 ? ENQUEUE : CANCEL,positive_pid());
        return;
    }
    if (opcode==38) {
        word handle=pop();
        Task *child=&tasks[inactive_child(handle)];
        if (child->closed) panic();
        child->pid=positive_pid();
        push(handle);
        return;
    }
    if (opcode==39) {
        if (current || timed) panic();
        clock_mode();
        timed=1;
        return;
    }
    if (opcode>=40 && opcode<=44) {
        if (!timed) panic();
        if (opcode==40) push(tick(kitchen_now()));
        else if (opcode==41) {
            if (current) panic();
            kitchen_idle(tick(pop()));
        } else if (opcode==42) {
            word y=tick(pop());
            push(tick(pop())<y);
        } else {
            event(opcode==43 ? 6 : 7,positive_pid());
        }
        return;
    }
    if (opcode >= 2 && opcode <= 5) {
        Frame *f=opcode < 4 ? &t->frames[t->fp] : &globals;
        if (arg >= SLOTS) panic();
        word bit=1UL<<arg;
        if (opcode & 1) { f->slot[arg]=pop(); f->valid |= bit; }
        else {
            if (!(f->valid & bit)) panic();
            push(f->slot[arg]);
        }
        return;
    }
    if (opcode==11 || opcode==12) {
        show(pop());
        if (opcode==11) uart(10);
        return;
    }
    if (opcode==KEY) {
        push(key());
        return;
    }
    if (opcode > 30) panic();
    if (opcode==18 || opcode==19) {
        if (used >= OBJECTS) panic();
        word tag=opcode==18 ? VECTOR : TABLE;
        pool[used].kind=tag;
        push(tag | used++);
        return;
    }
    if (opcode==27) {
        word value=pop();
        word dest=resolve(pop());
        if (dest==END || children+1 >= TASKS) panic();
        Task *child=&tasks[++children];
        child->dest=dest;
        child->stack[child->sp++]=value;
        push(FIBER | children);
        return;
    }
    word value=opcode==21 ? pop() : 0;
    word key=(opcode==24 || opcode==26) ? 0 : pop();
    word id=pop();
    Object *o=object(id);
    if (opcode==26) { push(o->len); return; }
    if (opcode>=20 && opcode<=22) {
        word i=find(o,key);
        if (opcode==21 && o->kind==TABLE && i==o->len && i<WIDTH) {
            o->key[o->len++]=key;
        }
        if (i>=o->len) panic();
        if (opcode==20) push(o->val[i]);
        else if (opcode==21) o->val[i]=value;
        else erase(o,i);
        return;
    }
    if (o->kind!=VECTOR) panic();
    if (opcode==23) {
        if (o->len>=WIDTH) panic();
        o->val[o->len++]=key;
    } else if (opcode==24) {
        if (!o->len) panic();
        push(o->val[0]);
        erase(o,0);
    } else if (opcode==25) {
        word i=0;
        while (i<o->len && o->val[i]!=key) ++i;
        erase(o,i);
    } else panic();
}

void call_at(word back) {
    Task *t=task();
    if (++t->fp >= FRAMES) panic();
    t->frames[t->fp].back=back;
    t->frames[t->fp].valid=0;
}
static word leave(word reason) {
    Task *t=task();
    t->active=0;
    t->closed=reason!=YIELD;
    if (t->pid) event(reason,t->pid);
    current=t->parent;
    if (reason==FAULT) text(t->diagnostic);
    push(reason==FAULT ? END : reason==YIELD);
    return pc();
}
word return_to(void) {
    Task *t=task();
    if (t->fp) return t->frames[t->fp--].back;
    return current ? leave(DONE) : END;
}
word resume_at(word next) {
    word child=inactive_child(pop());
    Task *parent=task(), *t=&tasks[child];
    if (t->closed) { push(0); return next; }
    parent->dest=next;
    t->parent=current;
    t->active=1;
    if (t->pid) event(RESUME,t->pid);
    current=child;
    return pc();
}
word yield_at(word next) {
    task()->dest=next;
    return current ? leave(YIELD) : next;
}
word fail_at(word line) {
    if (!current) panic();
    const char *message=string(pop());
    char *p=task()->diagnostic;
    for (const char *s="line "; *s;) *p++=*s++;
    p=decimal(p,line);
    for (const char *s=" (fail): "; *s;) *p++=*s++;
    while (*message) {
        if (p==task()->diagnostic+sizeof task()->diagnostic-1) panic();
        *p++=*message++;
    }
    *p=0;
    return leave(FAULT);
}
