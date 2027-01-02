#ifndef KITCHEN_IMAGES_H
#define KITCHEN_IMAGES_H

typedef unsigned long word;
typedef unsigned char byte;
enum { MAX_IMAGES=8, ARCHIVE_BYTES=262144 };
enum { IMAGE_COUNT=63, IMAGE_NAME=64, IMAGE_START=65 }; // sys32, sys33, sys34
enum { IMAGE_GRANT=73 }; // sys42
enum { NO_GRANT=1 }; // image_grant: a file consumer without a grant

// What an archive says it needs, and what this kitchen has (loader.c), in this order.
enum { NEED_TASKS, NEED_FONDS, NEED_GRANTS, NEEDS };
enum { NEWEST_ARCHIVE=3 };
extern byte archive_version, archive_needs[NEEDS];

// The raw cartridge is one slice. A bundle lists its root first.
word unpack_images(const byte *begin, const byte *end,
                   const byte **starts, const byte **ends, word capacity);

word image_name(word index);
// 0: takes no file; NO_GRANT: takes a file, none granted; else the 11-byte grant.
word image_grant(word index);
word image_count(void);
word image_entry(word index); // absolute instruction index, or ~0UL if absent

#endif
