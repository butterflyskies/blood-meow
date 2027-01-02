// Host-only framing checks. No board, decoder or guest state required.
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "archive.c"

static const byte *starts[MAX_IMAGES], *ends[MAX_IMAGES];

static word unpack(const byte *p, word n) {
    return unpack_images(p,p+n,starts,ends,MAX_IMAGES);
}

int main(void) {
    const byte raw[]="MeOw\n";
    assert(unpack(raw,sizeof raw-1)==1);
    assert(!strcmp((const char *)image_name(0),"main") && !image_name(1));
    assert(starts[0]==raw && ends[0]==raw+sizeof raw-1);
    assert(!unpack_images(raw,raw+1,starts,ends,0));
    assert(!unpack_images(raw+1,raw,starts,ends,1));

    byte pair[]={
        0,'M','E','O','W',1,2,
        1,1,0,'a','x',
        3,2,0,'a','_','2','y','z',0
    };
    word n=sizeof pair-1;
    assert(unpack(pair,n)==2);
    assert(!strcmp((const char *)image_name(0),"a"));
    assert(!strcmp((const char *)image_name(1),"a_2") && !image_name(2));
    assert(starts[0]==pair+11 && ends[0]==pair+12);
    assert(starts[1]==pair+18 && ends[1]==pair+n);
    assert(!unpack_images(pair,pair+n,starts,ends,1));
    assert(!unpack(pair,n+1)); // trailing byte
    for (word i=0;i<n;i++) {
        assert(!unpack(pair,i));
        assert(!image_name(0)); // no partial or stale directory
    }
    const byte bad[][2]={
        {1,'m'},{5,0},{5,4},{6,0},{6,9}, // magic, version, count
        {7,0},{8,0},{9,255},        // missing name, empty image, too long
        {10,'9'},{16,0},{16,'/'},{16,255}
    };
    for (word i=0;i<sizeof bad/sizeof bad[0];i++) {
        byte *at=pair+bad[i][0], saved=*at;
        *at=bad[i][1];
        assert(!unpack(pair,n));
        *at=saved;
    }
    // v1 has no file apps.
    assert(unpack(pair,n)==2 && !image_grant(0) && !image_grant(1));

    // v2: no file, a granted file, a file app without a grant.
    byte v2[]={
        0,'M','E','O','W',2,3,
        1,1,0,0,'a','x',
        1,1,0,11,'b','2','0','2','6',' ',' ',' ',' ','T','X','T','y',
        1,1,0,255,'c','z',0
    };
    word m=sizeof v2-1;
    assert(unpack(v2,m)==3);
    assert(!image_grant(0) && image_grant(2)==NO_GRANT && !image_grant(3));
    assert(!strcmp((const char *)image_grant(1),"2026    TXT"));
    assert(*starts[1]=='y' && *starts[2]=='z' && ends[2]==v2+m);
    const byte worse[][2]={
        {10,1},{10,12},{10,254},  // grant lengths other than 0, 11, 255
        {18,' '},{19,'a'},{21,'.'}, // leading space, lowercase, punctuation
    };
    for (word i=0;i<sizeof worse/sizeof worse[0];i++) {
        byte *at=v2+worse[i][0], saved=*at;
        *at=worse[i][1];
        assert(!unpack(v2,m));
        assert(!image_grant(1)); // no stale grant either
        *at=saved;
    }
    for (word i=0;i<m;i++) assert(!unpack(v2,i));
    assert(unpack(v2,m)==3 && unpack(pair,n)==2 && !image_grant(1));

    // v3: v2 with what the system needs. Only an archive that says so has any.
    byte v3[sizeof v2+NEEDS];
    memcpy(v3,v2,7); v3[5]=3;
    memcpy(v3+7,(byte[]){12,0,255},NEEDS);
    memcpy(v3+7+NEEDS,v2+7,sizeof v2-7);
    assert(unpack(v3,m+NEEDS)==3 && archive_version==3);
    assert(archive_needs[NEED_TASKS]==12 && !archive_needs[NEED_FONDS] && archive_needs[NEED_GRANTS]==255);
    assert(!strcmp((const char *)image_grant(1),"2026    TXT") && *starts[2]=='z');
    for (word i=0;i<m+NEEDS;i++) assert(!unpack(v3,i));
    v3[5]=4;
    assert(!unpack(v3,m+NEEDS) && archive_version==4); // newer: refused, and the loader can say so
    assert(unpack(v2,m)==3 && archive_version==2 && !archive_needs[NEED_TASKS]);
    assert(unpack(raw,sizeof raw-1)==1 && !archive_version);

    byte eight[]={0,'M','E','O','W',1,8,
        1,1,0,'A',1, 1,1,0,'a',2, 1,1,0,'b',3, 1,1,0,'c',4,
        1,1,0,'d',5, 1,1,0,'e',6, 1,1,0,'f',7, 1,1,0,'g',8};
    assert(unpack(eight,sizeof eight)==8 && *starts[7]==8);
    eight[sizeof eight-2]='A';
    assert(!unpack(eight,sizeof eight)); // last duplicates first

    // A full archive: three images as long as two bytes can say, and a fourth with the rest.
    static byte full[ARCHIVE_BYTES+1]={0,'M','E','O','W',1,4};
    byte *last=full+7;
    for (byte c='a';c<'d';c++) {
        memcpy(last,(byte[]){1,0xff,0xff,c,'x'},5);
        last+=4+65535;
    }
    word left=(word)(full+ARCHIVE_BYTES-last)-3-31;
    last[0]=31; last[1]=(byte)left; last[2]=(byte)(left>>8);
    memset(last+3,'x',32);
    assert(unpack(full,ARCHIVE_BYTES)==4 && ends[3]==full+ARCHIVE_BYTES);
    assert(ends[0]-starts[0]==65535 && strlen((const char *)image_name(3))==31);
    last[1]++;
    assert(!unpack(full,ARCHIVE_BYTES+1)); // consistent, and one byte too many
    last[0]=32; last[1]-=2;
    assert(!unpack(full,ARCHIVE_BYTES)); // name too long
    puts("PASS boot archive: raw, slices, names, framing and limits; v2 file grants");
}
