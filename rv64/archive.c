// Boot once. Names live here; the read-only image bytes stay in the initrd.
// A leading NUL cannot begin a raw MEOW recipe. See tools/pack_archive.py.
#include "images.h"

enum { ARCHIVE_BYTES=65536, NAME_BYTES=31 };
static char image_names[MAX_IMAGES][NAME_BYTES+1];
static word named_images;

word image_name(word index) {
    return index<named_images ? (word)image_names[index] : 0;
}

static int name_letter(byte c) {
    return ('a'<=c && c<='z') || ('A'<=c && c<='Z');
}

static int save_name(word index, const byte *p, word n) {
    if (!n || n>NAME_BYTES || !name_letter(p[0])) return 0;
    for (word j=0;j<n;j++) {
        byte c=p[j];
        if (!name_letter(c) && !(c>='0' && c<='9') && c!='-' && c!='_') return 0;
        image_names[index][j]=(char)c;
    }
    image_names[index][n]=0;
    for (word i=0;i<index;i++) {
        word j=0;
        while (j<n && image_names[i][j]==image_names[index][j]) j++;
        if (j==n && !image_names[i][j]) return 0;
    }
    return 1;
}

// Success returns the number of slices; on failure ignore both output arrays.
// The loader checks the contents of each slice separately.
word unpack_images(const byte *begin, const byte *end,
                   const byte **starts, const byte **ends, word capacity) {
    static const byte header[]={0,'M','E','O','W',1};
    named_images=0;
    if (!capacity || !starts || !ends || !begin || (word)end<=(word)begin ||
        (word)end-(word)begin>ARCHIVE_BYTES) return 0;
    if (*begin) {
        save_name(0,(const byte *)"main",4);
        starts[0]=begin;
        ends[0]=end;
        return named_images=1;
    }
    if ((word)(end-begin)<sizeof header+1) return 0;
    for (word i=0;i<sizeof header;i++) if (begin[i]!=header[i]) return 0;
    const byte *p=begin+sizeof header;
    word n=*p++;
    if (!n || n>MAX_IMAGES || n>capacity) return 0;
    for (word i=0;i<n;i++) {
        if (end-p<3) return 0;
        word name=p[0], size=p[1]+256UL*p[2];
        p+=3;
        if (!size || name+size>(word)(end-p) || !save_name(i,p,name)) return 0;
        starts[i]=p+name;
        p=ends[i]=starts[i]+size;
    }
    if (p!=end) return 0;
    return named_images=n;
}
