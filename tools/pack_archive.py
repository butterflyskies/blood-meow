"""Pack a root recipe first, then named MEOW cartridges in argument order.

Version 1: NUL, MEOW, version byte 1, count byte, then for each entry a
one-byte name length, two-byte little-endian payload length, ASCII name and
raw bytes.

Version 2, written only when some entry is a file app: as version 1, but
each entry has a grant length byte after the payload length and its grant
after the name. Grant length 0: the entry takes no file. 11: a file app
granted that padded 8.3 short name. 255: a file app with no grant (no bytes
follow).

Version 3, written with --needs MANIFEST: as version 2, with three bytes after
the count byte: the task slots, the crash records and the send rights in one
life that the system in MANIFEST uses at its fullest. A kitchen with fewer
refuses the archive and says which. A kitchen from before version 3 refuses it
without saying why.

No padding, terminators or trailing data. The loader checks the
MEOW itself.
"""
import argparse
from pathlib import Path
import re

from manifest import archive_bytes, load, needs, shape

LIMIT = archive_bytes()    # rv64/images.h, beside this file: whichever checkout the packer is in
IMAGE_LIMIT = 65535    # its length is two bytes
NO_GRANT = 255


def short_name(text):
    """FILE.EXT to the 11-byte padded, uppercase 8.3 form."""
    base, dot, ext = text.upper().partition(".")
    if not re.fullmatch(r"[A-Z0-9]{1,8}", base) or not re.fullmatch(r"[A-Z0-9]{0,3}", ext) or (dot and not ext):
        raise ValueError(f"expected an 8.3 name of letters and digits: {text}")
    return (base.ljust(8) + ext.ljust(3)).encode("ascii")


def pack(entries, grants=(), file_apps=(), manifest=None):
    """manifest is a loaded system manifest, for an archive that says what it needs."""
    if not 1 <= len(entries) <= 8:
        raise ValueError("expected 1 to 8 images")
    files = {}
    for name in file_apps:
        files[name] = None
    for grant in grants:
        name, _, path = grant.partition("=")
        if not path:
            raise ValueError(f"expected NAME=FILE.EXT: {grant}")
        if files.get(name):
            raise ValueError(f"two grants for {name}")
        files[name] = short_name(path)
    version = 3 if manifest is not None else 2 if files else 1
    archive = bytearray(b"\0MEOW")
    archive.append(version)
    archive.append(len(entries))
    if manifest is not None:
        if bad := shape(manifest):
            raise ValueError("; ".join(bad))
        for name, n in needs(manifest).items():
            if n > 255:
                raise ValueError(f"{name}: needs {n}, and an archive can ask for 255")
            archive.append(n)
    names = set()
    for entry in entries:
        name, _, path = entry.partition("=")
        if not path or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,30}", name):
            raise ValueError(f"expected NAME=FILE with a short ASCII name: {entry}")
        if name in names:
            raise ValueError(f"duplicate image name: {name}")
        names.add(name)
        with Path(path).open("rb") as source:
            payload = source.read(IMAGE_LIMIT + 1)
        if not payload:
            raise ValueError(f"empty image: {path}")
        if len(payload) > IMAGE_LIMIT:
            raise ValueError(f"{name}: an image can be {IMAGE_LIMIT} bytes, and {path} is longer")
        grant = files.get(name, b"")
        length = NO_GRANT if name in files and grant is None else len(grant or b"")
        head = [len(name), *len(payload).to_bytes(2, "little")]
        if version >= 2:
            head.append(length)
        archive.extend(head)
        archive.extend(name.encode("ascii"))
        archive.extend(grant or b"")
        archive.extend(payload)
        if len(archive) > LIMIT:
            raise ValueError(f"archive exceeds {LIMIT} bytes")
    unknown = set(files) - names
    if unknown:
        raise ValueError(f"no such image: {', '.join(sorted(unknown))}")
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("entries", metavar="NAME=FILE", nargs="+")
    parser.add_argument("--grant", metavar="NAME=FILE.EXT", action="append", default=[],
                        help="make NAME a file app granted FILE.EXT on the disk")
    parser.add_argument("--file-app", metavar="NAME", action="append", default=[],
                        help="make NAME a file app; without --grant it gets no file")
    parser.add_argument("--needs", metavar="MANIFEST.toml", type=Path,
                        help="say what this system needs, so a smaller kitchen can refuse it in words")
    args = parser.parse_args()
    try:
        args.output.write_bytes(pack(args.entries, args.grant, args.file_app, args.needs and load(args.needs)))
    except (OSError, ValueError) as error:
        parser.error(str(error))
