#!/bin/sh
# Build Curiosity's two images from the repository root: OUT/curiosity.meow, the
# root from ROOT.masm with the admit table from MEOW/curiosity-split.toml (root
# asks admit.room only about jobs, and admit.limits and admit.role_NAME only about
# the shell, cats, jobs and apps in front, so the table holds no more), and
# OUT/shell.meow. Pack them first and second, then the programs:
#   python3 tools/pack_archive.py boot curiosity=OUT/curiosity.meow shell=OUT/shell.meow hello=...
# Each ALLOW is a program name admitted as a job and in front as well as the
# manifest's, for tests that bring programs of their own; foreground:NAME admits
# it in front only, job:NAME as a job only, and keys:NAME in front with the
# keyboard. Each name costs
# root instructions.
# usage: sh rv64/curiosity.sh MEOW ROOT.masm OUT [ALLOW...]
# MANIFEST names another manifest than MEOW/curiosity-split.toml, for tests.
set -eu
meow=$1 root=$2 out=$3
manifest=${MANIFEST:-MEOW/curiosity-split.toml}
shift 3
mkdir -p "$out/root"
cp "$root" "$out/root/curiosity.masm"
python3 -c '
import sys
sys.path.insert(0, "tools")
from manifest import admit, load, needs
m = load(sys.argv[1])
# This root wakes three cats by name, mochi, tofu and miso, and keeps a place for each.
cats = m["role"].get("cat", {}).get("count", 0)
if cats < 3: sys.exit(f"{sys.argv[1]}: role cat has a count of {cats}, and Curiosity has three cats")
# She also keeps eight crash reports, and the archive asks for room for as many as the manifest says.
if m["keep_reports"] != 8: sys.exit(f"{sys.argv[1]}: keep_reports is {m['"'"'keep_reports'"'"']}, and Curiosity keeps 8")
# And she posts to all three cats, whatever the manifest says.
if needs(m)["GRANTS"] < 3: sys.exit(f"{sys.argv[1]}: nobody has more than {needs(m)['"'"'GRANTS'"'"']} send rights, and root needs 3 for the cats")
for name in sys.argv[2:]:
    roles, _, name = name.rpartition(":")
    for role in ["foreground"] if roles == "keys" else [roles] if roles else ["job", "foreground"]:
        if name not in m["role"][role]["images"]: m["role"][role]["images"].append(name)
    if roles == "keys": m["role"]["foreground"]["console_input"].append(name)
print(admit(m, "curiosity-split.toml", room=["job"], asks=["shell", "cat", "job", "foreground"]), end="")' "$manifest" "$@" > "$out/root/admit.masm"
"$meow" -a "$out/root/curiosity.masm" MEOW/lib > "$out/curiosity.meow"
"$meow" -a MEOW/shell.masm > "$out/shell.meow"
# The loader refuses an image past its limits only at boot (#121), so say it here, at build time.
for image in curiosity shell; do
    "$meow" -d "$out/$image.meow" | python3 -c '
import sys
sys.path.insert(0, "tools")
from manifest import image_limits, image_size
code, text = image_size(sys.stdin.read())
most = image_limits()
if code > most["MAX_CODE"] or text > most["MAX_TEXT"]:
    sys.exit(f"{sys.argv[1]}: {code} / {most['"'"'MAX_CODE'"'"']} instructions, {text} / {most['"'"'MAX_TEXT'"'"']} text bytes")' "$image"
done
