// Single boot, trusted Julia profile: case-sensitive ASCII MEOW source,
// bounded signed 32-bit integers, UTF-8 C strings, explicit returns. The
// image supplies the scheduler; runtime.c owns storage and continuations.
#include "images.h"
#include "instruction.h"
extern void initrd(const void *, const byte **, const byte **);
extern _Noreturn void panic(void);
extern void start_image(word dest, word value, const char *name);
extern void push(word), text(const char *), op(word,word,word), call_at(word);
extern word pop(void), return_to(void), resume_at(word), yield_at(word), fail_at(word);
extern word resume_value_at(word), yield_value_at(word), give_at(word);

#define END (~0UL)
enum { MAX_SOURCE=65536, MAX_CODE=2048, MAX_TEXT=4096, FUEL=1000000 };
// A PC names its image as well as the instruction. Leave one index after
// each full image so even a saved continuation just past the end cannot
// become an entry into the next image.
enum { STRIDE=MAX_CODE+1 };
static struct image {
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

static int space(byte c) { return c==' ' || c=='\t' || c=='\v' || c=='\f'; }
static void skip(const byte **p, const byte *end) {
    while (*p!=end && space(**p)) ++*p;
}
static unsigned digit(const byte **p, const byte *end) {
    if (end-*p < 4) panic();
    unsigned d=0;
    for (unsigned i=0; i<4; ++i) {
        byte c=*(*p)++;
        if (c!="meow"[i] && c!="MEOW"[i]) panic();
        d=d*2+(c=="MEOW"[i]);
    }
    if (*p!=end && !space(**p)) panic();
    skip(p,end);
    return d;
}

static word literal(struct image *im, const byte *p, const byte *end) {
    word start=im->used;
    unsigned continuation=0, lo=0x80, hi=0xbf;
    while (p!=end) {
        unsigned c=digit(&p,end);
        c=c*16+digit(&p,end);
        if (!c || im->used>=MAX_TEXT-1) panic();
        if (continuation) {
            if (c<lo || c>hi) panic();
            --continuation;
            lo=0x80; hi=0xbf;
        } else if (c>=0x80) {
            if (c<0xc2 || c>0xf4) panic();
            continuation=c<0xe0 ? 1 : c<0xf0 ? 2 : 3;
            if (c==0xe0) lo=0xa0;
            if (c==0xed) hi=0x9f;
            if (c==0xf0) lo=0x90;
            if (c==0xf4) hi=0x8f;
        }
        im->strings[im->used++]=(char)c;
    }
    if (continuation || im->used>=MAX_TEXT) panic();
    im->strings[im->used++]=0;
    return start;
}

static void decode(const byte *p, const byte *end) {
    struct image *im=&images[selected];
    for (unsigned n=1; p!=end; ++n) {
        const byte *line=p;
        while (p!=end && *p!='\r' && *p!='\n') ++p;
        const byte *stop=p;
        if (p!=end && *p++=='\r' && p!=end && *p=='\n') ++p;
        skip(&line,stop);
        if (line==stop) continue;
        if (im->count>=MAX_CODE) panic();
        unsigned k=digit(&line,stop);
        if (k==15) k+=digit(&line,stop);
        if (k==30 && line!=stop) {
            unsigned n=digit(&line,stop);
            if (line!=stop) { // sys16 ... sys255: a second nibble, high first
                if (!n) panic();
                n=16*n+digit(&line,stop);
            }
            k=31+n;
            // Workload sys0..14, 16..21 and 32..41.
            int unsupported=k==46 || (k>52 && (k<IMAGE_COUNT || k>72));
#ifdef USER_SLICES
            if (n==240) unsupported=0;
#endif
#ifdef MEOW_DISK
            if (n>=224 && n<=231) unsupported=0;
#endif
            if (unsupported) panic();
        }
        word a=0;
        if (k==1) a=literal(im,line,stop);
        else if (k<10) {
            if (line==stop) panic();
            while (line!=stop) {
                a=a*16+digit(&line,stop);
                if (a>0x7fffffffUL) panic();
            }
            if (k==6 && resolve(a)!=END) panic();
            if (k>=2 && k<=5 && a>=8) panic();
        } else if (line!=stop) panic();
        im->code[im->count++]=(struct instruction){k,n,a};
    }
    if (!im->count) panic();
    for (word i=0;i<im->count;++i) {
        if (im->code[i].opcode<7 || im->code[i].opcode>9) continue;
        word target=resolve(im->code[i].arg);
        if (target==END) panic();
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

void julia(const void *dtb) {
    const byte *begin=0, *end=0;
    initrd(dtb,&begin,&end);
    if (!begin || (word)end<=(word)begin || (word)end-(word)begin>MAX_SOURCE) panic();
    const byte *starts[MAX_IMAGES], *ends[MAX_IMAGES];
    loaded=unpack_images(begin,end,starts,ends,MAX_IMAGES);
    if (!loaded || loaded>MAX_IMAGES) panic();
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
        const struct instruction *ins=&im->code[offset];
        ++ip;
        begin_instruction(ins->line,ins->opcode,&fuel,ip-1);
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
            if (kitchen_waited) { kitchen_waited=0; fuel=FUEL; }
            break;
        }
    }
}
