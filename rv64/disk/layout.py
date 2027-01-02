"""Place one file anywhere in scenic_fixture's FAT16 volume."""
from struct import pack_into


def layout(template, slot, chain, payload):
    # Reuse scenic_fixture's geometry, volume label and short-name entry.
    # Start with empty tables so none of its original links survive.
    image = bytearray(len(template))
    image[:512] = template[:512]
    root = 129 * 512
    image[root:root+32] = template[root:root+32]
    offset = root + slot * 32
    for deleted in range(root+32, offset, 32):
        image[deleted] = 0xe5
    image[offset:offset+32] = template[root+32:root+64]
    pack_into("<HI", image, offset+26, chain[0], len(payload))
    for fat in (512, 65 * 512):
        image[fat:fat+4] = template[512:516]
        for cluster, link in zip(chain, chain[1:] + [0xffff]):
            pack_into("<H", image, fat + 2*cluster, link)
    for i, cluster in enumerate(chain):
        offset = (161 + cluster - 2) * 512
        # Non-text slack must not affect validation or show up in output.
        image[offset:offset+512] = payload[i*512:(i+1)*512].ljust(512, b"\xff")
    return image
