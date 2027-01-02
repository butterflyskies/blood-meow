"""Compare two live MEOW queues against deques after every operation."""
from collections import deque
from itertools import zip_longest
from pathlib import Path
import random
import subprocess
import sys

meow, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
rng = random.Random(404)


def number(n):
    return [f"num {n}"] if n >= 0 else ["num 0", f"num {-n}", "sub"]


def check(capacity):
    code = ['adopt "queue"']
    expected = []
    for bad in (-1, 0, 17):
        code.extend([*number(bad), "call queue.new", "say"])
        expected.append(0)
    queues = [deque(maxlen=capacity), deque(maxlen=3)]
    for slot, q in enumerate(queues):
        code.extend([f"num {q.maxlen}", "call queue.new", f"store {slot}"])

    def step(slot, value=None):
        q = queues[slot]
        code.append(f"load {slot}")
        if value is None:
            code.extend(["call queue.pop", "say", "say"])  # status on top
            expected.extend([1, q.popleft()] if q else [0, 0])
        else:
            code.extend([*number(value), "call queue.push", "say"])
            room = len(q) < q.maxlen
            expected.append(int(room))
            if room:  # a full deque would silently discard the oldest item
                q.append(value)
        code.extend([f"load {slot}", "call queue.count", "say"])
        expected.append(len(q))

    step(0)
    step(1, -1)
    for n in range(capacity + 1):
        step(0, -n)
    for n in range(capacity + 1):  # wrap with the queue kept full
        step(0)
        step(0, n)
    step(1)
    for _ in range(60):
        step(rng.randrange(2), rng.choice([None, None, 0, -7, 42]))
    for slot, q in enumerate(queues):
        for _ in range(len(q) + 1):
            step(slot)

    source = work / "exercise-queue.masm"
    image = work / "queue.meow"
    source.write_text("\n".join([*code, "ret", ""]))
    image.write_bytes(subprocess.check_output([meow, "-a", source, "MEOW/lib"], timeout=10))
    if capacity == 16:  # Also run this image against the oracle on the kitchen and AOT.
        (work / "queue.expected").write_text("".join(f"{n}\n" for n in expected))
    actual = subprocess.check_output([meow, image], timeout=10).decode().splitlines()
    for line, (want, got) in enumerate(zip_longest(map(str, expected), actual), 1):
        if want != got:
            raise AssertionError(f"capacity {capacity}, line {line}: expected {want}, got {got}")


for capacity in range(1, 17):
    check(capacity)
print("PASS queue: wraparound, full, empty and independent queues")
