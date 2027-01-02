"""Sleeping cat (#110): two fake devices share two frames, not one buffer per request.

Run with python3 -B rv64/sleeping_cat.py. This is a model, not a driver test.
device_requests checks all orders for fixed requests. Here we follow just its
successful read path, but reuse actual storage and keep old tickets across loans.
"""
from dataclasses import dataclass
from itertools import count

from device_requests import start, steps, wrong


def advance(state, buffer, truth):
    """Follow a single request on its own device, checking each edge against #110."""
    after, = [s for _, _, s in steps(state)
              if s[1] == "Online" and s[0][0][1:3] == (buffer, truth)]
    assert wrong(state, after) is None, (state, after)
    return after


@dataclass
class Loan:
    owner: tuple                 # task slot, life generation
    frame: bytearray
    length: int
    state: tuple

    def delivered_to(self, owner):
        return self.owner == owner and self.state[0][0][1] == "Delivered"


class Pool:
    def __init__(self):
        self.free = [bytearray(2048) for _ in range(2)]
        self.live = {}
        self.tickets = count(1)

    def submit(self, owner, prefix=b""):
        """The device can write part of the read before posting a completion."""
        if not self.free or len(prefix) > len(self.free[-1]):
            return None
        state = advance(start(1), "Published", "-")
        state = advance(state, "Published", "has")
        frame = self.free.pop()
        frame[:len(prefix)] = prefix
        ticket = next(self.tickets)
        self.live[ticket] = Loan(owner, frame, len(prefix), state)
        return ticket

    def complete(self, ticket, tail):
        loan = self.live.get(ticket)
        if not loan or loan.state[0][0][2] != "has":
            return False
        end = loan.length + len(tail)
        if end > len(loan.frame):
            return False
        loan.frame[loan.length:end] = tail
        loan.length = end
        loan.state = advance(loan.state, "Published", "posted")
        loan.state = advance(loan.state, "Completed", "posted")
        loan.state = advance(loan.state, "Delivered", "posted")
        return True

    def read(self, owner, ticket):
        loan = self.live.get(ticket)
        if loan and loan.delivered_to(owner):
            return bytes(loan.frame[:loan.length])

    def release(self, owner, ticket):
        loan = self.live.get(ticket)
        if not loan or not loan.delivered_to(owner):
            return False
        loan.state = advance(loan.state, "Reclaimed", "posted")
        self.free.append(self.live.pop(ticket).frame)
        return True


def sleeping_cat():
    pool = Pool()
    files, network, stranger = (1, 1), (2, 1), (2, 2)
    original = tuple(pool.free)
    assert original[0] is not original[1]
    assert pool.submit(files, bytes(2049)) is None
    note = pool.submit(files, b"tea: ")
    assert note is not None
    assert pool.read(files, note) is None and not pool.release(files, note)
    seen = {note}
    old = None
    for i in range(1000):
        ticket = pool.submit(network)
        assert ticket is not None and ticket not in seen
        seen.add(ticket)
        assert pool.live[note].frame is not pool.live[ticket].frame
        assert pool.submit(network) is None
        assert not pool.complete(ticket, bytes(2049))
        if old is not None:
            assert not pool.complete(old, b"late")
        # Leave the old tail in RAM. A short loan must expose only its own bytes.
        packet = i.to_bytes(2, "big") + (b"x" * 1512 if i % 2 == 0 else b"")
        assert pool.complete(ticket, packet)
        assert not pool.complete(ticket, b"duplicate")
        assert pool.submit(network) is None
        if old is not None:
            assert pool.read(network, old) is None and not pool.release(network, old)
        for other in (files, stranger):
            assert pool.read(other, ticket) is None and not pool.release(other, ticket)
        assert pool.read(network, ticket) == packet, i
        assert pool.release(network, ticket) and not pool.release(network, ticket)
        assert len(pool.free) == 1
        old = ticket

    assert pool.complete(note, b"5 minutes")
    assert pool.read(files, note) == b"tea: 5 minutes"
    assert pool.release(files, note)
    assert not pool.live and sorted(map(id, pool.free)) == sorted(map(id, original))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("sleeping_cat.py requires Python assertions")
    sleeping_cat()
    print("PASS sleeping cat: 1000 packet loans, one intact disk read, both frames returned")
