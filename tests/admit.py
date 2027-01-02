"""Ask manifest.py --admit's library every question a child could make root ask, and some it couldn't.

usage: admit.py MEOW HOST_KITCHEN
"""
import os, re, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, "..")
sys.path.insert(0, os.path.join(root, "tools"))
from manifest import admit, keys, load, may
from pack_archive import pack
meow, kitchen = map(os.path.abspath, sys.argv[1:])
split = load(os.path.join(root, "MEOW", "curiosity-split.toml"))
# Names that share a start or a length with an allowed one.
images = ["hello", "hell", "hello2", "Hello", "jello", "memories", "alleycat"]
LOW, HIGH = -1, 9    # every role and image is inside this, with strangers on both sides

def loop(slot, name, body):
    return ["num 0", f"store {slot}", f"label {name}", f"load {slot}", f"num {HIGH-LOW}", "eq", f"unless {name}_go", f"jump {name}_end",
            f"label {name}_go", *body, f"load {slot}", "num 1", "add", f"store {slot}", f"jump {name}", f"label {name}_end"]
def value(slot): return [f"load {slot}", f"num {-LOW}", "sub"]
ask = ['adopt "admit"', *loop(0, "asker", loop(1, "role", loop(2, "image", [*value(0), *value(1), *value(2), "call admit.may", "show"]))),
       *loop(0, "count", [*value(0), "call admit.room", "say"]), *loop(0, "limits", [*value(0), "call admit.limits", "say", "say"]),
       *loop(0, "keys", loop(1, "image_keys", [*value(0), *value(1), "call admit.keys", "show"])), "ret"]

def answers(m, images=images, ask=ask):
    with tempfile.TemporaryDirectory() as work:
        at = lambda name: os.path.join(work, name)
        def assemble(name, text):
            open(at(name+".masm"), "w").write(text)
            return subprocess.run([meow, "-a", at(name+".masm"), work], check=True, capture_output=True).stdout
        open(at("admit.masm"), "w").write(admit(m))
        open(at("root.meow"), "wb").write(assemble("root", "\n".join(ask)+"\n"))
        open(at("app.meow"), "wb").write(assemble("app", "ret\n"))
        open(at("boot"), "wb").write(pack([f"root={at('root.meow')}", *(f"{name}={at('app.meow')}" for name in images)]))
        open(at("keys"), "wb").close()
        return subprocess.run([kitchen, at("boot"), at("keys")], check=True, capture_output=True, timeout=20).stdout.decode()

def expected(m, images=images):
    roles, span = ["root", *(name for name in m["role"] if name != "root")], range(LOW, HIGH)
    role = lambda n: roles[n] if 0 <= n < len(roles) else None
    image = lambda n: ["root", *images][n] if 0 <= n <= len(images) else None
    yes = [may(m, role(a), role(r), image(i)) for a in span for r in span for i in span]
    return sum(yes), "".join(str(int(y)) for y in yes)+"".join(f"{m['role'][role(n)]['count'] if role(n) else 0}\n" for n in span)+"".join(limits(m, role(n)) for n in span)+"".join(str(int(keys(m, role(r), image(i)))) for r in span for i in span)

def limits(m, role):    # the last one pushed is said first
    if role in (None, "root"): return "-1\n-1\n"
    quantum, life = (m["role"][role][key] for key in ("quantum", "lifetime"))
    return f"{0 if life == 'unlimited' else life}\n{quantum}\n"

allowed, want = expected(split)
assert allowed == 4, allowed    # a job hello, and a foreground hello, memories and alleycat, all for the shell (no nap here)
assert answers(split) == want
# limit itself takes what the table says for every role, and turns down a stranger's.
kinds = {"brief": (0, 1), "sliced": (50, 4096), "clock": (50, "unlimited"), "longest": (2**31-1, 2**31-1)}
mixed = {"keep_reports": 1, "role": {"root": {"count": 1}, **{name: dict(count=1, quantum=q, lifetime=life) for name, (q, life) in kinds.items()}}}
each = ['adopt "admit"', *loop(0, "role", ["num 1", "num 0", "launch", "dup", *value(0), "call admit.limits", "limit", "say", "kill", "drop"]), "ret"]
assert answers(mixed) == expected(mixed)[1]
assert answers(mixed, ask=each) == "".join(f"{int(1 <= n <= len(kinds))}\n" for n in range(LOW, HIGH))
assert answers(load(os.path.join(root, "MEOW", "curiosity.toml"))) == expected(load(os.path.join(root, "MEOW", "curiosity.toml")))[1]
# Everybody may launch everybody as anything: seven images are all the archive holds, and the program still fits.
images = [f"app{n}" for n in range(7)]
everybody = {name: dict(count=1, lifetime=4096, quantum=0, images=images) for name in "abcdef"}
for role in everybody.values(): role["launches"] = list(everybody)
crowd = {"keep_reports": 8, "role": {"root": {"count": 1}, **everybody}}
allowed, want = expected(crowd, images)
assert allowed == 6*6*7 and answers(crowd, images) == want
# Root asks each role's number by name, so the numbers follow the manifest's order, whatever it is.
def numbered(m):
    names = ["root", *(name for name in m["role"] if name != "root")]
    # Only names that are already labels get one, as themselves: two role names can't meet in one.
    asked = [(n, name) for n, name in enumerate(names) if re.fullmatch(r"[a-z_][a-z0-9_]*", name)]
    ask = ['adopt "admit"', *(f"call admit.role_{name}\nsay" for _, name in asked), "ret"]
    return answers(m, ask=ask) == "".join(f"{n}\n" for n, _ in asked)
swapped = dict(split, role=dict(reversed(list(split["role"].items()))))
def renamed(new): return dict(split, role={(new if name == "keeper" else name): role for name, role in split["role"].items()})
assert numbered(split) and numbered(swapped) and numbered(renamed("cat-keeper")) and numbered(renamed("NiceCat"))
# The runtime's capacities, as rv64/runtime.c has them today.
from manifest import limits as runtime
room = runtime()
assert answers(split, ask=['adopt "admit"', "call admit.tasks", "say", "call admit.fonds", "say", "ret"]) == f"{room['TASKS']}\n{room['FONDS']}\n"
# Names that a lossy mapping would make one, side by side in one manifest.
pairs = dict(split, role={**split["role"], **{name: dict(count=1, lifetime=4096, quantum=0)
                                             for name in ("cat-keeper", "cat_keeper", "NiceCat", "nicecat")}})
assert numbered(pairs) and admit(pairs).count("label admit.role_cat_keeper\n") == 1 and "admit.role_nicecat\n" in admit(pairs)
# The manifest's own name can't add a line.
assert admit(split, "two\nlines").count("\n") == admit(split).count("\n")
print("PASS admit: root's table agrees with the manifest on every asker, role and image")
