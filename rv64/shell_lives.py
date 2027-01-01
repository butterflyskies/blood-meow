"""Random commands and random delays at the curiosity> prompt, on a clock we hold.

Hypothesis writes what is typed and how many seconds pass after each line, and shrinks
both. A small model keeps each cat's fuel and predicts the whole transcript. A quiet second
costs an awake cat a nap, so about a thousand of them wear her out with nobody petting
her: that restart prints nothing, but it still counts as a life and a fault, and the next
`start` and `crash` give the numbers away.

usage: shell_lives.py HOST_KITCHEN CURIOSITY.meow
"""
import os, re, subprocess, sys, tempfile
from collections import Counter
from hypothesis import HealthCheck, example, given, settings, strategies as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pet_naps import LIFE, NAP, PAT, WAKING

CATS = ["miso", "tofu", "mochi"]          # the order `cats` lists them in
TRICK = {"miso": "(num): stack full", "tofu": "(call): call stack full", "mochi": "(drop): pop from empty list"}
FULL = LIFE//NAP - 1                      # naps in one life, after waking
ENOUGH = 200                              # every trick fits in this much fuel

class Shell:
    def __init__(self):
        self.fuel = dict.fromkeys(CATS)   # None while asleep
        self.naps, self.seen = dict.fromkeys(CATS, 0), Counter()
        self.lives = self.faults = self.up = 0
        self.reports, self.want = [], ["the kitchen is warm. type help"]
    def wake(self, cat): self.lives += 1; self.fuel[cat] = LIFE-WAKING
    def second(self):
        self.up += 1
        for cat in CATS:
            if self.fuel[cat] is None: continue
            self.naps[cat] += 1
            if self.fuel[cat] >= NAP: self.fuel[cat] -= NAP
            else: self.faults += 1; self.seen["worn out in a nap"] += 1; self.wake(cat)
    def type(self, word, cat):
        self.want.append(f"curiosity> {word} {cat}" if word in ("start", "pet", "crash") else f"curiosity> {word}")
        fuel = self.fuel[cat]
        if word == "start":
            if fuel is not None: return self.want.append("already awake")
            self.wake(cat); self.want.append(f"{cat} wakes up. lives so far: {self.lives}")
        elif word in ("pet", "crash") and fuel is None: self.want.append("fast asleep. start it first")
        elif word == "pet":
            if fuel >= PAT: self.fuel[cat] -= PAT; self.seen["purr"] += 1; return self.want.append(f"{cat}: prrr")
            self.faults += 1; self.seen["worn out on a pat"] += 1; self.wake(cat)
            self.want.append(f"{cat} was worn out, and has just woken up again. pet her now")
        elif word == "crash":             # with too little fuel left, she may not finish her trick
            self.faults += 1; self.fuel[cat] = None; self.seen["crash"] += 1
            self.reports.append((self.faults, cat))
            self.want += [f"{cat} crashed! "+(TRICK[cat] if fuel >= ENOUGH else "?"),
                          f"everyone else is fine. crash report {self.faults}"]
        elif word == "cats":
            self.want += [f"{c} is asleep" if self.fuel[c] is None else f"{c} is awake, naps {self.naps[c]}" for c in CATS]
        elif word == "uptime": self.want.append(f"up {self.up} seconds")
        elif word == "report": self.want += [f"{n} {c}: ?" for n, c in self.reports[-8:]] or ["no crashes yet"]

def same(want, got):
    """A `?` in the model stands for a fault the model doesn't name."""
    got = [re.sub(r"(crashed! |^\d+ \w+: )line \d+ ", r"\1", line) for line in got]
    return len(want) == len(got) and all(
        g == w or w.endswith("?") and g.startswith(w[:-1]) and len(g) >= len(w) for w, g in zip(want, got))

def play(kitchen, recipe, steps):
    shell, keys = Shell(), b""
    for word, cat, wait in steps:
        shell.type(word, cat)
        keys += shell.want[max(i for i, l in enumerate(shell.want) if l.startswith("curiosity> "))][11:].encode()+b"\n"+b"\0"*wait
        for _ in range(wait): shell.second()
    shell.want += ["curiosity> quit", "goodnight!"]
    with tempfile.NamedTemporaryFile() as f:
        f.write(keys+b"quit\n"); f.flush()
        ran = subprocess.run([kitchen, recipe, f.name], capture_output=True, text=True, timeout=20)
    return shell, ran

words = st.sampled_from(["pet", "pet", "pet", "start", "start", "crash", "cats", "uptime", "report"])
# Mostly no wait or a short one, and often one that lands within a few naps of a whole life.
waits = st.one_of(st.just(0), st.integers(0, 5), st.integers(FULL-8, FULL+3), st.integers(0, 2*FULL))
steps = st.lists(st.tuples(words, st.sampled_from(CATS), waits), max_size=24)

def main(kitchen, recipe):
    seen = Counter()
    @settings(max_examples=int(os.environ.get("SHELL_EXAMPLES", 400)), deadline=None, database=None,
              derandomize="SHELL_RANDOM" not in os.environ, suppress_health_check=[HealthCheck.too_slow])
    @given(steps)
    @example([("start", "mochi", FULL), ("pet", "mochi", 0), ("pet", "mochi", 0)])    # worn out on the pat
    @example([("start", "mochi", FULL+1), ("pet", "mochi", 0), ("crash", "mochi", 0)])    # one second later: in a nap
    def the_prompt_says_what_happened(steps):
        shell, ran = play(kitchen, recipe, steps)
        got = ran.stdout.splitlines()
        if ran.returncode or not same(shell.want, got):
            typed = "; ".join(f"{w} {c}"*(w in ("start", "pet", "crash")) or w for w, c, _ in steps)
            at = next((i for i, (w, g) in enumerate(zip(shell.want, got)) if not same([w], [g])), min(len(got), len(shell.want)))
            raise AssertionError("\n".join([f"exit {ran.returncode}", *(f"  {w} {c}, then {s} s" for w, c, s in steps),
                                            f"wanted {shell.want[at:at+2]}", f"   got {got[at:at+2]}"]))
        seen.update(shell.seen); seen["seconds"] += shell.up
    the_prompt_says_what_happened()
    print("PASS shell:", ", ".join(f"{k} {n}" for k, n in sorted(seen.items())))
if __name__ == "__main__": main(os.path.abspath(sys.argv[1]), sys.argv[2])
