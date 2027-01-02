"""What may happen to a device request, and a disk that misbehaves. Every order of events is tried.

🦋's three lifecycles: what a caller is owed, who may still touch the buffer, and the disk that all
requests share. There is no driver yet. This is the design, and the referee for one later:
steps(state) is everything that may happen next, and wrong(before, after) names a broken promise.

A request is (caller, buffer, truth, effect). truth is what the disk is doing, which the driver can't see:
  "-" never handed over, "has" it may still touch the buffer, "posted" or "error" it says it's done, "gone" it was reset.
effect is 1 once the disk has done the work. A write that Failed or TimedOut may still have happened. Only Withdrawn says it didn't.

usage: device_requests.py [REQUESTS]
"""
import sys
from collections import deque

RULES = {
    "mark first": "a request is marked Published before the disk can see it",
    "freeze": "nothing is published or handed over unless the disk is Online",
    "reset drains": "a reset or a dead disk answers every published request, and drains it",
    "unpublished reclaim": "a buffer that was never published goes back once its caller has any answer",
    "settle first": "Quiescent waits until no buffer is Published or Draining",
    "still wanted": "nothing is published for a caller who already has an answer",
    "timer stops": "once a result is recorded, the caller can't time out, even if she gets it later",
    "driver death": "when the driver dies, its replacement starts with a reset",
}
ALL = frozenset(RULES)
DRIVEN = ("Online", "Recovering", "Resetting", "Quiescent", "Initializing")

def start(n): return (("Pending", "Reserved", "-", 0),)*n, "Online"

def steps(state, rules=ALL):
    """-> [(who, what, next state)]. The disk does its steps if it likes. The system can be relied on for the rest."""
    requests, disk = state
    out = []
    def request(who, what, i, *new):
        out.append((who, f"{chr(65+i)} {what}", (requests[:i]+(new,)+requests[i+1:], disk)))
    def device(who, what, to, now=requests): out.append((who, what, (now, to)))
    driver = disk in DRIVEN or disk == "Offline"
    for i, (caller, buffer, truth, effect) in enumerate(requests):
        rest = truth, effect
        if caller == "Pending":
            request("system", "dies", i, "Abandoned", buffer, *rest)
            if buffer != "Completed" or "timer stops" not in rules: request("system", "times out", i, "TimedOut", buffer, *rest)
        if not driver: continue
        # What the caller is owed: one answer.
        if caller == "Pending" and buffer == "Reserved":
            request("system", "is withdrawn", i, "Withdrawn", buffer, *rest)
        if caller == "Pending" and buffer == "Published" and disk in ("Quiescent", "Offline"):
            request("system", "is told the outcome is unknown", i, "OutcomeUnknown", buffer, *rest)
        # Who may still touch the buffer.
        if disk == "Online" or "freeze" not in rules:
            wanted = caller == "Pending" or "still wanted" not in rules
            if buffer == "Reserved" and wanted and ("mark first" in rules or truth != "-"): request("system", "is marked published", i, caller, "Published", *rest)
            if truth == "-" and (buffer == "Published" if "mark first" in rules else buffer == "Reserved" and wanted):
                request("system", "is handed to the disk", i, caller, buffer, "has", effect)
        if buffer == "Reserved" and (caller in ("Withdrawn", "Abandoned") or "unpublished reclaim" in rules and caller != "Pending"):
            request("system", "gives back a buffer nobody published", i, caller, "Reclaimed", *rest)
        if buffer == "Published":
            if truth in ("posted", "error"): request("system", "is seen to complete", i, caller, "Completed", *rest)
            if caller in ("TimedOut", "Abandoned") or "reset drains" in rules and caller == "OutcomeUnknown":
                request("system", "starts draining", i, caller, "Draining", *rest)
        if buffer == "Completed":
            if caller == "Pending": request("system", "gets the result", i, "Failed" if truth == "error" else "Succeeded", "Delivered", *rest)
            else: request("system", "has the result thrown away", i, caller, "Reclaimed", *rest)
        if buffer == "Delivered": request("system", "gives back the buffer", i, caller, "Reclaimed", *rest)
        if buffer == "Draining":
            if truth in ("posted", "error"): request("system", "completes late", i, caller, "Reclaimed", *rest)
            if disk == "Quiescent": request("system", "has a quiet disk, and gives back the buffer", i, caller, "Reclaimed", *rest)
            if disk == "Offline": request("system", "has its buffer quarantined", i, caller, "Quarantined", *rest)
    for i, (caller, buffer, truth, effect) in enumerate(requests):
        if truth != "has": continue
        if not effect: request("disk", "is done, and the disk never says so", i, caller, buffer, truth, 1)
        request("disk", "is done, and the disk says so", i, caller, buffer, "posted", 1)
        request("disk", "fails", i, caller, buffer, "error", effect)
    if disk in DRIVEN: device("disk", "the driver dies", "Undriven")
    if disk == "Undriven" and "driver death" in rules: device("system", "a new driver takes over", "Recovering")
    if disk == "Online" and any(buffer == "Draining" for _, buffer, _, _ in requests): device("system", "a drain takes too long", "Recovering")
    if disk == "Recovering": device("system", "the disk is told to reset", "Resetting")
    if disk == "Resetting":
        device("disk", "the disk confirms the reset", "Quiescent",
               # What the driver has already seen, it keeps. The rest of the queue is wiped.
               tuple((c, b, "gone" if t != "-" and b in ("Reserved", "Published", "Draining") else t, e) for c, b, t, e in requests))
        device("system", "the reset takes too long", "Offline")
    if disk == "Quiescent" and ("settle first" not in rules or not any(b in ("Published", "Draining") for _, b, _, _ in requests)):
        device("system", "the disk is set up again", "Initializing")
    if disk == "Initializing":
        device("system", "the disk is back", "Online")
        device("system", "the disk won't start", "Offline")
    return out

def wrong(before, after):
    """The promise this step breaks, or None."""
    for (caller, buffer, truth, _), (now, moved, shown, _) in zip(before[0], after[0]):
        if caller != "Pending" and now != caller: return "a caller got a second answer"
        if caller != "Pending" and (buffer, truth) == ("Reserved", "-") and (moved == "Published" or shown != "-"):
            return "work was started for a caller who already had her answer"
        if buffer == "Completed" and now == "TimedOut" != caller: return "a result was there, and the caller was told she timed out"
    requests, disk = after
    for caller, buffer, truth, effect in requests:
        if buffer == "Reclaimed" and truth == "has": return "a buffer went back while the disk may still write to it"
        if caller == "Withdrawn" and (truth != "-" or effect): return "a caller was told it never happened, and the disk has it"
        if caller == "Succeeded" and not effect: return "a caller was told it worked, and it didn't"
        if buffer in ("Published", "Draining") and truth == "gone" and disk == "Online":
            return "the disk is back, and a buffer waits for an answer the reset wiped out"

def settled(state): return all(c != "Pending" and b in ("Reclaimed", "Quarantined") for c, b, _, _ in state[0])

def explore(n, rules=ALL):
    """-> how many states there are, and the shortest way to each kind of trouble."""
    came, queue, trouble, before = {start(n): None}, deque([start(n)]), {}, {}
    def story(state):
        said = []
        while came[state]: state, what = came[state]; said.append(what)
        return said[::-1]
    while queue:
        state = queue.popleft()
        for who, what, after in steps(state, rules):
            # With more than two, only count each mix of requests once. The letters in a story then change hands.
            why = wrong(state, after)
            if why and why not in trouble: trouble[why] = story(state)+[what]
            if n > 2: after = tuple(sorted(after[0])), after[1]
            if who == "system": before.setdefault(after, []).append(state)
            if after not in came: came[after] = state, what; queue.append(after)
    # Every caller must get an answer and every buffer an end, even if the disk never does another thing.
    fine = {state for state in came if settled(state)}
    queue = deque(fine)
    while queue:
        for state in before.get(queue.popleft(), []):
            if state not in fine: fine.add(state); queue.append(state)
    for state in came:
        if state not in fine: trouble["stuck for good, if the disk does nothing more"] = story(state); break
    return len(came), trouble

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    states, trouble = explore(n)
    assert not trouble, trouble
    # None of the rules is padding: without any one of them, a promise breaks.
    for rule, means in RULES.items():
        _, trouble = explore(min(n, 2), ALL-{rule})
        assert trouble, f"{rule} isn't needed"
        why, how = min(trouble.items(), key=lambda t: len(t[1]))
        print(f"{rule}: {means}.\n    Without it, {why}: {', '.join(how)}.")
    print(f"PASS device requests: {n} at once, {states} states, and no promise broken")
