"""Time passes between pets: what one pat and one nap cost a cat, on a clock we hold.

A cat lives 4,096 instructions. Waking costs 4, a pat 7 and a nap 4. If she wears out on a
pat, the prompt says so and wakes her. If she wears out in a nap nobody is asking her for
anything, so she is replaced quietly and the next pat purrs. Which of the two happens
depends on when the seconds fall, so the real keyboard can't test it. Here the keys are
all typed at once and each pause is exactly one second.

usage: pet_naps.py HOST_KITCHEN CURIOSITY.meow
       pet_naps.py --replies SERIAL PETS STATUS
           every pat in a real boot got one whole answer. STATUS is how the boot ended; if
           it isn't 0 this logs the conditions and ends the same way.
"""
import os, re, subprocess, sys, tempfile

WAKING, PAT, NAP, LIFE = 4, 7, 4, 4096
PURR = "mochi: prrr"
WORN = "mochi was worn out, and has just woken up again. pet her now"
CATS = r"miso is asleep\ntofu is asleep\nmochi is awake, naps (\d+)\n"

def turns_of(serial):
    """What was typed at each prompt, and everything printed before the next one."""
    return [turn.split("\n", 1) for turn in serial.replace("\r", "").split("curiosity> ")]

def replies(serial, pets):
    """The answer to each pat. Nothing may be missing, doubled or cut short, and then the
    prompt still has to answer `cats` and ask for the next line."""
    turns = turns_of(serial)
    first = next((i for i, turn in enumerate(turns) if turn[0] == "pet mochi"), len(turns))
    got, after = turns[first:first+pets], turns[first+pets:first+pets+2]
    for n in range(1, pets+1):
        turn = got[n-1] if n <= len(got) else ["nothing"]
        assert turn in (["pet mochi", PURR+"\n"], ["pet mochi", WORN+"\n"]), f"pat {n} got {turn}"
    assert len(after) == 2 and after[0][0] == "cats" and re.fullmatch(CATS, after[0][1]) \
        and after[1][0] == "quit", f"after {pets} pats the prompt should answer cats, then take quit: {after}"
    return [turn[1] == PURR+"\n" for turn in got]

def naps_taken(serial):
    """The count in the prompt's whole answer to `cats`, or None. Nothing else is asked."""
    answers = [turn[1] for turn in turns_of(serial) if turn[0] == "cats" and len(turn) == 2]
    whole = re.fullmatch(CATS, answers[0]) if len(answers) == 1 else None
    return int(whole[1]) if whole else None

def the_check_can_fail(serial, pets):
    """Each change leaves most of a good transcript in place, and has to be refused."""
    purr, end = f"curiosity> pet mochi\n{PURR}\n", serial.rindex("curiosity> quit")
    for why, bad in {
        "the right answer to another question": serial.replace("curiosity> cats", "curiosity> dogz"),
        "cut off before the nap count": serial[:serial.rindex("naps ")+5],
        "no prompt at the end": serial[:end],
        "one answer lost": serial.replace(purr, "curiosity> pet mochi\n", 1),
        "one lost and one doubled": serial.replace(purr*2, purr+PURR+"\ncuriosity> pet mochi\n", 1),
        "one pat too many": serial.replace(purr, purr*2, 1),
    }.items():
        assert bad != serial, f"nothing changed: {why}"
        try: replies(bad, pets)
        except AssertionError: continue
        raise SystemExit(f"the reply check let this through: {why}")
    stray = "mochi is awake, naps 999\n"
    for why, text, want in (
        ("a stray line after the end", serial+stray, 2),
        ("a stray line before the pats", stray+serial, 2),
        ("the right answer to another question", serial.replace("curiosity> cats", "curiosity> dogz")+stray, None),
        ("cut off in the number", serial[:serial.rindex("naps ")+6], None),
    ):
        assert naps_taken(text) == want, f"naps read as {naps_taken(text)}, not {want}: {why}"

def model(pets, naps):
    """naps[n] seconds pass after pat n."""
    left, purrs = LIFE-WAKING, []
    for n in range(1, pets+1):
        purrs.append(left >= PAT)
        left = left-PAT if left >= PAT else LIFE-WAKING
        for _ in range(naps.get(n, 0)): left = left-NAP if left >= NAP else LIFE-WAKING
    return purrs

def edge(naps, more):
    """The same naps, and `more` of them right where she runs out: after the last pat she
    answers in her first life, or one of the two before it."""
    back, extra = more
    purrs = model(600, naps)
    if all(purrs): return naps            # already worn out in a nap, or never
    last = purrs.index(False)             # the pat before the one that finds her worn out
    at = max(1, last-back)
    return {**naps, at: naps.get(at, 0)+extra}

def boot(kitchen, recipe, pets, naps):
    keys = b"start mochi\n"+b"".join(b"pet mochi\n"+b"\0"*naps.get(n, 0) for n in range(1, pets+1))+b"cats\nquit\n"
    with tempfile.NamedTemporaryFile() as f:
        f.write(keys); f.flush()
        ran = subprocess.run([kitchen, recipe, f.name], capture_output=True, text=True, timeout=10)
    assert ran.returncode == 0, f"exit {ran.returncode} with naps {naps}: {ran.stdout[-400:]!r}"
    assert naps_taken(ran.stdout) == sum(naps.values()), f"naps {naps}, but cats says {naps_taken(ran.stdout)}"
    return replies(ran.stdout, pets)

def main(kitchen, recipe):
    from hypothesis import HealthCheck, given, settings, strategies as st
    # Nobody pauses: 600 pats fit in the kitchen's shared million. Pat 585 finds her
    # worn out, and the next one purrs.
    calm = boot(kitchen, recipe, 600, {})
    assert [n for n, purr in enumerate(calm, 1) if not purr] == [585], "no naps: pat 585 should be the one"
    # Two naps after pat 584: one uses her last 4, and she wears out in the other.
    assert all(boot(kitchen, recipe, 600, {584: 2})), "worn out in a nap, so every pat should purr"
    the_check_can_fail("curiosity> start mochi\nmochi wakes up. lives so far: 1\n"+f"curiosity> pet mochi\n{PURR}\n"*5
        +"curiosity> cats\nmiso is asleep\ntofu is asleep\nmochi is awake, naps 2\ncuriosity> quit\ngoodnight!\n", 5)
    missed = tried = 0
    # Scattered naps almost never land on the few pats where they matter, so half the
    # histories put some there.
    scattered = st.dictionaries(st.integers(1, 600), st.integers(1, 4), max_size=20)
    @settings(max_examples=int(os.environ.get("NAP_EXAMPLES", 200)), deadline=None, database=None,
              derandomize="NAP_RANDOM" not in os.environ, suppress_health_check=[HealthCheck.too_slow])
    @given(st.one_of(scattered, st.builds(edge, scattered, st.tuples(st.integers(0, 2), st.integers(1, 5)))))
    def a_nap_costs_what_it_costs(naps):
        nonlocal missed, tried
        want = model(600, naps); got = boot(kitchen, recipe, 600, naps)
        assert got == want, f"naps {naps}: worn at {[n for n, p in enumerate(got, 1) if not p]}, " \
                            f"wanted {[n for n, p in enumerate(want, 1) if not p]}"
        missed += all(want); tried += 1
    a_nap_costs_what_it_costs()
    assert missed*10 >= tried, f"only {missed} of {tried} histories wore her out in a nap; that's the case this is for"
    print(f"PASS pets and naps: worn out on pat 585, or in a nap after 584; "
          f"{missed} of {tried} random histories wore out in a nap")

if __name__ == "__main__":
    if sys.argv[1] == "--replies":
        path, pets, status = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
        with open(path, errors="replace", newline="") as f: serial = f.read().replace("\r", "")
        naps = naps_taken(serial)
        # Before anything can fail, and on green runs too: naps and load say whether a busy
        # host really makes her nap more.
        print(f"pets: naps {'unknown' if naps is None else naps}, "
              f"host load {os.getloadavg()[0]:.1f} on {os.cpu_count()} CPUs, boot status {status}", flush=True)
        if status: sys.exit(status)
        purrs = replies(serial, pets)
        print(f"PASS pets: {len(purrs)} pats, {len(purrs)} answers, worn out {purrs.count(False)} times")
    else: main(os.path.abspath(sys.argv[1]), sys.argv[2])
