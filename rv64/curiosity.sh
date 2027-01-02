#!/bin/sh
# Build Curiosity's three images from the repository root: OUT/curiosity.meow, the
# root from ROOT.masm with the admit table from MEOW/curiosity-split.toml (root
# asks admit.room only about jobs, and admit.limits and admit.role_NAME only about
# the shell, the keeper, cats, jobs and apps in front, so the table holds no more),
# OUT/shell.meow and OUT/keeper.meow. Pack them first, second and third, then the programs:
#   python3 tools/pack_archive.py boot curiosity=OUT/curiosity.meow shell=OUT/shell.meow keeper=OUT/keeper.meow hello=...
# Each ALLOW is a program name admitted as a job and in front as well as the
# manifest's, for tests that bring programs of their own; foreground:NAME admits
# it in front only, job:NAME as a job only, and keys:NAME in front with the
# keyboard. Each name costs
# root instructions.
# usage: sh rv64/curiosity.sh MEOW ROOT.masm OUT [ALLOW...]
# MANIFEST names another manifest than MEOW/curiosity-split.toml, for tests.
# MEOW_DISK=1 builds for the opt-in disk kitchen: it turns on root's #disk lines
# (a file app's lookup, MEOW/lib/files.masm) and adds OUT/files.meow, the file
# server (MEOW/files/files.masm). Pack it fourth, after the keeper. Only that
# kitchen decodes the disk calls, so the stock build leaves them out.
set -eu
meow=$1 root=$2 out=$3
manifest=${MANIFEST:-MEOW/curiosity-split.toml}
# As in kitchen.sh, only MEOW_DISK=1 means the disk kitchen: MEOW_DISK=0 builds the stock root.
disk=
if [ "${MEOW_DISK:-0}" = 1 ]; then disk=1; fi
shift 3
mkdir -p "$out/root"
if [ -n "$disk" ]; then
    sed -e 's/^#disk //' "$root" > "$out/root/curiosity.masm"
else
    cp "$root" "$out/root/curiosity.masm"
fi
python3 -c '
import sys
sys.path.insert(0, "tools")
from manifest import admit, check, limits, load, rights
m = load(sys.argv[1])
# This root wakes three cats by name, mochi, tofu and miso, and keeps a place for each.
cats = m["role"].get("cat", {}).get("count", 0)
if cats < 3: sys.exit(f"{sys.argv[1]}: role cat has a count of {cats}, and Curiosity has three cats")
# Root keeps as many crash reports as the manifest says, beside a record for each live child.
if bad := check(m, limits())[0]: sys.exit(f"{sys.argv[1]}: " + "; ".join(bad))
# She keeps them in one vector, and a vector holds at most WIDTH.
if not 1 <= m["keep_reports"] <= limits()["WIDTH"]:
    sys.exit(f"{sys.argv[1]}: keep_reports is {m['"'"'keep_reports'"'"']}, and root keeps 1 to {limits()['"'"'WIDTH'"'"']} crash reports")
# And she posts to all three cats herself, whatever the keeper does.
if rights(m).get("root", {}).get("cat", 0) < 3: sys.exit(f"{sys.argv[1]}: root has no send right for each cat, and she posts their notes")
# sys.argv[2] is MEOW_DISK, and the names to allow follow it.
for name in sys.argv[3:]:
    roles, _, name = name.rpartition(":")
    for role in ["foreground"] if roles == "keys" else [roles] if roles else ["job", "foreground"]:
        if name not in m["role"][role]["images"]: m["role"][role]["images"].append(name)
    if roles == "keys": m["role"]["foreground"]["console_input"].append(name)
asks = ["shell", "keeper", "cat", "job", "foreground"] + (["files"] if sys.argv[2] else [])
print(admit(m, "curiosity-split.toml", room=["job"], asks=asks), end="")' "$manifest" "$disk" "$@" > "$out/root/admit.masm"
"$meow" -a "$out/root/curiosity.masm" MEOW/lib > "$out/curiosity.meow"
"$meow" -a MEOW/shell.masm > "$out/shell.meow"
"$meow" -a MEOW/keeper.masm > "$out/keeper.meow"
images="curiosity shell keeper"
if [ -n "$disk" ]; then
    "$meow" -a MEOW/files/files.masm MEOW/lib > "$out/files.meow"
    images="$images files"
fi
# The loader refuses an image past its limits only at boot (#121), so say it here, at build time.
for image in $images; do
    "$meow" -d "$out/$image.meow" | python3 -c '
import sys
sys.path.insert(0, "tools")
from manifest import image_limits, image_size
code, text = image_size(sys.stdin.read())
most = image_limits()
if code > most["MAX_CODE"] or text > most["MAX_TEXT"]:
    sys.exit(f"{sys.argv[1]}: {code} / {most['"'"'MAX_CODE'"'"']} instructions, {text} / {most['"'"'MAX_TEXT'"'"']} text bytes")' "$image"
done
