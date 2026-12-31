"""Exercise the built CLI only, with the bundled Julia boot and synthetic programs."""
import json
from pathlib import Path
import subprocess
import sys

if not __debug__:
    raise RuntimeError("test assertions must be enabled")
work = Path(sys.argv[1]).resolve()
julia = Path("MEOW/julia.meow")
boot = Path("MEOW/boot.txt").read_bytes()


def run(*args, reject=False):
    proc = subprocess.run([work / "meow", *args], capture_output=True, timeout=10)
    if reject:
        assert proc.returncode > 0, (args, proc.returncode, proc.stderr)
        assert not proc.stdout, (args, "unexpected stdout", proc.stdout)
        assert proc.stderr.strip() and b"Julia Child OS" not in proc.stderr, (args, proc.stderr)
    else:
        assert proc.returncode == 0, (args, proc.returncode, proc.stderr)
    return proc


def assemble(name, program):
    src = work / (name + ".masm")
    src.write_text(program, encoding="utf-8")
    out = work / (name + ".meow")
    out.write_bytes(run("-a", src).stdout)
    return out


def check_program(path):
    compiled = run("-a", path.with_suffix(".masm")).stdout
    assert compiled and compiled == path.read_bytes(), path
    listing = run("-d", path).stdout
    assert listing.strip(), path
    rebuilt = assemble("roundtrip", listing.decode("utf-8"))
    # Blank lines are not present in disassembly.
    assert rebuilt.read_bytes().splitlines() == [r for r in compiled.splitlines() if r.strip()], path


check_program(julia)
assert run(julia).stdout == boot
wait = Path("probes/wait.meow")
resume = Path("probes/resume.meow")
for probe in (wait, resume):
    check_program(probe)

# Ari's reference projection, dropping machine-dependent timestamps.
expected = []
for line in Path("tests/julia.tsv").read_text(encoding="ascii").splitlines():
    event, pid = line.split("\t")
    expected.append((event, int(pid)))
assert len(expected) == 26
trace = run("trace", julia, wait)
assert trace.stderr == boot, trace.stderr
events = [json.loads(line) for line in trace.stdout.splitlines()]
assert all(type(e["pid"]) is int for e in events)
times = [e["t_ns"] for e in events]
assert all(type(t) is int and t >= 0 for t in times) and times == sorted(times)
actual = [(e["event"], e["pid"]) for e in events]
assert actual == expected, actual

stats = json.loads(run("stats", julia, wait).stdout)
assert stats["counts"] == [9, 8, 1, 5, 1, 2], stats
assert stats["waiting"] == 0 and stats["lost"] == 0, stats
assert isinstance(stats["buckets"], list)
assert all(type(n) is int and n >= 0 for n in stats["buckets"]), stats
assert sum(stats["buckets"]) == 8, stats

# bpfel: load event kind, assume true, skip the false assignment if kind==1, exit.
raw = run("bpf", resume).stdout
assert len(raw) == 40 and raw == bytes.fromhex("""
    61 12 00 00 00 00 00 00
    b7 00 00 00 01 00 00 00
    15 02 01 00 01 00 00 00
    b7 00 00 00 00 00 00 00
    95 00 00 00 00 00 00 00
"""), raw.hex()
run("bpf", wait, reject=True)
run("bpf", assemble("bad-bpf", "sys9\nnum 1\neq\nret\ndrop\n"), reject=True)

# A zero-event workload must not hide an invalid probe. Marker detects execution.
marker = assemble("marker", 'text "Julia Child OS"\nsay\nret\n')
assert run(marker).stdout == b"Julia Child OS\n"
for name, program in {
    "backedge": "label 1\nsys9\nunless 1\nret\n",
    "branch-underflow": "sys9\nunless 1\nret\nlabel 1\ndrop\nret\n",
    "yield": "yield\nret\n",
    "falloff": "num 1\ndrop\n",
}.items():
    bad = assemble(name, program)
    for mode in ("trace", "stats"):
        rejected = run(mode, marker, bad, reject=True)
        assert b"invalid probe" in rejected.stderr, rejected.stderr

print("PASS CLI: boot, round trips, 26 scheduler events, wait stats, bpfel bytes, verifier refusals")
