"""Check MEOW lookup tickets against two independent dictionaries."""
from itertools import zip_longest
from pathlib import Path
import random
import subprocess
import sys

meow, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
rng = random.Random(517)
LAST = 2**31 - 1


def number(n):
    if n == -LAST - 1:
        return ["num 0", f"num {LAST}", "sub", "num 1", "sub"]
    return [f"num {n}"] if n >= 0 else ["num 0", f"num {-n}", "sub"]


def check(capacity):
    limits = [capacity, 2]
    live = [{}, {}]
    issued = [0, 0]
    code = ['adopt "slots"']
    expected = []
    for bad in (-LAST - 1, 0, 17, LAST):
        code.extend([*number(bad), "call slots.new", "say"])
        expected.append(0)
    for slot, limit in enumerate(limits):
        code.extend([f"num {limit}", "call slots.new", f"store {slot}"])

    def step(slot, op, arg):
        table = live[slot]
        if op == "insert":
            ok = len(table) < limits[slot] and issued[slot] < LAST
            if ok:
                issued[slot] += 1
                table[issued[slot]] = arg
            result = issued[slot] if ok else 0
        else:
            ok = arg in table
            result = table.get(arg, 0)
            if ok and op == "remove":
                del table[arg]
        code.extend([f"load {slot}", *number(arg), f"call slots.{op}", "say", "say",
                     f"load {slot}", "call slots.count", "say"])
        expected.extend([int(ok), result, len(table)])

    step(0, "get", 1)
    step(1, "insert", -7)
    for n in range(capacity + 1):
        step(0, "insert", n)
    step(0, "get", 1)
    step(1, "get", 1)
    for bad in (-LAST - 1, -1, 0, capacity + 1, LAST):
        step(0, "remove", bad)
    step(0, "remove", 1)
    step(0, "insert", -LAST - 1)
    step(0, "remove", 1)
    step(0, "get", 1)
    step(0, "get", capacity + 1)
    for _ in range(80):
        slot = rng.randrange(2)
        if not live[slot] or rng.randrange(3) == 0:
            step(slot, "insert", rng.choice([0, -1, 42, LAST]))
        else:
            ticket = rng.choice([*live[slot], rng.randint(1, issued[slot] + 1)])
            step(slot, rng.choice(["remove", "get"]), ticket)
    for slot, table in enumerate(live):
        for ticket in sorted(table, reverse=True):
            step(slot, "remove", ticket)

    # White-box seed: issue the last two tickets, then free just one slot.
    issued[1] = LAST - 2
    code.extend(["load 1", "num 1", f"num {LAST - 2}", "put"])
    step(1, "insert", 8)
    step(1, "insert", 9)
    step(1, "remove", LAST - 1)
    step(1, "insert", 10)
    step(1, "get", LAST)
    step(1, "remove", LAST)
    step(1, "insert", 11)

    source = work / "exercise-slots.masm"
    image = work / "slots.meow"
    source.write_text("\n".join([*code, "ret", ""]))
    image.write_bytes(subprocess.check_output([meow, "-a", source, "MEOW/lib"], timeout=10))
    actual = subprocess.check_output([meow, image], timeout=10).decode().splitlines()
    for line, (want, got) in enumerate(zip_longest(map(str, expected), actual), 1):
        if want != got:
            raise AssertionError(f"capacity {capacity}, line {line}: expected {want}, got {got}")
    if capacity == 16:  # Keep the largest case for the RV64 kitchen and AOT.
        (work / "slots.expected").write_text("".join(f"{n}\n" for n in expected))


for capacity in range(1, 17):
    check(capacity)

# A real record recycled across two generations; exercise object-valued payloads.
record = work / "slots-record.meow"
record.write_bytes(subprocess.check_output(
    [meow, "-a", "tests/adopt/lookup.masm", "MEOW/lib"], timeout=10))
expected_record = b"8\n9\n"
(work / "slots-record.expected").write_bytes(expected_record)
if subprocess.check_output([meow, record], timeout=10) != expected_record:
    raise AssertionError("stale reply changed the replacement record")
print("PASS slots: capacity, stale tickets, independent tables and exhaustion")
