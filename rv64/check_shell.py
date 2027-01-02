"""Curiosity's shell outside root, on the host build of the kitchen.

The shell is an isolated worker that asks root for every key. These boots check what
root promises her and what it does when she breaks a promise: keys wait for her
across a restart, a key that comes just before she sleeps still wakes her, a
full mailbox can't hold a key back, and the watchdog stops a shell that owes
root a key but never one that is busy or waiting for an app.

Some boots use the real shell with one line changed to make her crash, and some
use small shells written here. A small shell's first life does what the test is
about; every later life takes the keys still waiting, says them and quits, so
what is left in the queue shows. Some boots use root with a line or two added:
one says each turn the watchdog counts, as `@turn T STATUS` (2 a request, 3 a
cut), and `@idle` for a cut while no key waits. The shell's first life is in
task slot 1, generation 1, so a note about her names generation 1.

usage: check_shell.py HOST_KITCHEN MEOW
"""
import os, re, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
top = os.path.join(here, "..")
sys.path.insert(0, os.path.join(top, "tools"))
from pack_archive import LIMIT
TAKE, SLEEP, UPTIME, REPORT, QUIT = 3 << 24, 4 << 24, 7 << 24, 11 << 24, 13 << 24
ROOT = open(os.path.join(top, "MEOW", "curiosity.masm")).read()
MANIFEST = open(os.path.join(top, "MEOW", "curiosity-split.toml")).read()
SHELL = open(os.path.join(top, "MEOW", "shell.masm")).read()
KEEPER = open(os.path.join(top, "MEOW", "keeper.masm")).read()
GREETING = "the kitchen is warm. type help\n"

def edit(text, old, new):
    assert text.count(old) == 1, f"expected one {old!r}"
    return text.replace(old, new)

# Root, saying each turn the watchdog counts before it counts it.
COUNTED = edit(ROOT, "label 20\nstore 3\n", """label 20
store 3
global 1
num 3
get
unless 204
text "@turn "
show
global 1
num 5
get
num 1
add
show
text " "
show
load 3
say
jump 205
label 204
load 3
num 3
eq
unless 205
text "@idle"
say
label 205
""")
# Root that fills each new shell's mailbox with a 7 before her first turn.
MAIL = edit(ROOT, "label 352\ncall 229\nstore 2\n", "label 352\ncall 229\nstore 2\nload 0\ncall 331\nnum 1\neq\nunless 9100\n"
            "num 0\nnum 1\nload 2\nendpoint\ngrant\nnum 1\nnum 7\npost\ndrop\nlabel 9100\n")

# Root that says the cats' naps, added up, at each new second, and ends the boot after 12.
NAPS = edit(ROOT, "label 123\n", """label 123
text "@naps "
show
global 0
num 0
get
num 2
get
global 0
num 1
get
num 2
get
add
global 0
num 2
get
num 2
get
add
say
global 6
num 12
eq
unless 227
ret
label 227
""")
def parked(n, reserved=0):
    """Root that starts n isolated workers at boot and never runs them, in the place the file
    server will have, and counts them as root will count it, with reserved more: a slot held for
    a file server that isn't running."""
    return edit(ROOT, "images\nnum 2\nlt\nunless 7\n",
                f"num {n}\nlabel 9001\ndup\nunless 9002\nnum 3\nnum 0\nlaunch\ndrop\nnum 1\nsub\njump 9001\nlabel 9002\ndrop\n"
                f"global 3\nnum 5\nnum {n+reserved}\nput\n" + "images\nnum 2\nlt\nunless 7\n")
# 1 is an empty read for the host kitchen: the next read that doesn't wait finds no key.
# Root's read of a typed line ends at one, and its last read before it starts an app at
# another, so the app's own keys come after START.
EMPTY = b"\1"
START = b"run alleycat\n" + EMPTY * 2
# An app with the keyboard who reads one key, says it, and ends.
ONE_KEY = "drop\nlabel 1\nkey\ndup\nnum 1\nadd\nunless 2\nsay\nret\nlabel 2\ndrop\njump 1\n"
# An app with the keyboard who crashes before she reads anything.
FALLS = "drop\ndrop\nret\n"

HELP = 'text "uptime       how long'
def help_crashes(): return edit(SHELL, HELP, "drop\n" + HELP)   # help on an empty stack
def key_crashes(byte):
    """The real shell, crashing as she takes that key, before she shows it."""
    return edit(SHELL, "label 13\n", f"label 13\nload 0\nnum {byte+1}\neq\nunless 14\ndrop\nlabel 14\n")
def second_life_falls(shell):
    """That shell, except that a life after the first wakes mochi if she is asleep and then
    crashes at once, before she takes a key. So the second life falls and the third goes on."""
    return edit(shell, "drop\nstore 3\nvector\nstore 6\n", f"""drop
store 3
load 3
unless early_go
num {6 << 24}
yield_value
unless early_fall
jump early_go
label early_fall
num {(6 << 24) + 1}
yield_value
drop
drop
label early_go
vector
store 6
""")
def tweak(manifest, role, field, value):
    """The manifest with one field of one role changed."""
    stanza = re.search(rf"\[role\.{role}\]\n.*?(?=\n\n|\Z)", manifest, re.S)[0]
    assert re.search(rf"^{field} = ", stanza, re.M), (role, field)
    changed = re.sub(rf"^{field} = .*$", f"{field} = {value}", stanza, count=1, flags=re.M)
    return manifest.replace(stanza, changed)
# Root's turns between real waits: it checks its count before every turn it gives.
PEAK = 64
# Root that says the status of each turn an app in front has.
FRONT = edit(ROOT, "load 5\nresume\n# 1 she yielded", 'load 5\nresume\ndup\ntext "@front "\nshow\nsay\n# 1 she yielded')
def swapped(manifest):
    """The manifest with its job and foreground roles in the other order."""
    job = re.search(r"\[role\.job\]\n.*?\n\n", manifest, re.S)[0]
    front = re.search(r"\[role\.foreground\]\n.*?\n\n", manifest, re.S)[0]
    return manifest.replace(job, "\0").replace(front, job).replace("\0", front)
def first_life_spins():
    """The real shell, except that her first life finds no key and then never asks again."""
    return edit(SHELL, "store 3\nvector\nstore 6\n",
                f"store 3\nload 3\nunless 15\njump 16\nlabel 15\nnum {TAKE}\nyield_value\ndrop\nlabel 17\njump 17\nlabel 16\nvector\nstore 6\n")

def small(first):
    return "\n".join(["drop", "store 7", "load 7", "unless first",
                      "label drain", f"num {TAKE}", "yield_value", "dup", "num 1", "add", "unless done", "say", "jump drain",
                      "label done", "drop", 'text "drained"', "say", f"num {QUIT}", "yield_value", "ret",
                      "label first", *first, "ret"]) + "\n"
def spin(n, name):
    """n times round, at 8 instructions a time, labels and jumps included."""
    return [f"num {n}", "store 0", f"label {name}", "load 0", "num 1", "sub", "dup", "store 0",
            f"unless {name}_end", f"jump {name}", f"label {name}_end"]
# Her first take comes before root has read any key, so it finds none.
NOTHING_YET = [f"num {TAKE}", "yield_value", "drop"]
# 600 times round is about 4,800 instructions: one cut, and root reads the keys then.
CUT_ONCE = NOTHING_YET + spin(600, "once")

class Kitchen:
    def __init__(self, kitchen, meow, work):
        self.kitchen, self.meow, self.work, self.built = kitchen, meow, work, {}
        self.hello = self.assemble("hello", open(os.path.join(top, "tests", "archive", "hello.masm")).read())
        self.nap = self.assemble("nap", "label 1\nyield\njump 1\n")
        # A background job that tries to read two keys on her first turn.
        self.thief = self.assemble("thief", "drop\nkey\nsay\nkey\nsay\nlabel 1\nyield\njump 1\n")
        self.keeper = self.assemble("keeper", KEEPER)

    def assemble(self, name, text):
        path = os.path.join(self.work, name)
        with open(path + ".masm", "w") as f: f.write(text)
        with open(path + ".meow", "wb") as f: subprocess.run([self.meow, "-a", path + ".masm"], stdout=f, check=True)
        return path + ".meow"

    def root(self, text, manifest=None):
        """Root from that source, with the admit table from that manifest (text, by default the real
        one), as rv64/curiosity.sh builds it."""
        if (text, manifest) not in self.built:
            out = os.path.join(self.work, f"root{len(self.built)}")
            with open(out + ".masm", "w") as f: f.write(text)
            env = dict(os.environ)
            if manifest is not None:
                with open(out + ".toml", "w") as f: f.write(manifest)
                env["MANIFEST"] = out + ".toml"
            subprocess.run(["sh", "rv64/curiosity.sh", self.meow, out + ".masm", out, "nap", "job:thief", "foreground:short"], check=True, cwd=top, env=env)
            self.built[text, manifest] = os.path.join(out, "curiosity.meow")
        return self.built[text, manifest]

    def boot(self, shell, keys, root=ROOT, timeout=20, alleycat="ret\n", manifest=None, short="ret\n", env=None, nap=None, keeper=None):
        """-> (what the screen says, root's instructions), or None if it never ends. The archive is
        root, the shell, the keeper, hello, nap, thief (a job that reads keys), alleycat, the one program
        the manifest gives the keyboard, and short, a program in front without it: those two
        are whatever the test needs."""
        name = f"boot{len(os.listdir(self.work))}"
        shell = self.assemble(name + "-shell", shell)
        boot, typed = os.path.join(self.work, name), os.path.join(self.work, name + ".keys")
        with open(typed, "wb") as f: f.write(keys)
        subprocess.run([sys.executable, "tools/pack_archive.py", boot, f"curiosity={self.root(root, manifest)}", f"shell={shell}",
                        f"keeper={keeper or self.keeper}",
                        f"hello={self.hello}", f"nap={nap or self.nap}", f"thief={self.thief}",
                        f"alleycat={self.assemble(name + '-alleycat', alleycat)}",
                        f"short={self.assemble(name + '-short', short)}"], check=True, cwd=top, stdout=subprocess.DEVNULL)
        try:
            ran = subprocess.run([self.kitchen, boot, typed], capture_output=True, timeout=timeout,
                                 env={**os.environ, "HOST_KITCHEN_ROOT": "1", **(env or {})})
        except subprocess.TimeoutExpired: return None
        assert ran.returncode == 0, f"exit {ran.returncode}: {ran.stdout.decode(errors='replace')[-400:]!r}"
        # The most turns root gave between two real waits, for tests that bound it.
        self.peak = int(re.search(r"@turns:(\d+)", ran.stderr.decode())[1])
        return ran.stdout.decode(), int(re.search(r"@root:(\d+)", ran.stderr.decode())[1])

def turns(screen):
    """[(T, status)] for each turn the watchdog counted. Root may say one in the middle of a line."""
    return [(int(t), int(s)) for t, s in re.findall(r"@turn (\d+) (\d)\n", screen)]
def without_turns(screen): return re.sub(r"@turn \d+ \d\n", "", screen)
STOPPED = "watchdog stopped shell, generation 1\n"
KEPT = "97\n98\n10\n99\ndrained\n"
def stopped(screen):
    """The turns counted before the watchdog's note, and the screen after it."""
    if STOPPED not in screen: return None, ""
    before, after = screen.split(STOPPED, 1)
    return turns(before), without_turns(after)

def check(what, ok, screen):
    if not ok: raise AssertionError(f"{what}; the screen says:\n{screen[-1500:]}")
    print(f"PASS shell: {what}")

def crashed(screen): return re.search(r"shell crashed! shell:line \d+ \(drop\): pop from empty list\n"
                                      r"everyone else is fine\. crash report \d+\n", screen)

def sizes(meow, work):
    """Instructions and text bytes as the loader counts them: a line each, a text's bytes and its end."""
    def count(path):
        sys.path.insert(0, os.path.join(top, "tools"))
        from manifest import image_limits, image_size
        code, text = image_size(subprocess.run([meow, "-d", path], capture_output=True, text=True, check=True).stdout)
        most = image_limits()
        assert code <= most["MAX_CODE"] and text <= most["MAX_TEXT"], (path, code, text)
        return f"{code} / {most['MAX_CODE']} instructions, {text} / {most['MAX_TEXT']} text bytes, {os.path.getsize(path)} bytes packed"
    plain = os.path.join(work, "plain")
    subprocess.run(["sh", "rv64/curiosity.sh", meow, "MEOW/curiosity.masm", plain], check=True, cwd=top)
    for what in "curiosity", "shell", "keeper":
        print(f"SIZE {'root' if what == 'curiosity' else what}: {count(os.path.join(plain, what + '.meow'))}")
    # The archive holds every image, and pack_archive refuses one past LIMIT bytes: what root, the
    # shell and the keeper leave is all the programs get.
    boot = os.path.join(plain, "boot")
    subprocess.run([sys.executable, "tools/pack_archive.py", boot, f"curiosity={plain}/curiosity.meow",
                    f"shell={plain}/shell.meow", f"keeper={plain}/keeper.meow", "--needs", "MEOW/curiosity-split.toml"],
                   check=True, cwd=top, stdout=subprocess.DEVNULL)
    used = os.path.getsize(boot)
    print(f"SIZE archive of root, shell and keeper: {used} / {LIMIT} bytes, {LIMIT-used} free for programs")

def main(kitchen, meow):
    with tempfile.TemporaryDirectory() as work:
        k = Kitchen(kitchen, meow, work)
        sizes(meow, work)

        # The same evening as rv64/test.sh, on the host kitchen.
        with open(os.path.join(top, "tests", "curiosity.keys"), "rb") as f: keys = f.read()
        screen, _ = k.boot(SHELL, keys)
        with open(os.path.join(top, "tests", "curiosity.expected")) as f: want = f.read()
        check("tests/curiosity.keys says curiosity.expected", re.sub(r"(naps|up) \d+", r"\1 N", screen) == want, screen)

        # A crash is kept in Fond and in the report, a new shell comes, and the cats nap on.
        screen, _ = k.boot(help_crashes(), b"start mochi\n\0\0cats\nhelp\n\0\0cats\nreport\nquit\n")
        naps = [int(n) for n in re.findall(r"mochi is awake, naps (\d+)", screen)]
        line = re.search(r"shell crashed! (shell:line \d+ \(drop\): pop from empty list)\n"
                         r"everyone else is fine\. crash report 1\ncuriosity> cats\n", screen)
        check("a crashed shell is kept, a new one starts, and the cats nap on",
              line and len(naps) == 2 and naps[1] > naps[0] and f"\n1 shell: {line[1]}\n" in screen
              and screen.count(GREETING) == 1 and screen.endswith("curiosity> quit\ngoodnight!\n"), screen)

        # Lost wakeup: she finds no key, is cut before she asks to sleep, and the key
        # comes in that gap. Asking to sleep then wakes her at once: no second passes,
        # and there is no second key to wait for.
        lost = small(CUT_ONCE + [f"num {UPTIME}", "yield_value", "store 1", f"num {SLEEP+1}", "yield_value", "drop",
                                 f"num {UPTIME}", "yield_value", "load 1", "sub", "say",
                                 f"num {TAKE}", "yield_value", "say", f"num {QUIT}", "yield_value"])
        screen, _ = k.boot(lost, b"k")
        check("a key that comes between finding none and asking to sleep wakes her at once", screen == "0\n107\n", screen)

        # Two keys before she asks to sleep: one wakeup, both keys, in order, once each.
        pair = small(CUT_ONCE + [f"num {SLEEP+1}", "yield_value", "drop", *[f"num {TAKE}", "yield_value", "say"] * 3,
                                 f"num {QUIT}", "yield_value"])
        screen, _ = k.boot(pair, b"ab")
        check("two keys behind one wakeup, in order, once each, and no third", screen == "97\n98\n-1\n", screen)

        # A full mailbox: root put a 7 in it. One key comes, and then nobody types
        # for a long time. The key is delivered, the 7 is still there, and what root
        # does while it waits grows only with the seconds, exactly as with the mailbox empty.
        mail = small([f"num {TAKE}", "yield_value", "drop", f"num {SLEEP+1}", "yield_value", "drop",
                      f"num {TAKE}", "yield_value", "say", "take", "unless nomail", "say", "label nomail",
                      "label more", f"num {TAKE}", "yield_value", "dup", "num 1", "add", "unless asleep", "say",
                      f"num {QUIT}", "yield_value", "label asleep", "drop", f"num {SLEEP+1}", "yield_value", "drop", "jump more"])
        per = {}
        for root, said in (MAIL, "107\n7\n113\n"), (ROOT, "107\n113\n"):
            counts = []
            for quiet in 10, 1010:
                screen, count = k.boot(mail, b"k" + b"\0" * quiet + b"q", root=root)
                check(f"the key comes, {'with her mailbox full' if root == MAIL else 'with it empty'}, {quiet} s before the next",
                      screen == said, screen)
                counts.append(count)
            per[root] = (counts[1] - counts[0]) / 1000
        check(f"root doesn't spin on a full mailbox: {per[MAIL]:g} instructions a quiet second, as with it empty",
              per[MAIL] == per[ROOT], "")

        # The watchdog. (a) A report of six records with a key already waiting is well
        # inside 64 turns, and the key is taken after.
        screen, _ = k.boot(SHELL, b"start mochi\ncrash mochi\n" * 6 + b"\0report\ncats\nquit\n", root=COUNTED)
        most, clean = max(t for t, _ in turns(screen)), without_turns(screen)
        check(f"(a) a six-record report with a key waiting: the key is taken at turn {most}",
              "watchdog" not in screen and most < 64 and len(re.findall(r"^\d+ mochi: line", clean, re.M)) == 6
              and "curiosity> report\n1 mochi" in clean and "curiosity> cats\nmiso is asleep\n" in clean, screen)

        # (b, c) A shell that never asks again. Cuts before a key don't count; with
        # one waiting she is stopped after exactly 8 cuts, and the keys go to the next shell in order.
        spinner = small(NOTHING_YET + ["label forever", "jump forever"])
        for quiet in 5, 0:
            screen, _ = k.boot(spinner, b"\0" * quiet + b"ab\nc", root=COUNTED)
            seen, after = stopped(screen)
            check(f"({'b' if quiet else 'c'}) {screen.count('@idle')} cuts with no key, then stopped after 8 with one, "
                  "the keys kept for the next shell",
                  screen.count("@idle") > quiet and seen == [(t, 3) for t in range(1, 9)] and after == KEPT, screen)

        # Healthy: seven cuts with the key waiting, then she takes it. Not stopped.
        healthy = small(CUT_ONCE + spin(3520, "busy") + [f"num {TAKE}", "yield_value", "say", f"num {QUIT}", "yield_value"])
        screen, _ = k.boot(healthy, b"k", root=COUNTED)
        check("seven cuts with a key waiting, then a take: not stopped",
              turns(screen) == [(t, 3) for t in range(1, 8)] + [(8, 2)] and screen.endswith("107\n"), screen)

        # (d) Asking for report line 1 forever is stopped at her 64th turn without a take.
        asker = small(NOTHING_YET + ["label ask", f"num {REPORT+1}", "yield_value", "drop", "jump ask"])
        screen, _ = k.boot(asker, b"ab\nc", root=COUNTED)
        seen, after = stopped(screen)
        check("(d) report 1 forever: stopped at turn 64, and the note names her generation",
              seen == [(t, 2) for t in range(1, 65)] and after == KEPT, screen)

        # (e) Seven cuts and a request, over and over: never 8 cuts in a row, and
        # stopped at turn 64 anyway, not at 512. The key lands at her first cut, so
        # her first request is turn 7, and then every eighth.
        cutter = small(NOTHING_YET + ["label again", *spin(3800, "cuts"), f"num {UPTIME}", "yield_value", "drop", "jump again"])
        screen, _ = k.boot(cutter, b"ab\nc", root=COUNTED)
        (seen, after), row, longest = stopped(screen), 0, 0
        for _, status in seen or []:
            row = row + 1 if status == 3 else 0
            longest = max(longest, row)
        check(f"(e) seven cuts and a request: stopped at turn {seen[-1][0]}, at most {longest} cuts in a row",
              [t for t, _ in seen] == list(range(1, 65)) and longest == 7 and seen.count((15, 2)) == 1 and after == KEPT, screen)

        # (f) A plain yield can't be answered. Root stays up, notes it, and the next shell gets the keys.
        yielder = small(CUT_ONCE + ["yield"])
        screen, _ = k.boot(yielder, b"ab\nc")
        check("(f) a plain yield is a protocol error: noted, restarted, keys kept",
              screen.endswith("shell protocol error, generation 1\n" + KEPT), screen)

        # A crash keeps the queue too.
        screen, _ = k.boot(small(CUT_ONCE + ["drop"]), b"ab\nc")
        check("a crash keeps the keys for the next shell, in order", crashed(screen) and screen.endswith(KEPT), screen)

        # Hung: the real shell, whose first life never asks again. Root stops her, the note
        # names the life it stopped, and hello still gets job 1.
        screen, _ = k.boot(first_life_spins(), b"spawn hello\nps\nreport\nquit\n")
        check("a hung shell is restarted; the note names generation 1, and hello is still job 1",
              screen == "watchdog stopped shell, generation 1\ncuriosity> spawn hello\njob 1, hello\n"
                        "curiosity> ps\njob 1, hello\ncuriosity> report\nnote: watchdog stopped shell, generation 1\n"
                        "curiosity> quit\ngoodnight!\n", screen)

        # Not hung: while an app runs in front, root never resumes her, so no turn counts.
        # Her request to run it is turn 1 with `cats` waiting, and taking the c is turn 2.
        screen, _ = k.boot(SHELL, b"run nap\ncats\nquit\n", root=COUNTED)
        check("waiting for an app in front is never hung, however long it runs",
              "watchdog" not in screen and "\n@turn 1 2\nnap crashed!" in screen
              and "crash report 1\ncuriosity> @turn 2 2\n" in screen and re.search(r"nap crashed! nap:line \d+ \(\w+\): worker out of fuel\n.*\ncuriosity> cats\n", without_turns(screen)), screen)

        # The split is live: a job runs on through a shell crash, and the new shell
        # still sees it by the same ID and can stop it.
        screen, _ = k.boot(help_crashes(), b"spawn nap\n\0help\n\0\0ps\nkill 1\nps\nquit\n")
        check("a job outlives a shell crash: the new shell's ps lists job 1, and kill 1 stops it",
              crashed(screen) and "curiosity> ps\njob 1, nap\ncuriosity> kill 1\njob 1, nap stopped\ncuriosity> ps\ncuriosity> quit\n"
              in screen.replace("\r           \r", "").replace("curiosity> curiosity> ", "curiosity> "), screen)

        # Root's room for jobs comes from the manifest. A copy of it in a scratch directory goes
        # 3, 2, 3, built the usual way into the same directory each time: with two a third is
        # refused though slots are free, and the refusal says two.
        manifest, out = os.path.join(work, "split.toml"), os.path.join(work, "incremental")
        def spawn3(count):
            with open(manifest, "w") as f: f.write(edit(MANIFEST, "[role.job]\ncount = 3\n", f"[role.job]\ncount = {count}\n"))
            subprocess.run(["sh", "rv64/curiosity.sh", k.meow, "MEOW/curiosity.masm", out, "nap"], check=True, cwd=top,
                           env={**os.environ, "MANIFEST": manifest})
            boot = os.path.join(work, f"jobs{count}")
            subprocess.run([sys.executable, "tools/pack_archive.py", boot, f"curiosity={out}/curiosity.meow",
                            f"shell={out}/shell.meow", f"keeper={out}/keeper.meow", f"nap={k.nap}"], check=True, cwd=top, stdout=subprocess.DEVNULL)
            with open(boot + ".keys", "wb") as f: f.write(b"spawn nap\n" * 4 + b"quit\n")
            return subprocess.run([k.kitchen, boot, boot + ".keys"], capture_output=True, timeout=20).stdout.decode()
        counts = [spawn3(n) for n in (3, 2, 3)]
        check("job count 3, 2, 3 in one build directory: the third spawn is refused only at 2, and the refusal says how many",
              counts[0] == counts[2] and "job 3, nap\ncuriosity> spawn nap\nthree jobs is all i can watch\n" in counts[0]
              and "job 2, nap\ncuriosity> spawn nap\ntwo jobs is all i can watch\n" in counts[1] and "job 3" not in counts[1],
              "\n".join(counts))

        # The keyboard. (1) `a` is typed for an app that has it, then `b` after she ends:
        # she sees only a, and the shell only b. (c) The same with help at the new prompt.
        screen, _ = k.boot(SHELL, START + b"a" + EMPTY + b"b\nquit\n", alleycat=ONE_KEY)
        check("(1) a key typed for the app is hers, and the next is the shell's",
              screen == GREETING + "curiosity> run alleycat\n97\ncuriosity> b\ni don't know that one. try help\n"
                        "curiosity> quit\ngoodnight!\n", screen)
        screen, _ = k.boot(SHELL, START + b"a" + EMPTY + b"help\nquit\n", alleycat=ONE_KEY)
        check("(c) she takes a and ends with nothing waiting: help at the new prompt runs",
              screen.startswith(GREETING + "curiosity> run alleycat\n97\ncuriosity> help\nuptime       how long")
              and screen.endswith("curiosity> quit\ngoodnight!\n"), screen)
        # (a, a2) What was typed for her and is still waiting when she crashes is dropped,
        # up to the first read that finds nothing. (b) What was typed before she started is the shell's.
        falls = "alleycat crashed! alleycat:line 2 (drop): pop from empty list\neveryone else is fine. crash report 1\n"
        for name, typed in ("a", b"quit\n"), ("a2", b"quit\nquit\n"):
            screen, _ = k.boot(SHELL, START + typed + EMPTY + b"uptime\nquit\n", alleycat=FALLS)
            check(f"({name}) {typed!r} typed for an app that crashes is dropped, and Curiosity doesn't quit",
                  screen == GREETING + "curiosity> run alleycat\n" + falls + "curiosity> uptime\nup 0 seconds\n"
                            "curiosity> quit\ngoodnight!\n", screen)
        screen, _ = k.boot(SHELL, b"run alleycat\nquit\n" + EMPTY + b"uptime\n", alleycat=FALLS)
        check("(b) quit typed before the app started is the shell's, and Curiosity quits",
              screen == GREETING + "curiosity> run alleycat\n" + falls + "curiosity> quit\ngoodnight!\n", screen)
        # A program without the keyboard: root reads on for the shell while it runs, more than
        # the queue holds, and the lines run after it, in order, none lost.
        screen, _ = k.boot(SHELL, b"run hello\nhelp\nuptime\nquit\n")
        check("a burst past a program without the keyboard runs after it, in order",
              screen.startswith(GREETING + "curiosity> run hello\nHello, butterfly!\nhello done\ncuriosity> help\nuptime       how long")
              and screen.endswith("curiosity> uptime\nup 0 seconds\ncuriosity> quit\ngoodnight!\n") and screen.count("curiosity> ") == 4, screen)
        # (3) A job without the keyboard reads nothing, and the shell still gets a and b. Root
        # wipes the prompt around the job's turn, as for any job.
        thief = small([f"num {(1 << 24) + 5}", "yield_value", "drop", f"num {SLEEP+1}", "yield_value", "drop",
                       *[f"num {TAKE}", "yield_value", "say"] * 2, f"num {QUIT}", "yield_value"])
        screen, _ = k.boot(thief, b"\0ab")
        check("(3) a job without the keyboard gets no key, and takes none from the shell",
              screen == "\r           \r-1\n-1\ncuriosity> 97\n98\n", screen)

        # The shell keeps crashing before she takes a key. After 3 lives root stops starting
        # her, says so, and the cats nap on without her. Each life asks for mochi first.
        early = f"drop\ndrop\nnum {(6 << 24) + 1}\nyield_value\ndrop\ndrop\ndrop\ndrop\nret\n"
        screen, _ = k.boot(early, b"", root=NAPS)
        naps = [int(n) for n in re.findall(r"^@naps (\d+)$", screen, re.M)]
        check("three early crashes, then no more shells; the cats nap on",
              screen.count("shell crashed!") == 3 and screen.count("shell gave up after 3 early crashes\n") == 1
              and screen.index("shell gave up") > screen.rindex("shell crashed!") and len(naps) == 12
              and naps == sorted(naps) and naps[-1] > naps[0], screen)

        # Room for a new shell. With 17 parked workers, three cats, three jobs, the shell, the keeper and seven
        # kept reports, all 32 crash records are in use.
        # Her crash keeps an eighth; root lets the oldest report go before it starts her again.
        fill = b"start miso\nstart tofu\nspawn nap\nspawn nap\nspawn nap\n" + b"start mochi\ncrash mochi\n" * 7 + b"start mochi\n"
        screen, _ = k.boot(help_crashes(), fill + b"help\nreport\nquit\n", root=parked(17))
        kept = re.findall(r"^(\d+) (\w+): ", screen.split("curiosity> report\n")[-1], re.M)
        check("at 32 of 32 records, the oldest report makes way for the new shell",
              crashed(screen) and "no room" not in screen
              and kept == [(str(n), "mochi") for n in range(2, 8)] + [("8", "shell")], screen)
        # Eight reports, then the watchdog stops two shells and a third crashes. Each new shell
        # first takes an Enter, so none dies early. The last note names the second stop, and the
        # crash list moves from 1-8 to 2-9 only on the crash.
        hangs_and_falls = edit(edit(SHELL, HELP, "label hang\njump hang\n" + HELP), 'text "up "\n', 'text "boom"\nfail\n')
        screen, _ = k.boot(hangs_and_falls, b"start mochi\ncrash mochi\n" * 8
                           + b"help\n\nhelp\n\nreport\nuptime\n\nreport\nquit\n")
        first, last = (re.sub(r"(?m)^(\d+ \w+: ).*$", r"\1", part.split("curiosity> ", 1)[0])
                       for part in screen.split("curiosity> report\n")[1:3])
        check("at 8 reports: two watchdog stops keep 1-8 and the note names the second; a crash moves them to 2-9",
              len(re.findall(r"^watchdog stopped shell, generation ", screen, re.M)) == 2 and "shell crashed! shell:line" in screen
              and first == "".join(f"{n} mochi: \n" for n in range(1, 9)) + "note: watchdog stopped shell, generation 2\n"
              and last == "".join(f"{n} mochi: \n" for n in range(2, 9)) + "9 shell: \nnote: watchdog stopped shell, generation 2\n",
              screen)
        # No slot for her: three cats, three jobs, the keeper, 23 parked workers and a slot held for the file
        # server fill all 31 once she is gone. Root doesn't launch (the runtime would fault
        # root), says so once, and starts her again the second a job wears out and frees a slot.
        screen, _ = k.boot(help_crashes(), b"start miso\nstart tofu\nstart mochi\n" + b"spawn nap\n" * 3 + b"help\nps\nquit\n",
                           root=parked(23, 1))
        after = screen.split("no room to restart shell\n", 1)[-1]
        check("no slot for her: noted once, a different note, and she comes back when a job frees one",
              screen.count("no room to restart shell\n") == 1 and "gave up" not in screen
              and "nap crashed! nap:line" in after and "curiosity> ps\nmiso is napping\ntofu is napping\nmochi is napping\n" in after
              and after.endswith("curiosity> quit\ngoodnight!\n"), screen)

        # (4) The keyboard belongs to a life, not a slot: tests/focus.masm gives it to one life,
        # ends her, and starts another in her slot, who reads nothing until it is hers.
        reader = k.assemble("reader", "drop\nkey\nsay\nyield\nkey\nsay\nret\n")
        focus, boot = k.assemble("focus-root", open(os.path.join(top, "tests", "focus.masm")).read()), os.path.join(work, "focus")
        subprocess.run([sys.executable, "tools/pack_archive.py", boot, f"root={focus}", f"reader={reader}"],
                       check=True, cwd=top, stdout=subprocess.DEVNULL)
        with open(boot + ".keys", "wb") as f: f.write(b"x")
        screen = subprocess.run([kitchen, boot, boot + ".keys"], capture_output=True, timeout=20).stdout.decode()
        check("(4) the next life in a slot has no keyboard until root gives it to her", screen == "1\n0\n-1\n1\n1\n120\n0\n1\n", screen)

        # Role numbers come from the manifest: with job and foreground the other way round,
        # Curiosity behaves the same.
        keys = b"spawn hello\nrun hello\nps\nspawn nap\nspawn nap\nspawn nap\nquit\n"
        same, _ = k.boot(SHELL, keys)
        other = swapped(MANIFEST)
        assert other != MANIFEST and other.index("[role.foreground]") < other.index("[role.job]")
        screen, _ = k.boot(SHELL, keys, manifest=other)
        check("job and foreground swapped in the manifest: the same screen", screen == same and "job 1, hello\n" in same, screen)
        # Every child gets her role's limits: a life of 1 ends hello at once, as a job and in front.
        short = MANIFEST.replace("[role.job]\ncount = 3\nlifetime = 4096", "[role.job]\ncount = 3\nlifetime = 1")
        short = short.replace("[role.foreground]\ncount = 1\nlifetime = 4096", "[role.foreground]\ncount = 1\nlifetime = 1")
        assert short.count("lifetime = 1\n") == 2
        screen, _ = k.boot(SHELL, b"spawn hello\n\0\0run hello\nquit\n", manifest=short)
        check("a lifetime of 1 from the manifest ends hello at once, spawned and run",
              len(re.findall(r"hello crashed! hello:line \d+ \(\w+\): worker out of fuel\n", screen)) == 2
              and "Hello, butterfly" not in screen, screen)

        # A take on her last allowed turn is the progress the watchdog waits for.
        for asks, want in (62, "107\n"), (63, "107\n"), (64, STOPPED):
            screen, _ = k.boot(small(CUT_ONCE + [f"num {UPTIME}", "yield_value", "drop"] * asks
                                     + [f"num {TAKE}", "yield_value", "say", f"num {QUIT}", "yield_value"]), b"k")
            check(f"{asks} requests with a key waiting, then a take: {'stopped' if want == STOPPED else 'she gets it'}",
                  screen.startswith(want), screen)

        # 600 pats typed with a gap every 8 bytes, as keys come from a person: every one answered.
        pats = b"pet mochi\n" * 600
        screen, _ = k.boot(SHELL, b"start mochi\n" + EMPTY.join(pats[n:n+8] for n in range(0, len(pats), 8)) + b"cats\nquit\n")
        check(f"600 pats with a gap every 8 bytes: 600 answers, at most {k.peak} turns between root's waits",
              k.peak <= PEAK and
              screen.count("curiosity> pet mochi\nmochi: prrr\n") + screen.count("pet her now\n") == 600
              and screen.endswith("curiosity> quit\ngoodnight!\n"), screen[-400:])

        # 200 run nap typed ahead: each runs her whole life in front, and root's loop there
        # reaches a real wait often enough that the kitchen keeps refilling it.
        screen, _ = k.boot(SHELL, b"run nap\n" * 200 + b"quit\n", timeout=120)
        check("200 run nap typed ahead: all 200 run to the end, and the prompt is still there",
              screen.count("nap crashed! nap:line") == 200 and screen.endswith("curiosity> quit\ngoodnight!\n"), screen[-400:])

        # Short apps in front, each ending at her 63rd turn, typed ahead: root's count of turns
        # since it last waited belongs to root and goes on from one app to the next.
        short = "drop\nnum 62\nstore 0\nlabel 1\nload 0\nunless 2\nload 0\nnum 1\nsub\nstore 0\nyield\njump 1\nlabel 2\nret\n"
        screen, _ = k.boot(SHELL, b"run short\n" * 300 + b"quit\n", short=short, timeout=120)
        check(f"300 apps of 63 turns typed ahead: root never runs out, at most {k.peak} turns between its waits",
              k.peak <= PEAK and screen.count("curiosity> run short\n") == 300 and screen.endswith("curiosity> quit\ngoodnight!\n"), screen[-400:])

        # A cut at her quantum is not a fault. At the defaults, a quantum and a life of 4096,
        # a spinning app is cut once, and her next resume is out of fuel: no instruction of hers
        # runs between. Then the prompt goes on.
        screen, _ = k.boot(SHELL, b"run short\nhelp\nquit\n", root=FRONT, short="label loop\njump loop\n")
        check("a spinning app in front: one cut, then out of fuel, then help works",
              re.findall(r"@front (-?\d+)\n", screen) == ["3", "-1"]
              and re.search(r"short crashed! short:line \d+ \(\w+\): worker out of fuel\n", screen)
              and "curiosity> help\nuptime       how long" in screen and screen.endswith("goodnight!\n"), screen)
        # A quantum of 1 cuts every instruction: hello still finishes, in front, and as a job (a job has
        # one turn a second, so hers take twenty seconds), and a cat naps.
        for role, keys, want in (("foreground", b"run hello\nquit\n", "Hello, butterfly!\nhello done\n"),
                                 ("job", b"spawn hello\n" + b"\0" * 20 + b"quit\n", "job 1, hello is done\n"),
                                 ("cat", b"start mochi\n\0\0pet mochi\ncats\nquit\n", "mochi: prrr\n")):
            screen, _ = k.boot(SHELL, keys, manifest=tweak(MANIFEST, role, "quantum", 1))
            check(f"{role} with a quantum of 1: cut at every instruction, and no fault",
                  want in screen and "crashed!" not in screen and screen.endswith("goodnight!\n"), screen)
        # A cat cut at every instruction: each pat takes many turns, and root still waits at 64.
        screen, _ = k.boot(SHELL, b"start mochi\n" + b"pet mochi\n" * 6 + b"quit\n", manifest=tweak(MANIFEST, "cat", "quantum", 1))
        check(f"six pats for a cat with a quantum of 1: at most {k.peak} turns between root's waits",
              k.peak <= PEAK and screen.count("mochi: prrr\n") == 6, screen)
        # Miso asked to crash, with a quantum of 1 or 2: her turn runs on through its cuts to her
        # crash, so it's in the report at once, pause or no pause, and root still waits at 64.
        for quantum in 1, 2:
            for pause in b"", b"\0":
                screen, _ = k.boot(SHELL, b"start miso\ncrash miso\n" + pause + b"pet miso\ncats\nreport\nquit\n",
                                   manifest=tweak(MANIFEST, "cat", "quantum", quantum))
                check(f"crash miso at quantum {quantum}{' after a pause' if pause else ''}: the crash is reported, "
                      f"pet finds her asleep, at most {k.peak} turns between root's waits",
                      k.peak <= PEAK and "curiosity> crash miso\nmiso crashed! line " in screen
                      and "curiosity> pet miso\nfast asleep. start it first\n" in screen and "miso is asleep\n" in screen
                      and re.search(r"curiosity> report\n1 miso: line ", screen) and "wakes up again" not in screen, screen)
        # Start and crash, 25 times, at the stock limits: root still waits at 64.
        screen, _ = k.boot(SHELL, b"start miso\ncrash miso\n" * 25 + b"quit\n")
        check(f"start and crash miso 25 times: at most {k.peak} turns between root's waits",
              k.peak <= PEAK and screen.count("miso crashed!") == 25, screen[-400:])
        # Work takes time: with the clock moving at each turn root gives, a second can pass
        # between root's check and the cats' turns the clock gives, just before an app's turn.
        # Root checks after the clock, right before hers. Which step lines them up depends on the
        # archive, so try 61 of them, 40,000 to 100,000 ticks (4 to 10 ms at 10 MHz); with the
        # check before the clock, 46,000 to 94,000 gave 65.
        worst = 0
        for ticks in range(40000, 100001, 1000):
            screen, _ = k.boot(SHELL, b"start mochi\nrun nap\nquit\n", env={"HOST_KITCHEN_TURN_TICKS": str(ticks)})
            assert "nap crashed!" in screen and screen.endswith("goodnight!\n"), screen[-400:]
            worst = max(worst, k.peak)
        check(f"an app in front while the clock gives cats turns: at most {worst} turns between root's waits",
              worst <= PEAK, screen[-400:])
        # The README's nap ends on her own: 500 naps, then gone from ps, and nothing in the report.
        with open(os.path.join(top, "MEOW/nap.masm")) as f: readme_nap = k.assemble("readme-nap", f.read())
        screen, _ = k.boot(SHELL, b"spawn nap\nps\n" + b"\0" * 620 + b"ps\nreport\nquit\n", nap=readme_nap, timeout=60)
        check("the README's nap ends on her own before her fuel does, and leaves no crash",
              "curiosity> ps\njob 1, nap\n" in screen and "curiosity> ps\ncuriosity> report\nno crashes yet\n" in screen, screen[-400:])
        # A cat whose life ends before her first nap can never nap: root keeps what happened and
        # leaves her asleep, and doesn't start her again and again. Neither start nor a pet says
        # she woke.
        screen, _ = k.boot(SHELL, b"start mochi\npet mochi\ncats\nreport\nhelp\nquit\n", manifest=tweak(MANIFEST, "cat", "lifetime", 1))
        check("a cat with a life of 1: one crash kept, no wake line, she stays asleep, and the prompt goes on",
              len(re.findall(r"mochi crashed! line \d+ \(\w+\): worker out of fuel\n", screen)) == 1
              and "wakes up" not in screen and "curiosity> pet mochi\nfast asleep. start it first\n" in screen
              and "mochi is asleep\n" in screen and re.search(r"curiosity> report\n1 mochi: line ", screen)
              and "curiosity> help\nuptime" in screen and screen.endswith("goodnight!\n"), screen)
        # Curiosity has three cats, so a manifest with fewer is refused when root is built.
        for count in 1, 2:
            with open(os.path.join(work, "cats.toml"), "w") as f: f.write(tweak(MANIFEST, "cat", "count", count))
            built = subprocess.run(["sh", "rv64/curiosity.sh", k.meow, "MEOW/curiosity.masm", os.path.join(work, "cats")], cwd=top,
                                   env={**os.environ, "MANIFEST": os.path.join(work, "cats.toml")}, capture_output=True, text=True)
            check(f"a manifest with {count} cats is refused at build time",
                  built.returncode and f"role cat has a count of {count}, and Curiosity has three cats" in built.stderr, built.stderr)
        # The refusal names how many jobs: one, two or three.
        for count, words in (1, "one job"), (2, "two jobs"), (3, "three jobs"):
            screen, _ = k.boot(SHELL, b"spawn nap\n" * (count+1) + b"quit\n", manifest=tweak(MANIFEST, "job", "count", count))
            check(f"job count {count}: the next spawn is refused, and says {words}",
                  f"curiosity> spawn nap\n{words} is all i can watch\n" in screen, screen)
        # One long app in front: every turn she has counts toward root's idle.
        screen, _ = k.boot(SHELL, b"run nap\nquit\n", manifest=tweak(MANIFEST, "foreground", "lifetime", 60000), timeout=60)
        check(f"one app in front for a life of 60,000: she runs to the end, at most {k.peak} turns between root's waits",
              "nap crashed! nap:line" in screen and screen.endswith("goodnight!\n") and k.peak <= PEAK, screen[-400:])
        # CI's evening (shell_lives): 1015 s quiet, then 578 run nap typed ahead.
        screen, _ = k.boot(SHELL, b"\0" * 1015 + b"run nap\n" * 578 + b"quit\n", timeout=120)
        check(f"1015 s quiet, then 578 run nap: all of them run, at most {k.peak} turns between root's waits",
              screen.count("nap crashed! nap:line") == 578 and screen.endswith("goodnight!\n") and k.peak <= PEAK, screen[-400:])

        # crash shell, the README's demo: the shell falls over on purpose, root keeps the crash and
        # starts a new one, and the job spawned before is there for both ps, by the same number.
        screen, _ = k.boot(SHELL, b"spawn nap\nps\ncrash shell\nps\nreport\nquit\n")
        screen = screen.replace("\r           \r", "").replace("curiosity> curiosity> ", "curiosity> ")
        listed = re.findall(r"curiosity> ps\n(job \d+, nap)\n", screen)
        check("crash shell: kept, a new shell comes, and ps shows the same job before and after",
              re.search(r"shell crashed! shell:line \d+ \(drop\): pop from empty list\n", screen)
              and listed == ["job 1, nap"] * 2 and re.search(r"curiosity> report\n1 shell: shell:line ", screen)
              and screen.endswith("curiosity> quit\ngoodnight!\n"), screen)

        # The keeper (#100 step 4). Keys typed with no pause keep the guest clock still, so no
        # second passes and the nap counts only change when a cat is patted or a second is given.
        # Ari's demo: cats, crash keeper, cats, pet mochi. The same lives and naps before and after
        # show the cats lived through it, and the pat shows the new keeper works.
        screen, _ = k.boot(SHELL, b"start mochi\nstart miso\ncats\ncrash keeper\ncats\npet mochi\nreport\nquit\n")
        cats = re.findall(r"curiosity> cats\n((?:\w+ is [^\n]*\n){3})", screen)
        check("crash keeper: kept, a new keeper comes, the cats are the same before and after, and a pat works",
              re.search(r"keeper crashed! keeper:line \d+ \(drop\): pop from empty list\n", screen)
              and len(cats) == 2 and cats[0] == cats[1] and "mochi is awake, naps " in cats[0]
              and "curiosity> pet mochi\nmochi: prrr\n" in screen and re.search(r"curiosity> report\n1 keeper: keeper:line ", screen)
              and "wakes up" not in screen.split("crash keeper")[1] and screen.endswith("curiosity> quit\ngoodnight!\n"), screen)
        # Syne's full house: three cats, three jobs, the shell, the keeper and 23 parked workers fill
        # every task slot. The keeper crashes, and her replacement takes her own slot back: no note
        # about room, no cat started again, and she answers.
        screen, _ = k.boot(SHELL, b"start miso\nstart tofu\nstart mochi\n" + b"spawn nap\n" * 3 + b"crash keeper\nstart mochi\n"
                           b"pet tofu\nps\nquit\n", root=parked(23))
        check("full house: a crashed keeper comes back in her own slot, and no cat is started again",
              "keeper crashed!" in screen and "no room" not in screen and screen.count("wakes up") == 3
              and "curiosity> start mochi\nalready awake\n" in screen and "curiosity> pet tofu\ntofu: prrr\n" in screen
              and "curiosity> ps\nmiso is napping\ntofu is napping\nmochi is napping\njob 1, nap\njob 2, nap\njob 3, nap\n" in screen, screen)
        # Syne: with one slot held back there's no room for her, so she comes back a second after a
        # job frees one. She runs to her first sleep then, so the first pat after is a pat, not the
        # value her start was waiting for.
        screen, _ = k.boot(SHELL, b"start miso\nstart tofu\nstart mochi\n" + b"spawn nap\n" * 3 + b"crash keeper\nkill 3\n\0pet tofu\ncats\nquit\n",
                           root=parked(23, 1))
        check("no room for a new keeper, then room: she comes back, and the first pat after is a pat",
              "no room to restart keeper\n" in screen and "curiosity> pet tofu\ntofu: prrr\n" in screen
              and "fast asleep" not in screen, screen)
        # Syne: the keeper dies after root has posted a pat and given the cat her turn to read it,
        # before the shell has her answer. Root says each post. The cat gets exactly one pat, the
        # shell gets an answer, and the next keeper pats her again.
        mid_pat = edit(edit(KEEPER, "drop\ndrop\nnum 3\nstore 2\n", "drop\nstore 7\nnum 3\nstore 2\n"),
                       "num 67108864\nload 2\nadd\nyield_value\nstore 4\n",
                       "num 67108864\nload 2\nadd\nyield_value\nstore 4\nload 7\nunless 9200\njump 9201\nlabel 9200\ndrop\nlabel 9201\n")
        posts = edit(ROOT, "sub\npost\nunless 261\n", 'sub\ntext "@post"\nsay\npost\nunless 261\n')
        screen, _ = k.boot(SHELL, b"start mochi\npet mochi\npet mochi\nquit\n", root=posts, keeper=k.assemble("mid-pat", mid_pat))
        first = screen.split("curiosity> pet mochi\n")[1]
        check("the keeper dies mid-pat: one post, the shell is told, and the next pat works",
              first.startswith("@post\nkeeper crashed! keeper:line ") and first.count("@post") == 1
              and first.endswith("\ninterrupted: the keeper fell over, and a new one is here\n")
              and screen.split("curiosity> pet mochi\n")[2] == "@post\nmochi: prrr\ncuriosity> quit\ngoodnight!\n", screen)
        # Callisto: the keeper dies between two cats' turns in the same second, after tofu's. Each
        # cat still gets exactly one turn for it: the same screen as with a keeper who doesn't fall.
        # She falls when tofu's answer is her first nap: after the restart tofu is owed nothing.
        mid_second = edit(KEEPER, "label 33\nnum 16777216\nload 2\nadd\nyield_value\nstore 4\n",
                          "label 33\nnum 16777216\nload 2\nadd\nyield_value\nstore 4\nload 4\nnum 1\neq\nload 2\nnum 1\neq\nadd\n"
                          f"num 2\neq\nunless 9301\nnum {(3 << 24) + 1}\nyield_value\nnum 2\neq\nunless 9301\ndrop\nlabel 9301\n")
        keys = b"start mochi\nstart tofu\nstart miso\n\0cats\n\0cats\nquit\n"
        plain, _ = k.boot(SHELL, keys)
        screen, _ = k.boot(SHELL, keys, keeper=k.assemble("mid-second", mid_second))
        naps = re.findall(r"is awake, naps (\d+)", screen)
        # She dies while the shell sits at an empty prompt, so root wipes it, says the crash and
        # draws it again, as around a job's turn (Callisto): the next command has a prompt.
        fell = r"\r {11}\rkeeper crashed!.*\neveryone else is fine\. crash report 1\ncuriosity> "
        check("the keeper dies mid-second: no cat gets two turns for it, none is skipped, and the prompt comes back",
              screen.count("keeper crashed!") == 1 and naps == ["1"] * 3 + ["2"] * 3
              and re.search("curiosity> " + fell + "cats\n", screen)
              and re.sub(fell, "", screen) == plain, screen)
        # Syne: the watch's boundary, as the shell's. When a new second woke her (her main loop
        # hands turns() the flag on the stack) and mochi is awake, she asks for mochi's status n
        # times before mochi's turn. Cats go 2, 1, 0, so with 61 that turn is request 64 and uses
        # the owed second: she lives. With 62, request 64 is a status: she is stopped.
        for n, halted in (61, False), (62, True):
            statuses = "".join(f"num {3 << 24}\nyield_value\ndrop\n" for _ in range(n - 1))
            asking = edit(edit(edit(KEEPER, "\nlabel 10\ncall 30\n", "\nnum 1\nstore 1\nlabel 10\nload 1\nnum 0\neq\ncall 30\n"),
                               "\nlabel 30\n", "\nlabel 30\nstore 5\n"),
                          "\nlabel 33\n", f"\nlabel 33\nload 2\nunless 9401\njump 9402\nlabel 9401\nload 5\nunless 9402\n"
                          f"num {3 << 24}\nyield_value\nunless 9402\n{statuses}label 9402\n")
            screen, _ = k.boot(SHELL, b"start mochi\n\0cats\nquit\n", keeper=k.assemble(f"asks-{n}", asking))
            check(f"{n} status requests, then mochi's owed turn: the keeper is {'stopped' if halted else 'not stopped'}",
                  ("watchdog stopped keeper, generation 1\n" in screen) == halted
                  and (halted or "mochi is awake, naps 1" in screen) and screen.endswith("goodnight!\n"), screen)
        # Ari: asking for a turn she isn't owed spends nothing, so it is no progress. Here she asks
        # whenever mochi is awake, so also right after start mochi, when mochi is owed nothing.
        # Three requests come before mochi's statuses then, so with 60 that turn is request 64; with
        # 59 it is request 63. Ari: once that turn is answered she falls at once, so what happens
        # first tells them apart: answered, a crash; stopped on it, the watchdog. Root answering it
        # without the owed check would crash her at 60 too.
        for n, halted in (59, False), (60, True):
            statuses = "".join(f"num {3 << 24}\nyield_value\ndrop\n" for _ in range(n - 1))
            asking = edit(edit(KEEPER, "\nlabel 10\ncall 30\n", "\nlabel 10\nnum 1\ncall 30\n"),
                          "\nlabel 30\n", "\nlabel 30\nstore 5\nnum 0\nstore 6\n")
            asking = edit(asking, "\nlabel 33\nnum 16777216\nload 2\nadd\nyield_value\nstore 4\n",
                          f"\nlabel 33\nload 2\nunless 9401\njump 9402\nlabel 9401\nload 5\nunless 9402\n"
                          f"num {3 << 24}\nyield_value\nunless 9402\nnum 1\nstore 6\n{statuses}label 9402\n"
                          "num 16777216\nload 2\nadd\nyield_value\nstore 4\nload 6\nunless 9403\ndrop\nlabel 9403\n")
            screen, _ = k.boot(SHELL, b"start mochi\nquit\n", keeper=k.assemble(f"asks-unowed-{n}", asking))
            first = min((screen.find(s), s) for s in ("keeper crashed!", "watchdog stopped keeper") if s in screen)[1]
            check(f"{n} status requests, then a turn mochi isn't owed: first the keeper is {first.split()[1]}",
                  first == ("watchdog stopped keeper" if halted else "keeper crashed!") and screen.endswith("goodnight!\n"), screen)
        # Ari: seconds can pass while the keeper works. Root counts them when she is done, and owes each
        # cat all of them. With 0.15 s a turn two often pass at once, and mochi still naps through every one.
        screen, _ = k.boot(SHELL, b"uptime\nstart mochi\nuptime\n\0\0\0uptime\ncats\nuptime\nquit\n",
                           env={"HOST_KITCHEN_TURN_TICKS": "1500000"})
        ups = [int(n) for n in re.findall(r"^up (\d+) seconds$", screen, re.M)]
        naps = re.findall(r"mochi is awake, naps (\d+)", screen)
        check(f"two seconds at once: mochi naps through each, {naps} between {ups}",
              len(ups) == 4 and len(naps) == 1 and ups[2]-ups[1] <= int(naps[0]) <= ups[3]-ups[0], screen)
        # Ari and Syne: asking for mochi's turn on request 64 only counts if she is owed one. This keeper wakes
        # mochi first, and after that answers anything that wakes her with 63 questions and that one request.
        # She says what root answers: 1, mochi napped. Owed nothing, she is stopped before root answers her 2.
        ask = lambda op: f"num {op << 24}\nyield_value\ndrop\n"
        nosy = f"drop\ndrop\n{ask(6)}{ask(2)}label 1\nnum {(6 << 24) + 2}\nyield_value\ndrop\n" + ask(3) * 63 \
               + f"num {1 << 24}\nyield_value\nsay\njump 1\n"
        for owed, woken, heard in (("one", b"\0", "curiosity> 1\nquit\n"),
                                   ("nothing", b"pet mochi\n", "curiosity> pet mochi\nwatchdog stopped keeper, generation 1\n")):
            screen, _ = k.boot(SHELL, b"start mochi\n" + woken + b"quit\n", keeper=k.assemble("nosy", nosy))
            check(f"request 64 is mochi's turn, and she is owed {owed}: the keeper {'is stopped' if owed == 'nothing' else 'lives'}",
                  heard in screen and screen.count("watchdog stopped") == (owed == "nothing") and screen.endswith("goodnight!\n"), screen)
        # The prompt comes back after a keeper's crash only if the shell sleeps on it. Here she slept once
        # at an empty prompt, and then an app runs in front of her while two keepers fall a turn.
        falls = edit(KEEPER, "label 33\nnum 16777216\nload 2\nadd\nyield_value\nstore 4\n",
                     "label 33\nnum 16777216\nload 2\nadd\nyield_value\nstore 4\nload 4\nnum 1\neq\nunless 9301\ndrop\nlabel 9301\n")
        slow = "".join(f'text "{word}"\nsay\nyield\n' for word in ("one", "two", "three")) + "ret\n"
        screen, _ = k.boot(SHELL, b"start mochi\n\0run short\nquit\n", keeper=k.assemble("falls", falls), short=slow,
                           env={"HOST_KITCHEN_TURN_TICKS": "1000000"})
        running = screen.split("curiosity> run short\n")[-1]
        spoken = re.sub(r"keeper crashed!.*\neveryone else is fine\. crash report \d+\n", "", running)
        check("keepers fall while an app runs in front: no prompt in the middle of what it says",
              running.count("keeper crashed!") > 3 and spoken == "one\ntwo\nthree\ncuriosity> quit\ngoodnight!\n", running)
        # Syne: a cat who was asked to crash, and then lives again, is not blamed for wearing out.
        brief = tweak(tweak(MANIFEST, "cat", "lifetime", 24), "cat", "quantum", 24)
        screen, _ = k.boot(SHELL, b"start mochi\ncrash mochi\nstart mochi\n" + b"\0" * 9 + b"report\nquit\n", manifest=brief)
        kept = re.findall(r"^(\d+) mochi: ", screen.split("curiosity> report\n")[-1], re.M)
        check("asked to crash in one life, worn out in the next: only the first is a crash", kept == ["1"], screen)
        # The keeper can only ask about cats. Asking as the shell would to launch hello, run it in
        # front or quit gets 0, and nothing runs. She says each answer.
        asker = "drop\ndrop\n" + "".join(f"num {w}\nyield_value\nsay\n" for w in ((1 << 24) + 3, (8 << 24) + 3, (7 << 24) + 3, 13 << 24)) \
                + f"label 1\nnum {(6 << 24) + 1}\nyield_value\ndrop\njump 1\n"
        screen, _ = k.boot(SHELL, b"ps\nquit\n", keeper=k.assemble("asker", asker))
        check("the keeper can't launch, run or quit anything: 0 each time, and nothing runs",
              screen.startswith("0\n0\n0\n0\n" + GREETING) and "Hello, butterfly" not in screen
              and "curiosity> ps\ncuriosity> quit\ngoodnight!\n" in screen, screen)
        # Killing the shell leaves the cats' nap counts running: two seconds pass while she is
        # gone, and mochi's count has gone up by two.
        screen, _ = k.boot(SHELL, b"start mochi\n\0cats\ncrash shell\n\0\0cats\nquit\n")
        naps = [int(n) for n in re.findall(r"mochi is awake, naps (\d+)", screen)]
        check(f"crash shell: mochi's naps go on, {naps}", "shell crashed!" in screen and len(naps) == 2 and naps[1] == naps[0] + 2, screen)
        # A keeper who hangs is stopped after 8 cuts in a row; one who keeps crashing before she
        # first sleeps is given up on after 3, and the cats sleep.
        spinner = "drop\ndrop\nlabel 1\njump 1\n"
        # Syne: ps then says so once, names no cat, and still lists a live job.
        screen, _ = k.boot(SHELL, b"report\ncats\nspawn nap\nps\nquit\n", keeper=k.assemble("keeper-spins", spinner))
        screen = screen.replace("\r           \r", "").replace("curiosity> curiosity> ", "curiosity> ")
        check("a hanging keeper: stopped three times, then given up on; cats and ps say the cats sleep, ps lists the job",
              screen.startswith("".join(f"watchdog stopped keeper, generation {n}\n" for n in (1, 2, 3))
                                + "keeper gave up after 3 early crashes\n" + GREETING)
              and "curiosity> report\nnote: keeper gave up after 3 early crashes\n" in screen
              and "curiosity> cats\nno keeper: the cats sleep\ncuriosity> " in screen
              and re.search(r"curiosity> ps\nno keeper: the cats sleep\njob \d+, nap\ncuriosity> quit\n", screen)
              and "is napping" not in screen, screen)
        # 64 turns: keeper turns count too. Three cats patted, a keeper crash and the seconds their
        # turns come in, with the clock moving at every turn root gives.
        worst = 0
        for ticks in range(40000, 100001, 3000):
            screen, _ = k.boot(SHELL, b"start mochi\nstart tofu\nstart miso\npet tofu\ncrash keeper\n\0pet miso\ncats\nquit\n",
                               env={"HOST_KITCHEN_TURN_TICKS": str(ticks)})
            assert "keeper crashed!" in screen and "miso: prrr" in screen and screen.endswith("goodnight!\n"), screen[-400:]
            worst = max(worst, k.peak)
        check(f"cats, the keeper and her crash while the clock moves: at most {worst} turns between root's waits", worst <= PEAK, screen[-400:])

        # Root keeps as many reports as the manifest says: with 5, seven crashes leave 3 to 7.
        screen, _ = k.boot(SHELL, b"start mochi\ncrash mochi\n" * 7 + b"report\nquit\n",
                           manifest=edit(MANIFEST, "keep_reports = 8\n", "keep_reports = 5\n"))
        kept = re.findall(r"^(\d+) mochi: ", screen.split("curiosity> report\n")[-1], re.M)
        check(f"keep_reports = 5: the report keeps {kept}", kept == [str(n) for n in range(3, 8)], screen)
        # Syne: at the widest a vector holds, the 17th report must let the oldest go before it is
        # kept, not after. One more than that is refused when root is built.
        from manifest import limits
        width = limits()["WIDTH"]
        screen, _ = k.boot(SHELL, b"start mochi\ncrash mochi\n" * (width + 1) + b"report\nquit\n",
                           manifest=edit(MANIFEST, "keep_reports = 8\n", f"keep_reports = {width}\n"))
        kept = re.findall(r"^(\d+) mochi: ", screen.split("curiosity> report\n")[-1], re.M)
        check(f"keep_reports = {width}: {width + 1} crashes, and the report keeps {kept}",
              kept == [str(n) for n in range(2, width + 2)] and screen.endswith("goodnight!\n"), screen[-400:])
        with tempfile.TemporaryDirectory() as scratch:
            wide = os.path.join(scratch, "wide.toml")
            with open(wide, "w") as f: f.write(edit(MANIFEST, "keep_reports = 8\n", f"keep_reports = {width + 1}\n"))
            built = subprocess.run(["sh", "rv64/curiosity.sh", meow, "MEOW/curiosity.masm", scratch], cwd=top,
                                   env={**os.environ, "MANIFEST": wide}, capture_output=True, text=True)
            check(f"keep_reports = {width + 1} is refused when root is built",
                  built.returncode != 0 and f"root keeps 1 to {width} crash reports" in built.stderr, built.stderr)

        # Syne: a restart must not cost more each life. Root reads a service's image out of
        # generation * 256 + image, and dividing by repeated subtraction ran out of fuel after
        # 3,662 keeper restarts (2,204 for the shell). Ari: measure the cost, not just the end.
        # One restart costs root's instructions with it less those without; at generation 8 the
        # report list is already full, as it is later. A division costs most just below a power of
        # two (Ari, Syne: 4,094 more than 4,095), so compare the dearest of those with generation 9.
        # Reading her image four times a restart, the dearest was 2.5 times generation 9's for the
        # keeper and 3.4 for the shell; read once, 1.8 and 2.3.
        for who in "keeper", "shell":
            ran = {}
            for n in 8, 9, 4093, 4094, 4095:
                screen, ran[n] = k.boot(SHELL, f"crash {who}\n".encode() * n + b"quit\n", timeout=240)
                assert screen.count(f"{who} crashed!") == n and screen.endswith("goodnight!\n") and k.peak <= PEAK, screen[-400:]
            early, dearest = ran[9] - ran[8], max(ran[4094] - ran[4093], ran[4095] - ran[4094])
            check(f"crash {who}: a restart costs {early} instructions at generation 9 and at most {dearest} at 4,094 or 4,095",
                  dearest < early * 5 // 2, "")

        # Restarting in the middle of a line. (g) `help ` taken, `hello\n` waiting: dropped.
        crash = "shell crashed! shell:line {} (drop): pop from empty list\neveryone else is fine. crash report 1\n"
        def line_of(screen): return re.search(r"shell:line (\d+)", screen)[1]
        screen, _ = k.boot(key_crashes(32), b"help hello\nuptime\nquit\n")
        check("(g) the rest of a line she began is dropped, and the next line works",
              screen == GREETING + "curiosity> help\n" + crash.format(line_of(screen)) +
              "curiosity> uptime\nup 0 seconds\ncuriosity> quit\ngoodnight!\n", screen)
        # (h) Nothing waiting yet: what is typed next, up to its Enter, is dropped as well.
        screen, _ = k.boot(key_crashes(32), b"help \0hello\nuptime\nquit\n")
        check("(h) a line typed after the restart is dropped up to its Enter",
              screen == GREETING + "curiosity> help\n" + crash.format(line_of(screen)) +
              "curiosity> uptime\nup 1 seconds\ncuriosity> quit\ngoodnight!\n", screen)
        # (i) She had finished her line: the next one carries over and runs.
        screen, _ = k.boot(help_crashes(), b"help\nrun hello\nquit\n")
        check("(i) after a whole line, the next one carries over and runs",
              screen == GREETING + "curiosity> help\n" + crash.format(line_of(screen)) +
              "curiosity> run hello\nHello, butterfly!\nhello done\ncuriosity> quit\ngoodnight!\n", screen)
        # (j) `s` taken, `x` waiting, then `quit\nhelp\n`: x and quit are dropped, help runs.
        # (k) `s` taken, `qu` waiting, then `it\nhelp\n`: the same, split differently.
        # (j2) The same, but the new shell falls too, before she takes a key: the line is still
        # dropped through its Enter by the third.
        screen, _ = k.boot(second_life_falls(key_crashes(ord("s"))), b"sx\0quit\nhelp\n\0quit\n")
        check("(j2) two restarts in a row: quit is still dropped, help runs, and Curiosity quits only after",
              screen.count("shell crashed!") == 2 and "curiosity> help\nuptime       how long" in screen
              and screen.count("goodnight!") == 1 and screen.endswith("curiosity> quit\ngoodnight!\n"), screen)
        for name, keys in ("j", b"sx\0quit\nhelp\n\0quit\n"), ("k", b"squ\0it\nhelp\n\0quit\n"):
            screen, _ = k.boot(key_crashes(ord("s")), keys)
            check(f"({name}) {keys!r}: the quit she didn't finish is dropped, help runs, and Curiosity quits only after",
                  screen.startswith(GREETING + "curiosity> \n" + crash.format(line_of(screen)) +
                                    "curiosity> help\nuptime       how long i've been awake\n")
                  and screen.count("goodnight!") == 1 and screen.endswith("curiosity> quit\ngoodnight!\n"), screen)

if __name__ == "__main__": main(*map(os.path.abspath, sys.argv[1:]))
