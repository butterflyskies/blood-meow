"""Random evenings at the curiosity> prompt: what gets typed, and how long between.

Time is an input too. Every step is a number of seconds to wait and a command to type, maybe
many times over, maybe with a typo or a pause halfway through. A model of the shell says what
must be on the screen, byte for byte. Cats and programs are run by a second, smaller kitchen
below, straight from their recipes, so the model knows when each one's 4,096 instructions end.

Curiosity is three images, her root, her shell and her keeper, built here with rv64/curiosity.sh.
The shell asks root for every key, root keeps the cats' table and the jobs, and the keeper says
when each cat has her turn, so the screen must come out as it did when root did everything.

She is fragile here: one added line of hers breaks when she takes a certain key. An evening can slip
that key in anywhere, and she crashes, yields with no request, returns, or never asks again. Then the
screen must show a new shell, the rest of the line gone, and nobody else any the wiser. Every third
shell crashes before she takes a key, so a line can outlive two of them and still must not run.

A failure shrinks to a short evening in words. With FAILURE, its keys, pauses and all, are
saved there and its boot archive beside them: `host_kitchen FAILURE.boot FAILURE` plays it again.

This is 🦋's idea: make the delays part of the input, and shrink both. Lain started it, and
Ari suggested the repeat counts.

usage: shell_lives.py HOST_KITCHEN MEOW [FAILURE]
"""
import os, shutil, subprocess, sys, tempfile
from collections import Counter
from hypothesis import HealthCheck, example, given, settings, strategies as st
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(here, "..", "tools")]

from manifest import check, limits, load
SYSTEM = load(os.path.join(here, "..", "MEOW", "curiosity-split.toml"))
if bad := check(SYSTEM, limits())[0]: sys.exit("MEOW/curiosity-split.toml: "+"; ".join(bad))
CATS = ["mochi", "tofu", "miso"]
# These evenings know one shell, one keeper, three cats by name and one program in front. They
# can't vouch for more. The file server comes later.
declared = {name: role["count"] for name, role in SYSTEM["role"].items() if name != "files"}
JOBS = declared.get("job", 0)
played = {"root": 1, "shell": 1, "keeper": 1, "cat": len(CATS), "job": JOBS, "foreground": 1}
if declared != played: sys.exit(f"MEOW/curiosity-split.toml declares {declared}, but these evenings play {played}")
# Root gives every role its limits from the manifest, and a cut is a turn, not a fault. These
# evenings model only the stock manifest: cats, jobs and the app in front with the runtime's
# life of 4,096, which fits in one quantum, and a shell who never needs her whole quantum of 4,096
# for one request. So nobody here is ever cut.
if (SYSTEM["role"]["shell"]["lifetime"], SYSTEM["role"]["shell"]["quantum"]) != ("unlimited", 4096):
    sys.exit("MEOW/curiosity-split.toml gives the shell limits of her own, and these evenings model only the stock ones")
# The keeper too (Syne): a smaller quantum would cut her, and these evenings model no cuts.
if (SYSTEM["role"]["keeper"]["lifetime"], SYSTEM["role"]["keeper"]["quantum"]) != ("unlimited", 4096):
    sys.exit("MEOW/curiosity-split.toml gives the keeper limits of her own, and these evenings model only the stock ones")
for name in "cat", "job", "foreground":
    life, quantum = (SYSTEM["role"][name][key] for key in ("lifetime", "quantum"))
    if life != limits()["WORKER_FUEL"] or 0 < quantum < life:
        sys.exit(f"MEOW/curiosity-split.toml gives {name} a life of {life} in turns of {quantum}, and these evenings model only the stock one")
# Root keeps as many reports as the manifest says.
LIFE, KEPT, STACK, FRAMES = limits()["WORKER_FUEL"], SYSTEM["keep_reports"], 32, 8
LAST = "curiosity> "
# How she breaks, by the key that does it. Root says the same about a plain yield and a return.
BREAKS = {"crashes": (2, ["drop"]), "yields": (3, ["yield"]), "returns": (4, ["ret"]), "hangs": (5, ["label 900", "jump 900"])}
def fragile(shell):
    """The real shell, with those keys. Local 0 holds the key she took, plus one."""
    lines = ["label 13"]
    for n, (key, broken) in enumerate(BREAKS.values(), 901): lines += ["load 0", f"num {key+1}", "eq", f"unless {n}", *broken, f"label {n}"]
    shell = edit(shell, "label 13\n", "\n".join(lines)+"\n")
    return edit(shell, "drop\nstore 3\n", "drop\nstore 3\nload 3\nnum 1\neq\nunless 909\ndrop\nlabel 909\n")
def counted(root):
    """Root, telling each new shell 1 if her generation is a multiple of 3, and 2 or 3 if not. A new
    keeper is told the same, and pays it no mind."""
    return edit(root, "load 0\nnum 1\ncall 350\n", "load 0\nload 0\nnum 15\nget\nnum 256\ncall 164\nstore 1\ndrop\nload 1\n"
                "num 1\nadd\nnum 3\ncall 164\ndrop\nnum 1\nadd\ncall 350\n")
def edit(text, old, new):
    assert text.count(old) == 1, f"expected one {old!r}"
    return text.replace(old, new)
ENOUGH = 60_000    # keys: host_kitchen takes 65,536, and the last step and `quit` have to fit
SHARED = 10_000_000   # instructions the old prompt would need between waits. Root rests by herself
                      # now, and this is ten times what she has, but the rests add up to under a second.

def recipe(text):
    """[(line in the .meow, instruction, operand)]. Whole-line comments have no line there."""
    rows = [row.strip() for row in text.splitlines()]
    rows = [row for row in rows if not row.startswith(("#", "adopt "))]
    return [(n, *(row.split(None, 1)+[""])[:2]) for n, row in enumerate(rows, 1) if row]

class Worker:
    """An isolated worker, for the few instructions that cats and the test programs use."""
    def __init__(self, code, start, value, where=""):
        self.where, self.code, self.fuel, self.stack, self.frames = where, code, LIFE, [value], [[None, {}]]
        self.labels = {arg: pc for pc, (_, op, arg) in enumerate(code) if op == "label"}
        self.pc = self.labels[start] if start else 0
    def turn(self, note=None):
        """-> (text printed, None when she yields, True when she's done, or how she fell over)"""
        said, s = [], self.stack
        while True:
            line, op, arg = self.code[self.pc]
            def fell(why): return "".join(said), f"{self.where}line {line} ({'sys17' if op == 'take' else op}): {why}"
            if not self.fuel: return fell("worker out of fuel")
            self.fuel -= 1; self.pc += 1
            slots = self.frames[-1][1]
            if op in ("num", "load", "text", "take"):
                if len(s) == STACK: return fell("stack full")
                if op == "num": s.append(int(arg))
                elif op == "text": s.append(arg.strip('"'))
                elif op == "load": s.append(slots[arg])
                else: s += [0] if note is None else [note, 1]; note = None
            elif op == "yield": return "".join(said), None
            elif op == "jump": self.pc = self.labels[arg]
            elif op == "call":
                if len(self.frames) == FRAMES: return fell("call stack full")
                self.frames.append([self.pc, {}]); self.pc = self.labels[arg]
            elif op == "ret":
                back, _ = self.frames.pop()
                if back is None: return "".join(said), True
                self.pc = back
            elif op == "label": pass
            elif op not in ("store", "say", "drop", "unless", "eq", "add"):
                raise NotImplementedError(f"this small kitchen can't run {op}")
            else:
                if len(s) < (2 if op in ("eq", "add") else 1): return fell("pop from empty list")
                top = s.pop()
                if op == "store": slots[arg] = top
                elif op == "say": said.append(f"{top}\n")
                elif op == "unless": self.pc = self.pc if top else self.labels[arg]
                elif op == "eq": s.append(int(s.pop() == top))
                elif op == "add": s.append(s.pop()+top)

class Cat:
    def __init__(self, name, number): self.name, self.number, self.naps, self.life = name, number, 0, None

class Shell:
    def __init__(self, shell, programs, broken_lines):
        """shell is root's recipe, where the cats are. broken_lines are where the fragile shell crashes, at birth and on a key."""
        self.shell, self.programs, self.broken_lines, self.generation, self.note = shell, programs, broken_lines, 1, None
        self.cats = [Cat(name, n) for n, name in enumerate(CATS, 1)]
        self.jobs, self.last, self.reports = [None]*JOBS, 0, []
        self.seconds = self.lives = self.faults = self.spent = self.breaths = 0
        self.keys, self.screen, self.seen, self.over = bytearray(), ["the kitchen is warm. type help\n"+LAST], Counter(), False

    def put(self, *texts): self.screen += texts
    def breaks(self, how):
        """The shell's life ends with part of a line taken. A new one asks again."""
        self.put("\n"); self.spent += 5_000; self.seen[f"shell {how}"] += 1
        if how == "crashes": self.shell_fell(1)
        else:
            self.note = f"{'watchdog stopped shell' if how == 'hangs' else 'shell protocol error'}, generation {self.generation}"
            self.put(self.note+"\n")
        self.generation += 1
        if self.generation % 3 == 0: self.shell_fell(0); self.generation += 1; self.seen["shell dies at birth"] += 1
        self.put(LAST)
    def shell_fell(self, when): self.fell("shell", f"shell:line {self.broken_lines[when]} (drop): pop from empty list")
    def fell(self, name, how):
        self.faults += 1; self.seen["crash report"] += 1
        self.seen["old report let go"] += len(self.reports) == KEPT
        self.reports.append((self.faults, name, how))
        if len(self.reports) > KEPT: self.reports.pop(0)
        self.put(f"{name} crashed! {how}\neveryone else is fine. crash report {self.faults}\n")
    def wake(self, cat):
        self.lives += 1; cat.life = Worker(self.shell, "90", cat.number)
        assert cat.life.turn() == ("", None)
    def cat_turn(self, cat, note=None):
        _, how = cat.life.turn(note)
        if how is None: return True
        if note == 1: cat.life = None; self.fell(cat.name, how)
        else: self.faults += 1; self.wake(cat)   # worn out: nobody's crash
        return False

    def second(self, line_empty):
        self.seconds += 1; self.spent = 0
        for cat in reversed(self.cats):
            if cat.life:
                cat.naps += 1
                if not self.cat_turn(cat): self.seen["worn out in a nap"] += 1
        if not line_empty or not any(self.jobs):
            self.seen["jobs wait for the line"] += any(self.jobs); return
        for slot in reversed(range(JOBS)):
            if not self.jobs[slot]: continue
            number, name, life = self.jobs[slot]
            text, how = life.turn()
            self.put("\r           \r", text)
            if how is None: continue
            self.jobs[slot] = None
            if how is True: self.put(f"job {number}, {name} is done\n"); self.seen["job done"] += 1
            else: self.fell(name, how); self.seen["job crashed"] += 1
        self.put(LAST)
    def wait(self, seconds, line_empty=True):
        self.keys += b"\0"*seconds
        for _ in range(seconds): self.second(line_empty)

    def type(self, command, pause=None, slip=None, fall=None):
        """pause=(letter, seconds), slip=letter for a typo, fall=(letter, how) for a broken shell: where in the line it happens."""
        # A key costs the prompt about 120 instructions, and a command up to 2,000. 600 pats fit.
        cost = 120*(len(command)+1)+(330 if command.startswith("pet") else 90_000 if command == "run nap" else 2_000)
        if self.spent+cost > SHARED: self.wait(1); self.breaths += 1
        self.spent += cost
        broken = False
        for n, letter in enumerate(command):
            # The new shell has an empty line, whatever is still being typed.
            if pause and n == pause[0] % len(command): self.wait(pause[1], n == 0 or broken)
            if fall and n == fall[0] % len(command):
                self.keys.append(BREAKS[fall[1]][0]); self.breaks(fall[1]); broken = True
            if slip is not None and n == slip % len(command):
                self.keys += b"x\x7f"; self.spent += 250
                if not broken: self.put("x\b \b")
            self.keys += letter.encode()
            if not broken: self.put(letter)
        self.keys += b"\n"
        if broken: return    # the rest of the line, and its Enter, went nowhere
        self.put("\n")
        words = command.split(" "); verb, name = words[0], words[1] if len(words) > 1 else None
        self.seen[verb] += 1
        getattr(self, "do_"+verb)(name) if name else getattr(self, "do_"+verb)()
        if not self.over: self.put(LAST)

    def do_uptime(self): self.put(f"up {self.seconds} seconds\n")
    def do_cats(self):
        for cat in reversed(self.cats):
            self.put(cat.name+(f" is awake, naps {cat.naps}\n" if cat.life else " is asleep\n"))
    def do_report(self):
        for number, name, how in self.reports: self.put(f"{number} {name}: {how}\n")
        if self.note: self.put(f"note: {self.note}\n")
        elif not self.reports: self.put("no crashes yet\n")
    def do_ls(self): self.put("shell\nkeeper\n", *(f"{name}\n" for name in self.programs))
    def do_ps(self):
        self.put(*(f"{cat.name} is napping\n" for cat in reversed(self.cats) if cat.life))
        self.put(*(f"job {job[0]}, {job[1]}\n" for job in reversed(self.jobs) if job))
    def do_start(self, name):
        cat = self.cats[CATS.index(name)]
        if cat.life: self.put("already awake\n"); return
        self.wake(cat); self.put(f"{name} wakes up. lives so far: {self.lives}\n")
    def do_pet(self, name):
        cat = self.cats[CATS.index(name)]
        if not cat.life: self.put("fast asleep. start it first\n")
        elif self.cat_turn(cat, 2): self.put(f"{name}: prrr\n")
        else:
            self.seen["worn out by a pat"] += 1
            self.put(f"{name} was worn out, and has just woken up again. pet her now\n")
    def do_crash(self, name):
        cat = self.cats[CATS.index(name)]
        if not cat.life: self.put("fast asleep. start it first\n")
        else: self.cat_turn(cat, 1)
    def do_run(self, name):
        life = Worker(self.programs[name], None, 0, name+":")
        while True:
            text, how = life.turn(); self.put(text)
            if how is not None: break
        if how is not True: self.fell(name, how)
    def do_spawn(self, name):
        if all(self.jobs): self.seen["no room"] += 1; self.put("three jobs is all i can watch\n"); return
        slot = max(n for n, job in enumerate(self.jobs) if not job)
        self.last += 1; self.jobs[slot] = (self.last, name, Worker(self.programs[name], None, 0, name+":"))
        self.put(f"job {self.last}, {name}\n")
    def do_kill(self, number):
        for slot, job in enumerate(self.jobs):
            if job and job[0] == int(number):
                self.seen["job stopped"] += 1; self.jobs[slot] = None
                self.put(f"job {number}, {job[1]} stopped\n"); return
        self.put("no such job. try ps\n")
    def do_quit(self): self.put("goodnight!\n"); self.over = True

# A step: seconds to wait, a command, how many times, where to pause or slip while typing it.
# Mostly short, sometimes right at the end of a cat's life: she has 1,023 naps in her, or 585
# pats. The long waits also take the clock round its circle, every 107 seconds.
def mostly(usual, *rare): return st.integers(0, 7).flatmap(lambda n: rare[7-n] if n > 7-len(rare) else usual)
seconds = mostly(st.integers(0, 3), st.integers(1015, 1026), st.integers(0, 300))
times = mostly(st.just(1), st.integers(1, 5), st.integers(578, 590))
programs = ["hello", "counter", "crash", "nap"]
command = st.one_of(
    st.builds("{} {}".format, st.sampled_from(["start", "start", "pet", "crash"]), st.sampled_from(CATS)),
    st.builds("{} {}".format, st.sampled_from(["run", "spawn", "spawn"]), st.sampled_from(programs+["nap"])),
    st.sampled_from(["cats", "report", "uptime", "ps", "ls", "kill", "kill", "kill"]))
step = st.tuples(seconds, command, times, mostly(st.none(), st.tuples(st.integers(0, 12), st.integers(1, 3))),
                 mostly(st.none(), st.integers(0, 12)), mostly(st.none(), st.tuples(st.integers(0, 12), st.sampled_from(list(BREAKS)))))

# Someone is usually up when the evening starts.
evenings = st.builds(lambda up, rest: [(0, f"start {cat}", 1, None, None) for cat in up]+rest,
                     st.lists(st.sampled_from(CATS), unique=True), st.lists(step, max_size=25))

# Random evenings needn't hit every edge, so one always does.
EVERYTHING = [(wait, command, times, pause, None) for wait, command, times, pause in (
    (0, "start mochi", 1, None), (0, "pet mochi", 585, None),    # worn out by the last pat
    (0, "spawn hello", 1, None), (0, "spawn crash", 1, None), (0, "spawn nap", 2, None),    # no room for the last
    (1, "uptime", 1, (2, 1)), (3, "kill", 1, None),    # jobs crash, wait for the line, finish, and are stopped
    (0, "run crash", 9, None), (1023, "pet mochi", 1, None))]    # one report let go, and worn out in a nap
EVERYTHING += [(1, "uptime", 1, (n+1, 1), None, (n, how)) for n, how in enumerate(BREAKS)]
RARE = ["worn out by a pat", "worn out in a nap", "jobs wait for the line", "job done", "job crashed",
        "job stopped", "no room", "old report let go", *(f"shell {how}" for how in BREAKS), "shell dies at birth"]

FULL = ", and the keyboard is full"

def evening(shell, library, broken_lines, steps):
    """-> the model at the end, and what happened in words"""
    model, words = Shell(shell, library, broken_lines), []
    for wait, command, times, pause, slip, *fall in steps:
        fall = fall[0] if fall else None
        model.wait(wait)
        if len(model.keys) >= ENOUGH: words.append(f"  wait {wait} s{FULL}"); break
        # A bare kill means the oldest job there is, or else one that isn't there.
        if command == "kill": command = f"kill {min((job[0] for job in model.jobs if job), default=model.last+1)}"
        before, typed = model.breaths, 0
        while typed < times and len(model.keys) < ENOUGH:
            model.type(command, *(() if typed else (pause, slip, fall))); typed += 1
        line = (f"wait {wait} s, " if wait else "")+command+(f" x{typed}" if typed > 1 else "")
        if pause: line += f", pausing {pause[1]} s before letter {pause[0] % len(command)+1}"
        if fall: line += f", and the shell {fall[1]} before letter {fall[0] % len(command)+1}"
        if slip is not None: line += f", with a typo at letter {slip % len(command)+1}"
        if model.breaths > before: line += f", and {model.breaths-before} s to let the shell catch up"
        if len(model.keys) >= ENOUGH: words.append("  "+line+FULL); break
        words.append("  "+line)
    for command in ("cats", "ps", "report", "uptime", "quit"): model.type(command)
    return model, "\n".join(words)

def main(kitchen, meow, failure=None):
    from mail_lives import assemble
    root = counted(open(os.path.join(here, "..", "MEOW", "curiosity.masm")).read())
    shell = recipe(root)
    sources = {name: open(f"tests/archive/{name}.masm").read() for name in programs[:3]}
    sources["nap"] = "label 1\nyield\njump 1\n"   # a job that only ends by wearing out
    library = {name: recipe(text) for name, text in sources.items()}
    seen = Counter()
    with tempfile.TemporaryDirectory() as work:
        boot, keys = os.path.join(work, "boot"), os.path.join(work, "keys")
        for name, text in sources.items():
            with open(os.path.join(work, name), "w") as f:
                f.write(assemble([row for row in text.splitlines() if row and not row.startswith("#")]))
        with open(os.path.join(work, "root.masm"), "w") as f: f.write(root)
        subprocess.run(["sh", os.path.join(here, "curiosity.sh"), meow, os.path.join(work, "root.masm"), work, *sources], check=True, cwd=os.path.join(here, ".."))
        broken = fragile(open(os.path.join(here, "..", "MEOW", "shell.masm")).read())
        with open(os.path.join(work, "fragile.masm"), "w") as f: f.write(broken)
        with open(os.path.join(work, "shell.meow"), "w") as f:
            subprocess.run([meow, "-a", os.path.join(work, "fragile.masm")], check=True, stdout=f)
        lines = recipe(broken)
        at = next(n for n, row in enumerate(lines) if row[1:] == ("label", "13"))
        drops = [(n, line) for n, (line, op, _) in enumerate(lines) if op == "drop"]
        broken_lines = [drops[1][1], next(line for n, line in drops if n > at)]
        subprocess.run([sys.executable, os.path.join(here, "..", "tools", "pack_archive.py"), boot,
                        f"curiosity={os.path.join(work, 'curiosity.meow')}", f"shell={os.path.join(work, 'shell.meow')}",
                        f"keeper={os.path.join(work, 'keeper.meow')}",
                        *(f"{name}={os.path.join(work, name)}" for name in sources)], check=True, stdout=subprocess.DEVNULL)
        edges = evening(shell, library, broken_lines, EVERYTHING)[0].seen
        assert all(edges[name] for name in RARE), edges
        @settings(max_examples=int(os.environ.get("SHELL_EXAMPLES", 120)), deadline=None, database=None,
                  derandomize="SHELL_RANDOM" not in os.environ,
                  suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
        @given(evenings)
        @example(EVERYTHING)
        @example([(0, "start mochi", 1, None, None), (0, "pet mochi", 584, None, None), (3, "pet mochi", 16, None, None)])
        # Six instructions left for a pat that costs seven. One more in her life, and she'd purr.
        @example([(0, "start mochi", 1, None, None), (0, "pet mochi", 582, None, None), (3, "pet mochi", 1, None, None)])
        # More typing than the keyboard holds.
        @example([(0, "spawn counter", 590, None, None)]*8)
        # A full house: every report kept, every cat and job alive, and one more in front. Typed
        # in no time at all, so nobody has had a turn and left.
        @example([*[(0, "start mochi", 1, None, None), (0, "crash mochi", 1, None, None)]*KEPT,
                  *((0, f"start {cat}", 1, None, None) for cat in CATS), (0, "spawn counter", JOBS, None, None),
                  (0, "run hello", 1, None, None), (0, "ps", 1, None, None)])
        # Nobody types for 100 minutes: fifteen lives wear out, and no old record may be left over.
        @example([*((0, f"start {cat}", 1, None, None) for cat in CATS), (6000, "pet mochi", 1, None, None)])
        def the_screen_says_what_the_model_says(steps):
            model, words = evening(shell, library, broken_lines, steps)
            with open(keys, "wb") as f: f.write(model.keys)
            try:
                ran = subprocess.run([kitchen, boot, keys], capture_output=True, timeout=20)
                status, got = ran.returncode, ran.stdout
            except subprocess.TimeoutExpired as late: status, got = "never", late.stdout or b""
            want, got = "".join(model.screen), got.decode(errors="replace")
            if got != want or status:
                if failure: shutil.copy(keys, failure); shutil.copy(boot, failure+".boot")
                at = next((n for n, (a, b) in enumerate(zip(want, got)) if a != b), min(len(want), len(got)))
                raise AssertionError(f"exit {status}, and the screen goes wrong after {got[max(0, at-120):at]!r}\n"
                                     f"wanted {want[at:at+120]!r}\n   got {got[at:at+120]!r}\nthe evening:\n{words}")
            seen.update(model.seen)
        the_screen_says_what_the_model_says()
    print("PASS shell lives: random evenings match the model on the host kitchen;", ", ".join(f"{name} {seen[name]}" for name in RARE))

if __name__ == "__main__": main(os.path.abspath(sys.argv[1]), *sys.argv[2:])
