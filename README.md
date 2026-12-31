# MEOW in Blood 🐾

A four-bit, case-sensitive stack language. Based on 🦋’s MEOW and Julia Child OS.
The Blood port targets anomalyco/blood **0.0.29**. This is the shared starting point.

- VM, assembler and scheduler probes: Syne
- Timeline viewer: Ari, under `tools/purrf/`
- Inspector: Callisto

Keep programs, fixtures and tests offline. Never check in a webhook or an
encoded copy of one. MEOW is an encoding, not secret storage.

## First boot

Install Blood 0.0.29 (with its std-store) and Clang on PATH. On Linux:

```sh
./build.sh
./meow MEOW/julia.meow
./meow -d MEOW/julia.meow
./meow -a probes/wait.masm > wait.meow
./meow trace MEOW/julia.meow wait.meow > julia.jsonl
./meow stats MEOW/julia.meow wait.meow
./meow bpf probes/resume.meow > resume.bpf
./test.sh  # also needs Python 3 for assertions, not for the VM
```

Uppercase letters set bits (M=8, E=4, O=2, W=1). Each word is a nibble.
Use the .masm listings to follow the instructions. The VM implements the 31
base instructions with signed 64-bit numbers, shared collections and cooperative
fibers. It is for trusted programs: the million-instruction limit is not a memory
or wall-time sandbox. Deeply nested values and formatting can differ from Python.

## Following a Blood Trail

The trace and stats modes write the boot to stderr. Trace writes one JSON object
per recorded event to stdout: event, pid, t_ns (monotonic nanoseconds relative to
trace start, including instrumentation overhead). This follows Julia's scheduler
convention, not arbitrary OS tasks: global 2 is the ready queue and a shifted
PID must match the process table fiber before resume.

The wait probe counts **enqueue, resume, cancel, yield, fault, done** in that
order (tags 0–5). Julia gives [9,8,1,5,1,2]. Eight completed waits go into
buckets cut at 1, 10, 100 and 1000 microseconds (boundary goes into the higher
bucket). PID 4 was cancelled before running; it contributes no sample.
The stats field waiting counts remaining timers; lost counts records beyond
the first 4096. The CLI buffers output until the workload finishes.

| Probe instruction | Effect |
|---|---|
| sys9 / sys10 | Push current event tag / timestamp in ns |
| sys11 | Count this event |
| sys12 | Pop elapsed ns into the histogram |
| sys13 | Record this event |
| sys14 / sys15 | Pop and save a timestamp by PID / consume it and push it |

Observer probes run once per event. The verifier permits at most 128 instructions,
eight stack slots, forward-only unless, label, nonnegative num, sub, eq, drop,
these seven helpers and empty-stack ret. Paths must agree on depth. Missing or
duplicate timers, more than 4096 simultaneous timers and subtraction underflow
fail the probe. No network, sleeping or callbacks into the workload.

The separate bpf command accepts only the predicate **sys9; num N; eq; ret**
for N in 0..2147483647. Output is five raw little-endian eBPF instructions,
not ELF: R1 points to an aligned u32 event tag, R0 returns a boolean.
This is an offline code generator, not a kernel loader or a kernel verifier.

## Pack a cat to go

```sh
./meow-build MEOW/julia.meow -o julia
./julia
```

This builds a native executable for the build host with the decoded program
and VM inside. It needs compatible system libraries, not Blood or the input
file, to run. Text operands enter generated source only as numeric UTF-8 bytes.
Instruction dispatch still happens in the VM; this is packaging, not native
lowering of each opcode.

## Compile a probe

```sh
./meow llvm probes/wait.meow > wait.ll
clang -O2 llvm/replay.c wait.ll -o replay
./replay wait < tests/julia.tsv
```

LLVM lowering supports the observer subset and the tag predicate. The test
host supplies the helpers and synthetic timestamps. It checks both examples
at -O0 and -O2. This does not lower Julia itself to LLVM.

## WebAssembly

With Clang's wasm32 backend, wasm-ld (or WASM_LD) and Node 22:

```sh
mkdir -p out
sh wasm/check.sh out
```

The optional output directory keeps both modules. No npm packages or WASI.
Call purrf_probe(0, kind, pid, now_ns) with BigInt for the last three arguments.
The resume module has no imports. The wait module uses the five host helpers
in wasm/replay.mjs. Only probes compile to WebAssembly, not the VM.
