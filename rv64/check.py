"""Compare guest cycles only for order. A cycle isn't a nanosecond."""
from pathlib import Path
import sys

serial, boot, reference = (Path(path).read_bytes() for path in sys.argv[1:])
if not serial.startswith(boot):
    raise SystemExit("boot mismatch")
kinds = "enqueue resume cancel yield fault done".split()
rows = []
last = 0
for row in serial[len(boot):].decode("ascii").splitlines():
    kind, pid, cycle = row.split(":")
    if not kind.startswith("@") or kind[1:] not in "012345" or len(kind) != 2:
        raise SystemExit("invalid event")
    if int(cycle) < last:
        raise SystemExit("cycle counter went backwards")
    last = int(cycle)
    rows.append(f"{kinds[int(kind[1:])]}\t{pid}")
if rows != reference.decode("ascii").splitlines():
    raise SystemExit("event order mismatch")
print(f"PASS {len(boot)} boot bytes, {len(rows)} events")
