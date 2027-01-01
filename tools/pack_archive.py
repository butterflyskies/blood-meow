"""Pack a root recipe first, then named MEOW cartridges in argument order.

Format: NUL, MEOW, version byte 1, count byte, then for each entry a one-byte
name length, two-byte little-endian payload length, ASCII name and raw bytes.
No padding, terminators or trailing data. The loader checks the MEOW itself.
"""
import argparse
from pathlib import Path
import re

LIMIT = 65536


def pack(entries):
    if not 1 <= len(entries) <= 8:
        raise ValueError("expected 1 to 8 images")
    archive = bytearray(b"\0MEOW\x01")
    archive.append(len(entries))
    names = set()
    for entry in entries:
        name, _, path = entry.partition("=")
        if not path or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,30}", name):
            raise ValueError(f"expected NAME=FILE with a short ASCII name: {entry}")
        if name in names:
            raise ValueError(f"duplicate image name: {name}")
        names.add(name)
        with Path(path).open("rb") as source:
            payload = source.read(LIMIT)
        if not payload:
            raise ValueError(f"empty image: {path}")
        if len(archive) + 3 + len(name) + len(payload) > LIMIT:
            raise ValueError("archive exceeds 65536 bytes")
        archive.append(len(name))
        archive.extend(len(payload).to_bytes(2, "little"))
        archive.extend(name.encode("ascii"))
        archive.extend(payload)
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("entries", metavar="NAME=FILE", nargs="+")
    args = parser.parse_args()
    try:
        args.output.write_bytes(pack(args.entries))
    except (OSError, ValueError) as error:
        parser.error(str(error))
