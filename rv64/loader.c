// Single boot, trusted Julia profile: case-sensitive ASCII MEOW source,
// bounded signed 32-bit integers, UTF-8 C strings, explicit returns. The
// image supplies the scheduler; runtime.c owns storage and continuations.
#include "images.h"
#include "instruction.h"
#include "grammar.h"
extern void initrd(const void *, const byte **, const byte **);
extern _Noreturn void panic(void);
extern void start_image(word dest, word value, const char *name);
extern void push(word), text(const char *), op(word,word,word), call_at(word);
extern word pop(void), return_to(void), resume_at(word), yield_at(word), fail_at(word);
extern word resume_value_at(word), yield_value_at(word), give_at(word);

#define END (~0UL)
enum { MAX_CODE=4096, MAX_TEXT=4096, FUEL=1000000 };
// A PC names its image as well as the instruction. Leave one index after
// each full image so even a saved continuation just past the end cannot
// become an entry into the next image.
enum { STRIDE=MAX_CODE+1 };
#ifdef USER_APPS
#include "protection/app.h"
_Static_assert(MAX_CODE%APP_WORDS==0, "PMP page must contain only code");
#endif
static struct image {
#ifdef USER_APPS
    _Alignas(APP_PAGE)
#endif
    struct instruction code[MAX_CODE];
    char strings[MAX_TEXT];
    word count, used;
} images[MAX_IMAGES];
static word loaded, selected;

word image_count(void) { return loaded; }
word image_entry(word index) { return index<loaded ? index*STRIDE : END; }

// During decode, resolve branch targets in the image being read. At run
// time fiber and sys2 look up labels in the image at the caller's PC.
word resolve(word label) {
    const struct image *im=&images[selected];
    for (word i=0; i<im->count; ++i)
        if (im->code[i].opcode==6 && im->code[i].arg==label)
            return selected*STRIDE+i;
    return END;
}

// What this kitchen can't run is refused before its root starts, in words.
extern void uart(word);
extern const word kitchen_has[NEEDS];
static void say_text(const char *s) { while (*s) uart((byte)*s++); }
static void say_number(word n) { if (n>9) say_number(n/10); uart('0'+n%10); }
static _Noreturn void reject(unsigned line, const char *why) {
    say_text("image "); say_text((const char *)image_name(selected));
    say_text(", line "); say_number(line); say_text(": "); say_text(why); uart('\n');
    panic();
}

// The table in grammar.h says which bytes may come next and what they mean.
// These functions only add up what it reports: words into instructions, and
// pairs of words into text. Limits that belong to this machine are here too.
static word part, high; // words so far in this instruction; first half of a text byte

static void finish(struct image *im) {
    if (!part) return; // a blank line, or the end after a final newline
    part=0;
    struct instruction *ins=&im->code[im->count];
    unsigned k=ins->opcode;
    // Workload sys0..14, 16..21 and 32..46.
    int unsupported=k==46 || (k>52 && (k<IMAGE_COUNT || k>77));
#ifdef USER_SLICES
    if (k==31+240) unsupported=0;
#endif
#ifdef MEOW_DISK
    if (k>=31+224 && k<=31+231) unsupported=0;
#endif
    if (unsupported) reject(ins->line,"this kitchen doesn't have that syscall");
    if (k==1) {
        if (im->used>=MAX_TEXT) reject(ins->line,"more text than an image can hold");
        im->strings[im->used++]=0;
    }
    if (k==6 && resolve(ins->arg)!=END) reject(ins->line,"that label is already here");
    if (k>=2 && k<=5 && ins->arg>=8) reject(ins->line,"slots and globals go from 0 to 7");
    ++im->count;
}

static void nibble(struct image *im, unsigned line, word n) {
    if (im->count>=MAX_CODE) reject(line,"more instructions than an image can hold");
    struct instruction *ins=&im->code[im->count];
    word i=part++;
    if (!i) *ins=(struct instruction){n,line,n==1 ? im->used : 0};
    else if (ins->opcode==1) {
        if (i%2) { high=n; return; }
        if (!(16*high+n)) reject(line,"a NUL in the text");
        if (im->used>=MAX_TEXT-1) reject(line,"more text than an image can hold");
        im->strings[im->used++]=(char)(16*high+n);
    } else if (ins->opcode<10) {
        ins->arg=ins->arg*16+n;
        if (ins->arg>0x7fffffffUL) reject(line,"a number past 2147483647");
    } else if (i==1) ins->opcode=15+n;
    else if (i==2) ins->opcode=31+n;
    else ins->opcode=31+16*(ins->opcode-31)+n;
}

static void decode(const byte *p, const byte *end) {
    struct image *im=&images[selected];
    word at=1, bits=1;
    unsigned line=1;
    part=0;
    for (; p!=end; ++p) {
        word kind=*p<128 ? grammar_digit(grammar_bytes[*p]) : 0;
        const char *cell=&grammar_cells[3*(at*GRAMMAR_KINDS+kind)];
        at=64*grammar_digit(cell[0])+grammar_digit(cell[1]);
        if (!at) reject(line,"not MEOW");
        if (cell[2]=='L') { finish(im); ++line; }
        else if (cell[2]!='-') {
            bits=2*bits+(cell[2]=='1');
            if (bits>=16) { nibble(im,line,bits-16); bits=1; }
        }
    }
    if (grammar_accept[at]!='1') reject(line,"it stops in the middle of an instruction");
    finish(im);
    if (!im->count) reject(line,"nothing to run");
    for (word i=0;i<im->count;++i) {
        if (im->code[i].opcode<7 || im->code[i].opcode>9) continue;
        word target=resolve(im->code[i].arg);
        if (target==END) reject(im->code[i].line,"no such label");
        im->code[i].arg=target;
    }
}

extern _Noreturn void trip(const char *why);
extern word kitchen_catch(void) __attribute__((returns_twice));
extern void begin_instruction(word line, word opcode, word *shared_fuel, word here);
// Shared by the root and ordinary fibers. It limits work between waits, not a
// whole boot. Isolated workers have their own and get nothing back here.
static word fuel=FUEL;
extern word kitchen_waited, kitchen_line, kitchen_op;

extern word integer(word x);

#ifdef USER_SLICES
#include "protection/slices.h"
#endif
#ifdef MEOW_DISK
#include "disk/buffer.h"
#endif

static _Noreturn void refuse(const char *needs, word n, const char *what, word has) {
    say_text("this archive "); say_text(needs); say_number(n); say_text(what);
    say_number(has); uart('\n');
    panic();
}
static void check_needs(void) {
    static const char *const what[NEEDS]={
        " task slots, and this kitchen has ",
        " crash records, and this kitchen has ",
        " send rights in one life, and this kitchen has ",
    };
    if (archive_version>NEWEST_ARCHIVE)
        refuse("is version ",archive_version,", and this kitchen reads up to ",NEWEST_ARCHIVE);
    for (word i=0;i<NEEDS;i++)
        if (archive_needs[i]>kitchen_has[i]) refuse("needs ",archive_needs[i],what[i],kitchen_has[i]);
}

void julia(const void *dtb) {
    const byte *begin=0, *end=0;
    initrd(dtb,&begin,&end);
    if (!begin || (word)end<=(word)begin) { say_text("there is no archive\n"); panic(); }
    if ((word)end-(word)begin>ARCHIVE_BYTES) { say_text("this archive is too big for this kitchen\n"); panic(); }
    const byte *starts[MAX_IMAGES], *ends[MAX_IMAGES];
    loaded=unpack_images(begin,end,starts,ends,MAX_IMAGES);
    check_needs();
    if (!loaded) { say_text("this archive can't be read\n"); panic(); }
    for (selected=0; selected<loaded; ++selected)
        decode(starts[selected],ends[selected]);
    // A contained fault in a child resumes its parent here (see trip()).
    word thrown=kitchen_catch();
    word ip=thrown ? thrown-1 : 0;
    while (ip!=END) {
        selected=ip/STRIDE;
        word offset=ip%STRIDE;
        if (selected>=loaded) panic();
        const struct image *im=&images[selected];
        if (offset>=im->count) {
            // A final yield or call may have let another task or callee
            // run last. Attribute the bad continuation to its own image.
            kitchen_line=im->code[im->count-1].line;
            kitchen_op=im->code[im->count-1].opcode;
            trip("fell off image");
        }
#ifdef USER_APPS
        word why=APP_SERVICE;
        if (selected) {
            // Every sys34 entry and resume, including a cross-page branch.
            word start=selected*STRIDE, lo=offset-offset%APP_WORDS;
            word hi=lo+APP_WORDS;
            if (hi>im->count) hi=im->count;
            kitchen_line=im->code[offset].line;
            kitchen_op=im->code[offset].opcode;
            why=app_dispatch(&ip,im->code+lo,start+lo,start+hi);
            if (ip<start || ip>start+im->count) trip("invalid app pc");
            if (why==APP_BOUNDARY) continue;
            offset=ip-start;
        }
#endif
        const struct instruction *ins=&im->code[offset];
        ++ip;
        begin_instruction(ins->line,ins->opcode,&fuel,ip-1);
#ifdef USER_APPS
        if (why==APP_UNDERFLOW) trip("pop from empty list");
        if (why==APP_OVERFLOW) trip("stack full");
        if (why==APP_INTEGER) trip("integer out of range");
        if (why==APP_UNSET) trip("slot is empty");
        if (why!=APP_SERVICE) trip("invalid app boundary");
#endif
        word a=ins->arg, x, y;
        switch (ins->opcode) {
        case 0: push(a); break;
        case 1: text(im->strings+a); break;
        case 6: break;
        case 7: ip=a; break;
        case 8: if (!integer(pop())) ip=a; break;
        case 9: call_at(ip); ip=a; break;
        case 10: ip=return_to(); break;
        case 13: x=pop(); push(x); push(x); break;
        case 14: (void)pop(); break;
        case 15: case 16: case 17:
            y=integer(pop());
            x=integer(pop());
            if (ins->opcode==17) push(x==y);
            else push(integer(ins->opcode==15 ? x+y : x-y));
            break;
        case 28: ip=resume_at(ip); break;
        case 29: ip=yield_at(ip); break;
        case 51: ip=yield_value_at(ip); break; // sys20
        case 52: ip=resume_value_at(ip); break; // sys21
        case 72: ip=give_at(ip); break; // sys41
        case 30: ip=fail_at(ins->line); break;
        case IMAGE_COUNT: push(image_count()); break;
        case IMAGE_NAME:
            x=integer(pop());
            if (x>=image_count()) push(0);
            else text((const char *)image_name(x));
            break;
        // MEOW cannot test a word's type, so the integer on top says what
        // is under it: 0 no file, -1 no grant, 1 with the grant text below.
        case IMAGE_GRANT:
            x=image_grant(integer(pop()));
            if (x==NO_GRANT) push(-1UL);
            else if (!x) push(0);
            else { text((const char *)x); push(1); }
            break;
#ifdef USER_SLICES
        case 31+240:
            require_root();
            slice(integer(pop()));
            break;
#endif
#ifdef MEOW_DISK
        case 31+224: case 31+225: case 31+226:
        case 31+227: case 31+228: case 31+229:
        case 31+230: case 31+231:
            require_root();
            disk_op(ins->opcode-31);
            break;
#endif
        case IMAGE_START:
            y=integer(pop());
            x=integer(pop());
            if (x && x<image_count()) start_image(image_entry(x),y,(const char *)image_name(x));
            else start_image(END,y,0);
            break;
        default:
            op(ins->opcode,a,ins->line);
            if (kitchen_waited) {
                kitchen_waited=0;
                fuel=FUEL;
#if MEOW_TEST_TURNS
                extern word test_turns;
                test_turns=0;
#endif
            }
            break;
        }
    }
}
