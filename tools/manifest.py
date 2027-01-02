"""Check a system manifest against the runtime it has to boot on.

usage: manifest.py MANIFEST.toml [RUNTIME.c]
       manifest.py --admit MANIFEST.toml > admit.masm

Prints every reason the system can't keep its promises, or what it uses at its fullest.
The limits are read from runtime.c, so raising one there is all it takes.

--admit writes the library root asks before she launches anything for somebody else.
"""
import os, re, sys, tomllib
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,30}")    # of an image, as tools/pack_archive.py has it, or of a role
RUNTIME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rv64", "runtime.c")
LOADER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rv64", "loader.c")
IMAGES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rv64", "images.h")

def limits(path=RUNTIME):
    source = open(path).read()
    found = {name: int(re.search(rf"\b{name}=(\d+)", source)[1])
             for name in ("TASKS", "FONDS", "GRANTS", "WORKER_FUEL", "WIDTH")}
    # Without sys43 every life gets WORKER_FUEL and the one global quantum.
    found["PER_LIFE"] = bool(re.search(r"\bLIMIT=\d+", source))
    return found

def image_limits(path=LOADER):
    """How much one image may hold, as the loader says: instructions, and text bytes with their ends."""
    source = open(path).read()
    return {name: int(re.search(rf"\b{name}=(\d+)", source)[1]) for name in ("MAX_CODE", "MAX_TEXT")}

def archive_bytes(path=IMAGES):
    """How long a boot archive may be, as the kitchen next to this file says."""
    return int(re.search(r"\bARCHIVE_BYTES=(\d+)", open(path).read())[1])

def image_size(disassembly):
    """(instructions, text bytes) as the loader counts them: a line each, a text's bytes and its end."""
    code = text = 0
    # Only LF ends a line: U+2028 and friends are text, and the disassembly leaves them literal.
    for line in disassembly.split("\n"):
        if not line.strip(): continue
        code += 1
        if line.startswith("text "): text += len(__import__("json").loads(line[5:]).encode()) + 1
    return code, text

# MEOW numbers are signed 32-bit, and True == 1 in Python but not here.
def whole(n): return type(n) is int and 0 <= n < 2**31

def shape(m):
    """Mistakes in the file itself, before any arithmetic."""
    bad = [f"{key}: not a field I know" for key in m if key not in ("keep_reports", "role", "asks")]
    if not whole(m.get("keep_reports")): bad.append("keep_reports: needs a whole number")
    roles, asks = m.get("role", {}), m.get("asks", [])
    if not isinstance(roles, dict) or not all(isinstance(role, dict) for role in roles.values()):
        return bad+["role: needs a [role.NAME] table for each role"]
    if not isinstance(asks, list) or not all(isinstance(ask, dict) for ask in asks):
        return bad+["asks: needs an [[asks]] table for each request"]
    root = roles.get("root")
    if root != {"count": 1} or not whole(root["count"]): bad.append("root: there is exactly one, and nothing limits her")
    for name, role in roles.items():
        if name == "root": continue
        if not NAME.fullmatch(name): bad.append(f"{name!r} can't be a role's name")
        if set(role)-{"launches", "images", "console_input", "crash_report"} != {"count", "lifetime", "quantum"}:
            bad.append(f"{name}: needs count, lifetime and quantum, and may have launches, images and console_input"); continue
        # Only root's file server has a report root may retire: every other crash is kept.
        if "crash_report" in role and (name != "files" or role["crash_report"] not in ("keep", "retire")):
            bad.append(f'{name}: crash_report is only for files, and is "keep" or "retire"')
        if not whole(role["count"]) or not role["count"]: bad.append(f"{name}: count is how many, from 1")
        if not whole(role["quantum"]): bad.append(f"{name}: quantum is a whole number, or 0 for no limit")
        if role["lifetime"] != "unlimited" and not (whole(role["lifetime"]) and role["lifetime"]):
            bad.append(f'{name}: lifetime is a whole number from 1, or "unlimited"')
        for key in "launches", "images", "console_input":
            if key in role and not (isinstance(role[key], list) and role[key] and all(isinstance(x, str) for x in role[key])
                                    and len(set(role[key])) == len(role[key])):
                bad.append(f"{name}: {key} is a list of names, each once"); break
        else:
            bad += [f"{name}: {image!r} can't be an image's name" for image in role.get("images", []) if not NAME.fullmatch(image)]
            # Root runs only the foreground while the shell stands aside, and there is one keyboard.
            if "console_input" in role and (name != "foreground" or role["count"] != 1):
                bad.append(f"{name}: console_input is only for a foreground with a count of 1")
            bad += [f"{name}: console_input has {image}, which isn't one of her images"
                    for image in role.get("console_input", []) if image not in role.get("images", [])]
            for other in role.get("launches", []):
                if other == "root" or other not in roles: bad.append(f"{name}: launches {other}, and nobody here can be that")
                elif "images" not in roles[other]: bad.append(f"{name}: launches {other}, who has no images")
    for ask in asks:
        what = f"{ask.get('from')} -> {ask.get('to')} ({ask.get('for')})"
        fields = {"from", "to", "for", "waits"} | ({"if_full"} if ask.get("waits") is False else set())
        if set(ask)-{"via", "answers"} != fields or type(ask["waits"]) is not bool:
            bad.append(f"{what}: needs from, to, for and waits, and a note also needs if_full"); continue
        if not all(isinstance(ask[key], str) and ask[key].strip() for key in ("from", "to", "for")):
            bad.append(f"{what}: from, to and for are words"); continue
        bad += [f"{what}: nobody here is called {who}" for who in (ask["from"], ask["to"]) if who not in roles]
        if ask.get("if_full", "lost") not in ("lost", "kept"): bad.append(f'{what}: if_full is "lost" or "kept"')
        if "via" in ask and (ask["via"] != "root" or "root" in (ask["from"], ask["to"])):
            bad.append(f'{what}: via can only be "root", between two others')
        if "answers" in ask and not (ask["answers"] is True and "root" in (ask["from"], ask.get("via")) and
                                     any(a.get("from") == ask["to"] and a.get("to") == "root" for a in asks)):
            bad.append(f"{what}: answers can only be true, for what root brings to someone who asks her and waits")
        if not ask["waits"] and ask["to"] == "root": bad.append(f"{what}: root has no mailbox")
        if ask["waits"] and ask["from"] == "root": bad.append(f"{what}: root never waits, or everybody does")
    return bad

def circle(asks):
    """A ring of roles that each wait for the next one, or None."""
    waits = {}
    for ask in asks:
        if ask["waits"]: waits.setdefault(ask["from"], []).append(ask["to"])
    clear = set()
    def walk(who, path):
        if who in path: return path[path.index(who):]+[who]
        if who in clear: return None
        for other in waits.get(who, []):
            if ring := walk(other, path+[who]): return ring
        clear.add(who)
    for who in waits:
        if ring := walk(who, []): return ring

def rights(m):
    """{role: {role she reaches by mail: how many of them}}"""
    # Root is asked by yielding, and answers by resuming. Anyone else is reached by mail, and that takes one send right each.
    mail = [ask for ask in m.get("asks", []) if "answers" not in ask]
    to = {name: {ask["to"] for ask in mail if ask.get("via", ask["from"]) == name}-{"root"} for name in m["role"]}
    return {name: {t: m["role"][t]["count"] for t in sorted(others)} for name, others in to.items() if others}

def needs(m):
    """What the system uses at its fullest, by the runtime's names."""
    live = sum(role["count"] for name, role in m["role"].items() if name != "root")
    # Every living child has a crash record set aside, as well as the reports already kept.
    return {"TASKS": live+1, "FONDS": live+m["keep_reports"], "GRANTS": max([sum(r.values()) for r in rights(m).values()], default=0)}

def check(m, limit):
    """-> (reasons it doesn't fit, what it uses at its fullest)"""
    if bad := shape(m): return bad, []
    roles, asks, bad = m["role"], m.get("asks", []), []
    children = {name: role for name, role in roles.items() if name != "root"}
    need = needs(m)
    who = " + ".join(f"{role['count']} {name}" for name, role in children.items())
    def fits(what, used, room, sum_):
        if used > room: bad.append(f"{what}: needs {used}, has {room} ({sum_})")
        return f"{what}: {used} of {room} ({sum_})"
    used = [fits("task slots", need["TASKS"], limit["TASKS"], f"1 root + {who}"),
            fits("crash records", need["FONDS"], limit["FONDS"], f"{m['keep_reports']} kept + {who}")]
    for name, to in rights(m).items():
        used.append(fits(f"send rights for {name}", sum(to.values()), limit["GRANTS"], " + ".join(f"{n} {t}" for t, n in to.items())))
    for name, role in children.items():
        if role["lifetime"] == "unlimited" and not role["quantum"]:
            bad.append(f"{name}: an unlimited life needs a quantum, or one turn can last forever")
        if not limit.get("PER_LIFE") and role["lifetime"] != limit["WORKER_FUEL"]:
            bad.append(f"{name}: wants a lifetime of {role['lifetime']}; the runtime gives every life {limit['WORKER_FUEL']}")
    if not limit.get("PER_LIFE") and len({role["quantum"] for role in children.values()}) > 1:
        bad.append("quantum: the runtime has one for everybody, and these differ")
    if ring := circle(asks): bad.append("waiting in a circle: "+" -> ".join(ring))
    return bad, used

def may(m, asker, role, image):
    """May a child with the first role have root start that image as the second?"""
    roles = m["role"]
    return asker in roles and role in roles[asker].get("launches", []) and image in roles[role]["images"]

def keys(m, role, image):
    """Does that image get the keyboard when it runs as that role?"""
    return role in m["role"] and image in m["role"][role].get("console_input", [])

def admit(m, source="a manifest", room=True, asks=True):
    """may() for root, in MEOW, and each role's count and limits. Roles are numbered as they appear, and root is 0.
    room can name the roles admit.room answers for, and it says 0 for the rest; asks can name the roles
    admit.limits answers for and admit.role_NAME is made for. A root that asks about only those saves the
    instructions."""
    roles = ["root", *(name for name in m["role"] if name != "root")]
    out = [f"# Made by tools/manifest.py --admit from {source!r}. Change that, not this.",
           "# "+", ".join(f"{n} {name}" for n, name in enumerate(roles)), "",
           "# asker role image -> 1 if root may launch it for her, else 0", "label admit.may", "store 2", "store 1", "store 0",
           "# Image 0 is root herself, and past the last one there is no name to read.",
           "num 0", "load 2", "lt", "unless none", "load 2", "images", "lt", "unless none"]
    for a, asker in enumerate(roles):
        launches = m["role"][asker].get("launches", [])
        if not launches: continue
        out += [f"# {asker}", "load 0", f"num {a}", "eq", f"unless past_{a}"]
        for r, role in enumerate(roles):
            if role in launches: out += ["load 1", f"num {r}", "eq", f"unless not_{a}_{r}", f"jump as_{r}", f"label not_{a}_{r}"]
        out += ["jump none", f"label past_{a}"]
    out += ["jump none"]
    # Once for each role, however many may launch it: a program fits in one image (image_limits).
    for r, role in enumerate(roles):
        if not any(role in asker.get("launches", []) for asker in m["role"].values()): continue
        out += [f"# as {role}", f"label as_{r}"]
        for i, image in enumerate(m["role"][role]["images"]):
            out += ["load 2", "image_name", f'text "{image}"', "call spells", f"unless other_{r}_{i}", "num 1", "ret", f"label other_{r}_{i}"]
        out += ["jump none"]
    out += ["label none", "num 0", "ret", ""]
    if room:
        out += ["# role -> how many of it can be alive at once, or 0 for no such role", "label admit.room", "store 0"]
        for r, role in enumerate(roles):
            if room is not True and role not in room: continue
            out += ["load 0", f"num {r}", "eq", f"unless other_{r}", f"num {m['role'][role]['count']}", "ret", f"label other_{r}"]
        out += ["num 0", "ret", ""]
    out += ["# role -> quantum lifetime, in the order limit takes them, with 0 for an unlimited life.",
            "# -1 -1 for root or no such role, and limit refuses that.", "label admit.limits", "store 0"]
    for r, role in enumerate(roles):
        if role == "root" or (asks is not True and role not in asks): continue
        life = m["role"][role]["lifetime"]
        out += ["load 0", f"num {r}", "eq", f"unless free_{r}", f"num {m['role'][role]['quantum']}", f"num {0 if life == 'unlimited' else life}", "ret", f"label free_{r}"]
    out += ["num 0", "num 1", "sub", "dup", "ret", ""]
    # Roles are numbered here, so a root asks for a role's number by name and never counts them herself.
    # A label is lowercase letters, digits and _, so a role whose name can't be one (cat-keeper, Shell)
    # gets no accessor: no root asks for it by name, and no two names can meet in one label.
    for r, role in enumerate(roles):
        if re.fullmatch(r"[a-z_][a-z0-9_]*", role) and (asks is True or role in asks):
            out += [f"# -> {role}'s number", f"label admit.role_{role}", f"num {r}", "ret"]
    # The runtime's capacities, read from rv64/runtime.c, so a root can count room for a child it starts.
    runtime = limits()
    out += ["", "# -> task slots, root's included", "label admit.tasks", f"num {runtime['TASKS']}", "ret",
            "# -> crash records, for live children and kept reports together", "label admit.fonds", f"num {runtime['FONDS']}", "ret",
            "# -> how many crash reports the manifest says to keep", "label admit.keep_reports", f"num {m['keep_reports']}", "ret"]
    if "files" in m["role"] and (asks is True or "files" in asks):
        keeps = m["role"]["files"].get("crash_report", "keep") == "keep"
        out += ["# -> 1 if root keeps the file server's crash report, 0 if she retires it",
                "label admit.files_keeps_report", f"num {int(keeps)}", "ret"]
    out += ["", "# role image -> 1 if the image gets the keyboard while it runs as that role, else 0",
            "label admit.keys", "store 1", "store 0", "num 0", "load 1", "lt", "unless never", "load 1", "images", "lt", "unless never"]
    for r, role in enumerate(roles):
        if "console_input" not in m["role"][role]: continue
        out += ["load 0", f"num {r}", "eq", "unless never"]    # only one role can have it
        for i, image in enumerate(m["role"][role]["console_input"]):
            out += ["load 1", "image_name", f'text "{image}"', "call spells", f"unless quiet_{i}", "num 1", "ret", f"label quiet_{i}"]
    return "\n".join(out+["label never", "num 0", "ret", "", """# name text -> 1 if they spell the same
label spells
store 1
store 0
num 0
store 2
label letter
load 0
load 2
text_byte
store 3
load 3
load 1
load 2
text_byte
eq
unless differ
load 3
unless same
load 2
num 1
add
store 2
jump letter
label same
num 1
ret
label differ
num 0
ret
"""])

def load(path):
    with open(path, "rb") as f: return tomllib.load(f)

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--admit":
        m = load(sys.argv[2])
        # A file that is right but doesn't fit yet still has a table.
        if bad := shape(m): sys.exit("\n".join(bad))
        sys.exit(print(admit(m, os.path.basename(sys.argv[2])), end=""))
    if len(sys.argv) not in (2, 3): sys.exit(__doc__)
    bad, used = check(load(sys.argv[1]), limits(*sys.argv[2:]))
    print("\n".join(["DOESN'T FIT", *bad] if bad else ["FITS", *used]))
    sys.exit(bool(bad))
