# Blood Meow reference

[Back to the quickstart](README.md)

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
System calls start `MEOW MEOW`: one more nibble names `sys0` to `sys15`,
and two more name `sys16` to `sys255`, high nibble first and never zero.
The first four-word calls are the RV64 mailbox calls below. Every tool refuses
a call it doesn't know.

The format is written down once, in [parser/meow.grammar](parser/meow.grammar).
`parser/grammar.awk` compiles it into a table, and both the Blood reader and the
RV64 loader walk that table. The page in `tools/door` still has its own reader,
checked against the Blood one. Words are separated by spaces or tabs, and lines
end with LF, CR or CR LF. Any other byte is refused. After changing the grammar,
remake the checked-in C table (`tests/grammar.py` fails until you do):

```sh
awk -v lang=c -f parser/grammar.awk parser/meow.grammar > rv64/grammar.h
```

Use the .masm listings to follow the instructions. The VM implements the 31
base instructions with signed 64-bit numbers, shared collections and cooperative
fibers. It is for trusted programs: the million-instruction limit is not a memory
or wall-time sandbox. Printing, comparing and searching also spend a separate work
limit, so one instruction can't walk a nested value forever. Deeply nested values and formatting can differ from Python.

## Naming system calls

Use `yield_value` to send a value to the parent and wait; use `resume_with`
to resume a child with a value. The [memories child](MEOW/memories.masm)
and [its parent](MEOW/grants-root.masm) use these names and `give`
(`sys41`) to transfer a file. The cartridges are identical with either spelling.

The [syscall table](parser/syscalls.tsv) is the vocabulary for both assembly
and named disassembly. Each row gives a decimal number, its workload name
and its probe name. A dash means there is no alias in that column. The build
compiles the table into Blood with awk; the executable needs no sidecar file.

```sh
./meow -d --workload MEOW/clock.meow     # ticks reads the clock
./meow -d --probe probes/wait.meow       # event_tag reads the current event
./meow -d --probe probes/wait.meow > wait.masm
./meow -a --probe wait.masm > wait.meow
```

`record_enqueue`, `record_cancel`, `record_sleep` and `record_wake` report PID
transitions. They do not schedule a task or wait. Use `idle` to wait for a deadline.

Both `ticks` and `event_tag` encode `sys9`. The bytes carry no role.
Choose the mode for the program you mean to read or write:

- `-a` defaults to `--workload`. In `--probe`, a workload name such as
  `ticks` is an error. Likewise `event_tag` is an error in a workload.
  Both modes accept `sys0` through `sys255`, including unassigned numbers.
  Naming a call doesn't enable it on a particular machine or grant permission.
- Plain `-d` keeps its original output: `emit`, `lt`, `bytes`, otherwise
  `sysN` for system calls. The named modes use `sysN` when their column
  has no name. Disassembly omits comments and blank lines.

A MASM line is blank, a whole-line `#` comment, or one instruction. Use
spaces or tabs before an operand. `text` takes a JSON string; `num`, `load`,
`store`, `global`, `save`, `label`, `jump`, `unless` and `call` take a
nonnegative integer. The [label forms](#words-for-labels-and-adopt) also accept
words for `num`, `label`, `jump`, `unless` and `call`. The `adopt` directive takes
a quoted library name. All other instructions, including the names above,
take no inline operand: put their arguments on the stack first.

## Raw output, signed comparison and byte buffers

The hosted VM, RV64 cartridge kitchen and RV64 AOT support three named
workload instructions in the existing four-word encoding (RV64 adds a
fourth and a fifth, `give` and `give_back`, below). Numeric aliases
still assemble; disassembly uses the names. None is a probe helper.

| Instruction | Stack | Example |
| --- | --- | --- |
| `emit` (`sys38`) | integer → nothing | `num 65` then `emit` writes A, not the digits 65 |
| `lt` (`sys39`) | x y → bit | `num 2`, `num 3`, `lt` leaves 1 |
| `bytes` (`sys40`) | n → byte buffer | `num 512`, `bytes` leaves 512 zero bytes |

`emit` writes exactly one raw byte, no newline or UTF-8 conversion.
It faults outside 0..255. Output may now contain NUL and invalid UTF-8.
`lt` returns 1 only when x is strictly less than y, using signed comparison
without subtracting. Both require integers. The existing integer ranges
still apply (64-bit hosted, 32-bit RV64). See [the byte sweep](tests/bytes-lt.masm).

`bytes` makes a zeroed buffer of n bytes, n in 1..1024; any other size
faults. The usual collection instructions work on it: `get` gives 0..255,
`put` (the "set") takes an integer 0..255 and faults on anything else, and
`size` gives n. Indices follow vectors, negative ones included, with the
same `list index out of range` fault. The size is fixed, so `append`,
`shift`, `remove` and `delete` fault.
On the hosted VM only, a buffer is always true (n ≥ 1), two buffers are
equal when they have the same length and bytes, `show` prints
`bytes[0, 255, ...]`, and a buffer cannot be a map key. On RV64 a buffer
is a handle, as vectors are, outside the portable integer subset (see the
profile notes under the RV64 section): the kitchen faults at `eq` on any
non-integer operand, a buffer included; AOT compares handles, so the same
buffer gives 1 and two different buffers give 0. On both, `unless` faults
on a buffer (it requires an integer), `show` prints the handle as a signed
integer, and a buffer used as a map key is a raw table key outside the
portable integer-key subset. See [the test](tests/buffers.masm).

**Giving bytes to a worker (RV64 only).** `fiber buffer offset len give`
(`sys41`) lets the root copy `len` bytes of her own buffer, from
`offset`, into a new buffer in an isolated worker's own pool, and resume
her with its handle as the value of her pending `sys20`. It is `sys21`
with a fresh buffer in place of an integer: the statuses are the same
(2, 3, 1, 0, or diagnostic -1). It is a copy: later changes by either
side are not seen by the other. The buffer belongs to her pool (4 per
pool). It is freed when she gives it back or ends.

It refuses with **-2** (not 0, which already means she finished), resumes
no one and allocates nothing when: the handle is of an earlier life, she
is not an isolated worker, she is not waiting in `sys20` (never run,
plain `yield`, or cut by a slice), `len` is outside 1..1024, `offset` is
negative, the span passes the end of the root's buffer, or her pool is
full. A worker calling `give` faults. A non-fiber or the root's invalid
buffer faults the root, as for `sys21`. The hosted VM has no `sys20`, so it
refuses `give` as an unsupported system instruction. See
[the test](tests/give.masm).

**Giving a buffer back (RV64 only).** `buffer give_back` (`sys45`) frees
one of the caller's own buffers, not only the newest. Her next `bytes`, or
the root's next `give` to her, can use the place, so one life can read any
number of sectors. Every copy of that handle is dead from then on, even
after the place is filled again: using one, or giving it back twice, faults
with `byte buffer was given back`. Her other buffers don't move. Anything
that isn't a buffer of her own pool faults, as it does for `get`. See
[the test](tests/give-back.masm).

## Words for labels, and `adopt`

A label can be a word: `label loop`, `jump loop`, `unless done`, `call twice`.
`num child` pushes a label's number for `fiber` or `sys2`. Words start with a lowercase ASCII
letter or `_`; later characters can also be digits. Numbered labels still work, in the same recipe.

`adopt "bytes"` brings in a library, `bytes.masm`:

```sh
./meow -a out/mine.masm MEOW/lib > out/mine.meow
```

```text
adopt "bytes"
num 2
bytes
num 0
call bytes.u16le
say
ret
```

The assembler looks beside the recipe first, then in the directory after it
(the current directory if you leave it out). It puts each library into the
program once, after the recipe, however many files adopt it. The kitchen and
the hosted VM see ordinary numbered MEOW and need nothing new.

To write a library, start the file with a label and follow these rules:

- **Shared labels** carry the library's name: `label bytes.u16le`. Anyone who
  adopts the library can call them.
- **Other labels are private.** Two libraries can both have a `loop`.
- **Labels are words,** never numbers. The assembler gives each one a number
  above any the recipe uses. To start a `fiber` or `sys2` worker at one, write
  `num child`. Don't guess its number: that isn't checked.
- **Use `store` and `load`,** which are fresh in every `call`. Numbered globals
  belong to the recipe, so `save` and `global` are refused.
- **End with `ret`, `fail` or `jump`.** So must a recipe that adopts something.

A library counts toward the program's instruction limit, used or not. `@line`
and fault messages count lines of the assembled `.meow`, which has the
libraries after the recipe and no comment or `adopt` lines. `meow -a` names the
file and line when something is wrong with a library or a label.

[`queue`](MEOW/lib/README.md) is a bounded FIFO. Push reports full without
overwriting; pop returns a separate success flag so zero is a valid value.

[`slots`](MEOW/lib/README.md#lookup-tickets) matches replies to a bounded set
of live records. Tickets are local to one table and never reused in it.

[`bytes`](MEOW/lib/bytes.masm) reads numbers and runs of bytes from a buffer.
Offsets count from 0. Running past the end faults as `get` does, and so does an
offset or a count below 0.

| Call | Stack |
| --- | --- |
| `bytes.u16le` | buffer offset → number, low byte first |
| `bytes.u32le` | buffer offset → low high: two 16-bit halves, high on top |
| `bytes.u16be` | buffer offset → number, high byte first (network order) |
| `bytes.u32be` | buffer offset → low high: high half first in the buffer, high on top of the stack |
| `bytes.same` | a a_offset b b_offset n → 1 if the n bytes match, else 0 |
| `bytes.match` | buffer offset text → 1 if the text's bytes are there, else 0 (RV64) |

For example, reading `80 01 FF FF` with `bytes.u32be` and calling `say` twice
prints 32769 then 65535. Each half fits in a signed 32-bit integer.
Check that a packet contains the whole field before reading it: these
helpers fault on a short buffer, just like their little-endian counterparts.

[`fat16`](MEOW/lib/fat16.masm) adopts `bytes`. In the RV64 disk kitchen,
the root can read a regular file of at most one sector:

```text
adopt "fat16"
num 512
bytes
store 0
load 0
text "2026    TXT"
call fat16.read
say
ret
```

`fat16.read` takes the caller's 512-byte buffer and an exact 11-byte
short name (uppercase, space-padded, no dot). It returns the byte count
0..512, -1 for no match, -2 for an invalid name length, unsupported
geometry, malformed entry/chain or I/O failure, or -3 for a declared
length above 512 (without walking that chain). Only the first count
bytes are file data. The rest, or the entire buffer on failure, is
scratch. Reuse the same buffer on the next call.

Like [the scenic reader](MEOW/scenic.masm), this reads the fixed root
of a small FAT16 superfloppy with 512-byte sectors, one sector per
cluster, a 16-bit sector count, one or two FATs (reads the first),
and up to 512 entries in whole root sectors. Empty files must have
start cluster zero. The library does not validate file contents.

`fat16.find` (buffer name count → the same answers) is `fat16.read` for a
task that doesn't ask the disk its size: it takes the sector count. Both get
every sector from the [`sector`](MEOW/lib/sector.masm) library,
`sector.read` and `sector.data` (buffer sector → ok buffer), and the
library copy reads the disk. Because the assembler looks beside the recipe
first, a recipe with its own `sector.masm` beside it swaps in its own way
of getting sectors.

That is how the **file server** works. [`MEOW/files/files.masm`](MEOW/files/files.masm)
is an isolated worker that can't read the disk, so her
[`sector.masm`](MEOW/files/sector.masm) asks root for each sector with
`yield_value`, giving the last one back first. Root starts her with `launch`
(the server's image, the app's image), sets her limits, and calls
[`files.begin`](MEOW/lib/files.masm) (server buffer) and then `files.step`
until the lookup ends with fault requests n. `begin` only sets up and takes
no turn; each `step` gives her one turn, so root rests and counts before each
call. Both leave the lookup's state with 1 on top while she is owed another
turn, or fault requests n and 0 when it is over. Root sends her the sector
count, then answers her words:

| Her word | Root |
| --- | --- |
| 0..65535, a sector | `give`s her a copy. The 36th is refused, and so is any after the file's own sector |
| 65536 + sector, the file's own sector | reads it into its own buffer and answers 1. She never sees it |
| 131072 + n, the answer | n bytes, 0..512, and the file's sector was read exactly when n > 0 |
| -1, -2, -3 | her refusal: not found, bad volume or name, too large |

The lookup answers n, or -1 to -3 as she did. -2 also covers a sector
root can't read, or no disk. -5 means she faulted, and `fault` is then her
diagnostic, for root to keep or retire (otherwise it is 0). -6 means root stopped
her: a 36th sector, a sector after the file's own, 8 cuts in a row without
a word, or anything else. Her life is over when it returns. `requests` is
how many sectors she asked for.
A lookup never needs more than 35: the boot sector, the FAT header, 32
directory sectors and a FAT entry. Root can't check that she picked the
right sector, so a broken server could hand an app another file's bytes.
[The test](rv64/disk/test_files.py) looks files up through the real server
and through servers that break each rule.

[`requests`](MEOW/lib/requests.masm) lets an RV64 root launch images on a
child's behalf. The child sends one word with `yield_value`, `op * 2^24 +
argument`, and the root answers with `resume_with`:

| Word | Root answers |
| --- | --- |
| `1`, role × 2^16 + image: launch | a job ID > 0; 0 refused by the admit table, which also covers an image the archive doesn't have; -2 the role is full or there is no room |
| `2`, job ID: alive? | 1 alive, 0 retired or never issued |
| any other op, or below 0 | 0 |

Job IDs count up from 1 and are never reused in a boot. Children build words
with `requests.launch_word` (role image → word) and `requests.alive_word`
(ID → word), which return 0 for a role outside 0..255 or an image outside
0..65535 rather than pack it. The root keeps a state from `requests.new`
(capacity → state) and calls `requests.answer` (state admit room asker word
→ answer 1, or 0 when the asker's life has ended and she gets nothing),
`requests.handle` (state ID → handle or 0) and `requests.ended` (state ID →
1 or 0) when a job finishes, faults or is killed. `admit` holds pairs
`asker role, role × 2^16 + image`; `room[role]` is how many of that role may
be live. `requests.start` (state room role image → answer) starts a job of
the root's own without an admission check, and answers -1 for an absent image.
[The test](tests/requests/root.masm)
fills both tables from `admit.may` and `admit.room`, generated by
`tools/manifest.py --admit` from [its roles](tests/requests/roles.toml).

### Curiosity's shell, keeper and root

Curiosity is three images. [Root](MEOW/curiosity.masm) is image 0 and holds
everything that needs root: the keys, the clock, the cats' table, the jobs
and the crash reports. [The shell](MEOW/shell.masm) is image 1, an isolated worker
that edits the line and runs the commands. Root starts her with `sys34`, not
as a job, so the first job is still job 1, and gives her the limits of the
`shell` role in [the split's manifest](MEOW/curiosity-split.toml) with `sys43`
before her first turn: no end to her life, and 4,096 instructions a turn.
[The keeper](MEOW/keeper.masm) is image 2, started the same way with the
`keeper` role's limits: she decides when each cat has a turn and what the
shell's cat commands do. [`rv64/curiosity.sh`](rv64/curiosity.sh) builds all
three; pack root first, the shell second and the keeper third. With
`MEOW_DISK=1` it builds for the disk kitchen instead: root's `#disk` lines
look a file app's file up through the file server before `run` launches her,
and `files.meow` goes fourth ([rv64/disk](rv64/disk/README.md), "File apps").
The opt-in disk boot itself is still the one-image prompt,
`MEOW/curiosity-alone.masm`, until the last part of step 5 of #100.

The shell asks root with one word, `op × 2^24 + argument`, through
`yield_value`, and root's answer is the word she goes on with:

| Op and argument | Root answers |
| --- | --- |
| `1`, image: launch it as a job | its job ID; 0 not allowed; -2 as many jobs as the manifest's `job` count (at most three); -3 no job ID left (IDs stop below 2^24) |
| `3`: take a key | the byte, or -1 if none is waiting |
| `4`, 1 if her line is empty: sleep | 0 once a key is waiting; at once if one already is |
| `5`, job ID: kill | 1, or 0 for no such job |
| `6`, cat × 256 + what: a cat (0 mochi, 1 tofu, 2 miso) | what 0, status: 0 asleep, else naps + 1. 1, start: lives so far, 0 if she was awake, or -1 if her new life crashed before its first nap (root says the crash, and she sleeps). 2, pet: 1 prrr, 2 she was worn out and woke again, 0 asleep, or -1 if her new life crashed before its first nap. 3, crash: 1, or 0 asleep. Root hands it to the keeper and gives back her answer, or -2 if she fell over first (interrupted: a new keeper is already there), or -3 if root has given up on her. 768: crash keeper |
| `7`: uptime | seconds |
| `8`, image: run it in front | 1 done, 0 crashed, -1 not allowed |
| `9`, k: the job at place k | its ID, 0 for an empty place, -1 past the last |
| `10`, job ID: its image | the image, or 0 |
| `11`, i: report line i | 1 once root has said it, or 0 past the last |
| `13`: quit | nothing: root ends the boot |
| anything else | 0 |

Root checks each launch and run against `admit.may` from the manifest, so
the shell can only start what the manifest lets her. Root takes every role's
number from the generated `admit.role_NAME`, never from the shell or its own
code, and gives each child her role's limits (`admit.limits`, then `sys43`)
before her first turn: the shell, the cats, jobs and apps in front. Root says the crash
messages and report lines, and wipes and redraws the prompt around a job's
turn, as before the split.

**Keys.** Root keeps up to 16 keys in a queue until the shell takes them.
While the queue is full, keys wait in the UART. She takes with op 3 until she
gets -1, then asks to sleep with op 4. Root looks at the queue as it takes that
request, so a key that came after her -1 still wakes her at once. Nothing is
posted to her, so a full mailbox can't hold a key back. A NUL is a key like
any other.

**In front, and the keyboard.** While an app runs in front (op 8), root
doesn't resume the shell. Being in front doesn't give her the keyboard: only
an app `admit.keys` names (the manifest's `console_input`) gets it, with
`focus`. While she has it, root reads no keys and she reads them with `key`;
when she ends, root takes it back and drops whatever is waiting in the UART
up to the first read that finds nothing, because it was typed for her. Any
other app in front runs while root goes on reading keys into the shell's
queue, as do jobs, which never get the keyboard.

**Root's own instructions.** The kitchen refills root's share only at a real
wait, when the hart sleeps. Keys typed ahead or a long app in front could
keep root from ever sleeping, so root counts every turn it gives the shell,
an app in front (a `give` included), a job, a cat or, in the disk build, the
file server during a lookup. After 64 turns since startup or its last
successful `rest`, it rests (`sys46`) for a tenth of a millisecond and then reads what was
typed. Only an actual wait refills the share: if the rest's deadline has
already passed, or its timer is already due, `sys46` answers 0 and root rests
again, so no 65th turn comes before a refill (#134). A cut at a child's quantum (status 3) is a turn like any other, never
a fault: root resumes her where she was cut.

**Watchdog.** From the moment a key lands in an empty queue until her next
take, root stops the shell after 8 turns in a row cut at her quantum (any
request starts that count again), or after 64 turns of any kind. A `report`
of eight crash reports is 9 requests, one a line and one that finds no more,
and 10 with a note. A turn she ends with a plain `yield`, or by
returning, is a protocol error: root can't answer either without faulting.
Root keeps a note of a stop or protocol error in the report list, with the
generation from her endpoint, before it ends her with `sys36`: `report` shows
`note: watchdog stopped shell, generation 1`, after the crash reports. Root
keeps only the last note, apart from the crash reports: a note holds no crash
record, so it never pushes a report out. A crash is kept in Fond and
the report like any other. Either way a new shell starts with the same
limits and prints a fresh prompt, and the cats and jobs carry on.

**Restarts.** Keys left in the queue go to the next shell, in order. If the
last key she took wasn't Enter, she was part way through a line: root drops
the rest of it, up to and including its Enter, whether it is already queued
or typed later, so it never runs as a command of its own.

**The keeper.** Root keeps each cat's fiber, naps, asked-to-crash flag and
the seconds she is owed: each second adds one to every awake cat. The keeper
asks root with one word, `op × 2^24 + cat`, through `yield_value`: 1 turn
(uses up one owed second), 2 wake, 3 status, 4 pat and 5 crash (root posts
the note and, only if that worked, gives her the turn that reads it before
answering), and 6 sleep, which root answers with 0 for a new second or a
shell cat request + 1; `keeper.masm` lists the answers. So a keeper who dies
loses nothing: root starts another in her slot, who asks root how the cats
are, and no cat gets two turns for a second or none. Root supervises her as
it does the shell, with the same code: stopped after 8 turns in a row cut at
her quantum, or after 64 turns with no owed second used, no new second and no
shell request relayed (each of those starts the count again), crashes kept, a plain
yield or return a protocol error, and after 3 lives in a row that end before
she first sleeps, root gives up on her and the cats sleep. Her turns count
toward root's 64 like anybody's. Root keeps as many crash reports as the
manifest's `keep_reports` (`admit.keep_reports`).

[`rv64/check_shell.py`](rv64/check_shell.py) checks all of this on the host
kitchen.

## Following a Blood Trail

The trace and stats modes write the boot to stderr. Trace writes one JSON object
per recorded event to stdout: event, pid, t_ns (monotonic nanoseconds relative to
trace start, including instrumentation overhead). Enqueue rows also carry
`"enqueue_source":"recipe"`. Treat a missing source as unknown, even if
another row in the file has one. Earlier versions inferred queue activity
from globals 1 and 2. Old recipes still run, but must opt in to emit these
events. Moving a vector between globals no longer changes the trace.

A recipe announces an enqueue or cancellation **after** updating its queue
and binds a positive PID (1..2147483647) to a live, inactive fiber with
`sys7`. The binding survives yield. The runtime observes resume, yield,
fault and completion of bound fibers; unbound fibers run silently.
Bindings and queue announcements are the scheduler’s claims, not proof
of queue contents or unique identity. The recipe owns PID allocation.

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

## Reading keys

Workloads read keys with sys14 (see the workload table under the clock): the
next byte, or -1 if none is waiting. It never blocks. On RV64 it checks the
16550 UART once. The hosted VM replays a finite stdin fixture rather than live
input: it reads stdin to EOF on first use, so `printf hi | ./meow FILE`
supplies two keys and then -1.

Waiting for a key is recipe policy. Poll, and on -1 park until a short
deadline (`sleep_until`), so the scheduler can run other cats and wake sleepers
on time. Don't requeue with a bare `yield`: each empty poll logs yield,
enqueue and resume, and that filled the 256-event trace before a key held back
550 ms arrived. A blocking read would stall the whole kitchen: with a key held back 550 ms, a 100 ms sleeper slept
522 ms and every sleeper missed its deadline.

On RV64 in clock mode the root can instead wait with `sys4`, giving the next
sleeper's deadline: it returns the first key, or -1 at that deadline, and the
wait costs one MEOW instruction however long it lasts. A received byte wakes
the hart through the PLIC, so a key isn't held back until the deadline. A byte
that is already waiting, or arrives with the alarm, is returned, never lost.
The deadline follows the `sys10` rules.

- `tests/keys.masm` polls for 104 and 105, then sees -1, for `hi` on every backend.
- `tests/keywait.masm` is the clock recipe with a cook that checks nine times,
  with eight 50 ms naps between, for a key that never comes. `rv64/check_keywait.py` requires
  each sleeper to wake within 1 ms of its deadline.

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

## Julia on bare-metal RV64

```sh
sh rv64/build.sh
sh rv64/boot.sh
sh rv64/test.sh
```

Requires Blood 0.0.29, Clang with RISC-V support, ld.lld and
qemu-system-riscv64. Tests also use Python 3 with Hypothesis, and GNU
timeout/sed.
[QEMU virt](https://www.qemu.org/docs/master/system/riscv/virt.html), one hart,
128 MiB RAM, no firmware, disk, network, libc or guest interpreter. Entry at
0x80000000 sets the stack, clears BSS and enters compiled Julia. The default
output is out/julia.elf. To compile another trusted input in the same subset,
run sh rv64/build.sh INPUT.meow OUTPUT.elf (or OUTPUT.bin for a flat image) and sh rv64/boot.sh OUTPUT.elf.

Blood runs on the host. It lowers MEOW to LLVM blocks, including arithmetic,
branches and calls. Returns and fiber changes dispatch by saved continuation.
Freestanding C helpers provide tagged values, fixed storage, fiber state,
tracing, serial output and the QEMU finisher. Julia owns the process table,
scheduling, cancellation, fault handling and reaping. Cooperative only; no
timer preemption, memory isolation or general-purpose OS services.

This is a trusted Julia demo profile, **not a sandbox**. Use small integers
(32-bit including intermediate results), integer tests and keys, NUL-free
text and numeric or handle equality. No arbitrary arithmetic on handles.
A checked fault in a child, collection errors and full stacks included,
ends that child; its `resume` gets the diagnostic and -1, as on the host
VM, though the wording can differ. Nothing the child changed is rolled
back. A parent with no room for those two words faults instead, at its own
`resume`. A root fault or a machine trap panics. An isolated worker that
runs out of fuel faults like any other child.
Limits: 32 task slots including main, 8 frames and 32 operands per task,
8 slots per frame, 16 collections of 16 entries per pool, and 4 byte buffers
of up to 1024 bytes per pool at a time (a fifth `bytes` faults:
`out of byte buffers`, unless one was given back).
Ordinary fibers share one pool with the root; those objects last until reboot.
An isolated worker's pool, buffers included, is private and freed when she ends.
A child's slot is reused once it finishes or faults, with a new generation
in its handle. A handle from an earlier generation is a finished fiber
whatever holds the slot now: `resume` gives 0 and binding a PID is a fault.
Each live child reserves one of the 32 crash records, so `fiber` and `sys2`
are refused (`out of tasks`) when kept plus reserved records would pass 32.
The guest records up to 256 events and prints @kind:pid:cycle after boot;
the counter is guest rdcycle, **not nanoseconds**. No wall-time claim.

When either the cycle or clock trace fills, the guest keeps running. On
normal exit it prints the first 256 events and, only if events were lost,
one final `@dropped:N` line (positive decimal count, saturating at uint64
maximum, LF terminated). An open interval at the cutoff describes the last
recorded state, not the task's final state. The footer counts missing events,
not elapsed time. Panic output does not pass through normal trace export.

The tests boot Julia at -O0 and -O2 and compare all 499 bytes and 26 events.
Then they cancel the soufflé instead of the vacuum in MEOW alone. The vacuum
must run, and the new transcript must match the host VM.

## The kitchen: MEOW cartridge ABI v0

An alternative to compiling a new native image for each recipe. The same
flat kernel decodes raw .meow at boot; QEMU transports the file unchanged
via -initrd. There is no filesystem, ELF application loader or guest shell.

```sh
sh rv64/kitchen.sh
sh rv64/boot.sh out/kitchen.bin MEOW/julia.meow
./build.sh
sh rv64/stock.sh > out/stock.masm
./meow -a out/stock.masm > out/stock.meow
sh rv64/boot.sh out/kitchen.bin out/stock.meow
```

* Entry: one trusted raw cartridge or boot archive from the virt device tree's /chosen
  linux,initrd-start and linux,initrd-end. No arguments or inherited object
  handles. Execution begins at instruction zero with empty stack and unset
  locals/globals. Serial output is implicit; say adds LF and show does not.
* Wire format: one case-sensitive MEOW instruction per nonblank line, CR,
  LF or CRLF. ASCII space/tab/form-feed/vertical-tab separate nibbles.
  Text is NUL-free UTF-8. Use the 31 base instructions or the workload extensions below. Limit 256 KiB
  for the whole input, 65,535 bytes for an image in an archive,
  4096 instructions and 4096 decoded text bytes per image, including terminators, signed
  32-bit numbers, integer truth and equality, explicit ret. The root and
  ordinary fibers share 1,000,000 instructions between waits. The budget is
  full again after a `sys4`, `sys10` or `sys46` that reached WFI with no enabled
  wake-up pending just before it. A deadline already past, or a key already
  queued, gives nothing back.
  The fixed pools and trusted-input constraints above still apply.
* call saves a continuation and supplies fresh locals on the same operand
  stack. fiber pops an initial value then a label, and returns a handle.
  The child starts with just that value. Globals and collection handles
  are shared. resume consumes a handle. yield preserves the next PC, frames
  and stack and returns 1 to the caller. Completion returns 0. A child's
  explicit fail with a text message returns a diagnostic followed by -1.
  Returning from the root finishes the trace and exits. Invalid input or
  exhausted pools can stop the whole guest with ! and a failed exit.
* Julia owns scheduling. The optional reconstitute.masm fragment saves
  a queued process record in global 3, then calls Julia's usual cancellation
  and scheduling code. It restores the retained, unstarted fiber under the
  same PID and runs the scheduler again. It cannot rewind a completed fiber.
  The reference trace gains enqueue, resume and done for PID 4, in that order.

## Clock ritual: three sleepers and a cook

```sh
sh rv64/kitchen.sh
sh rv64/boot.sh out/kitchen.bin MEOW/clock.meow
sh rv64/build.sh MEOW/clock.meow out/clock.elf
sh rv64/boot.sh out/clock.elf
```

[The recipe](MEOW/clock.masm) implements sleep_until, a ready FIFO and
a list of sleepers in MEOW. Deadlines are 300, 100 and 200 ms from a common
epoch on QEMU virt. The cook gets two turns while the others sleep. Expect
wake order 2, 3, 1. A late dispatcher drains due timers without extra waits.
CI uses QEMU virtual time so host load doesn't change the expected waits.

The RV64 workload and observer probe have **separate syscall namespaces**.
These are workload instructions, not probe helpers. The clock calls are RV64 only:

| MEOW | Stack | Meaning |
| --- | --- | --- |
| sys0 | diagnostic → fault-number slot generation | Identify a retained diagnostic by handle, not by text (RV64 root only) |
| sys1 | fault-number → diagnostic or 0 | Retrieve a retained diagnostic by boot-local number (RV64 root only) |
| sys2 | label integer → fiber | Create an isolated worker (RV64 root only); resume it separately |
| sys3 | fault-number → | Retire a retained diagnostic so its storage can be reused (RV64 root only) |
| sys4 | deadline → byte or -1 | Root waits for the next key or this tick, whichever comes first (RV64, clock mode) |
| sys5 | pid → | Announce enqueue (hosted and RV64) |
| sys6 | pid → | Announce cancellation (hosted and RV64) |
| sys7 | pid fiber → fiber | Bind a PID for subsequent transitions (hosted and RV64) |
| sys8 | — | Root opts into clock mode once, before events and other clock calls |
| sys9 | → ticks | Read hart 0's monotonic mtime, mod 2^30 |
| sys10 | deadline → | Root idles until this tick, at most 2^29-1 ahead; now and past deadlines return immediately |
| sys46 | deadline → 1 or 0 | `rest`: idle as `sys10`, then 1 if that wait refilled the shared budget, 0 if it didn't (deadline not ahead, already passed, or timer already due) (RV64 kitchen only, root, clock mode; native AOT refuses it) |
| sys11 | x y → bit | 1 when y is after x, across the wrap |
| sys12 / sys13 | pid → | Record sleep / wake for a positive PID |
| sys14 | → byte | Next input byte, or -1 if none is waiting (hosted: stdin replay; see Reading keys). On RV64 an isolated worker gets a key only while her life holds the focus (`sys44`); otherwise -1, and nothing is taken |
| sys16 | index value → 1 or 0 | Post an integer through the caller's send right at index 1 to 4; 0 if the mailbox is full or the right is stale (RV64) |
| sys17 | → value 1, or 0 | Take the caller's mail, or 0 if there is none (RV64) |
| sys18 | fiber → endpoint | The live fiber's endpoint (RV64 root only) |
| sys19 | holder index endpoint → | Put that endpoint in the holder's send right at index 1 to 4, replacing what was there. The holder is a live fiber, or 0 for the root itself (RV64 root only) |
| sys20 | integer → integer | Yield the integer to the parent and wait; continue with the integer the parent sends (RV64 child only) |
| sys21 | fiber integer → integer 2, or 3, 1, 0, diagnostic -1 | Resume the fiber, sending the integer. Status 2 means she yielded one with `sys20`, 3 that her slice ran out (see Slices); the rest are as for `resume` (RV64) |
| sys32 | → count | Number of images including the root (RV64) |
| sys33 | index → name or 0 | Immutable image name, or 0 if absent (RV64) |
| sys34 | index integer → handle or 0 | Start an isolated worker at the first instruction; absent images and index 0 return 0 (RV64 root only) |
| sys35 | text index → byte or 0 | The byte at that index, counted from 0, or 0 at or past the end (RV64) |
| sys36 | fiber → 1 or 0 | End a suspended child. Nothing in her runs again, and her slot is free. 0 if that life is already over. It logs nothing: announce a bound PID with `sys6` first (RV64 root only) |
| sys37 | n → | Give each isolated worker without her own `sys43` slice at most n instructions per turn, or 0 for no limit, the default (RV64 root only) |
| sys40 | n → bytes | `bytes`: a zeroed byte buffer of 1..1024 bytes (hosted and RV64; RV64 keeps 4 per pool at a time) |
| sys41 | fiber bytes offset len → status, or -2 | `give`: copy a span into a new buffer in a waiting isolated worker's pool and resume her with it, as `sys21`; -2 on refusal (RV64 root only) |
| sys42 | index → 0, -1, or grant 1 | `image_grant`: 0 if the image takes no file (or is absent), -1 for a file app with no grant, else its padded 8.3 grant as text under a 1 (RV64; like `sys33`, any task may ask; a native image has no archive and gets 0). See rv64/disk/README.md |
| sys43 | fiber quantum lifetime → 1 or 0 | `limit`: set one isolated worker's limits before her first turn; see Limits per life (RV64 root only) |
| sys44 | fiber or 0 → 1 or 0 | `focus`: give the keyboard to that isolated worker's life, or back to the root with 0. 0 with nothing changed for an earlier life or a fiber that isn't an isolated worker. A new life in the same slot doesn't inherit it (RV64 root only) |
| sys45 | bytes → | `give_back`: free one of your own byte buffers. Its place can be used again and every copy of the handle is dead (RV64; any task) |
| sys230 / sys231 | bytes sector → 1 or 0 | Read a sector into / write it from a 512-byte buffer; any other size returns 0 (opt-in `MEOW_DISK` kitchen, root only; see rv64/disk) |

**Words through a turn (RV64).** `yield` and `resume` keep their meaning.
Without slices (`sys37`, below) `resume` returns only 1, 0 or -1; with
them it can also return 3, or the `integer 2` of a cut `sys21` or `give` turn.
Both directions carry one integer, for every fiber, not only isolated
workers: a handle or string is refused as with any other integer operand.
`sys21` sends a value into the turn it starts: a child waiting in `sys20`
continues with it, and on a child's first turn it sits above her start
integer. A child answers with `sys20`, which reaches the parent as the word
under status 2, so a reply of 0 is still a reply. The two must match. A
plain `resume` of a child waiting in `sys20` faults her at that `sys20`, and
`sys20` in a turn that came from a plain `resume` faults her too; either way
the parent sees the usual diagnostic and -1. `sys21` on a child waiting at
a plain `yield` is the caller's fault, since nothing would receive the
value.

A child chooses how she gives up her turn, so let the last status choose
the next call. After **2** she is waiting for a value: use `sys21` or
`give`. After
**1** she yielded plainly: use `resume`. A root that sends `sys21` to a cat
who napped with a plain `yield` faults itself, and a root fault ends the
boot.

**Slices (RV64).** After `n sys37`, an isolated worker without a slice of
her own from `sys43` ends her turn once she
has run n instructions, even if she never yields. The cut comes before her
next instruction starts, and the parent's `resume`, `sys21` or `give`
returns **3**.
Resume her with plain `resume`: the turn goes on where it stopped, and the
instruction she hadn't started runs first. A turn begun with `sys21` or
`give` can still answer with `sys20`, so plain `resume` can then return
`integer 2` as well as 3. `sys21` to a cut-off cat is the caller's fault,
like `sys21` after a plain `yield`; `give` to a cut-off cat instead
returns -2 and changes nothing. Each turn starts a fresh slice,
and fuel still limits her whole life. The root and ordinary fibers are
never cut off. This is preemption by instruction count in the runtime, not
by a hardware timer.

**Limits per life (RV64).** `fiber quantum lifetime limit` (`sys43`) sets
one isolated worker's limits before her first turn, in place of `sys37` and
the 4096 instructions of fuel. `lifetime` is instructions for her whole
life, or 0 for no end. `quantum` is instructions per turn, 0 for no cut even
when `sys37` has set one, or -1 for whatever `sys37` says at each turn. It
answers 1, or 0 with nothing changed when the handle is of an earlier life,
she is not an isolated worker, she has had a turn, the lifetime is below 0,
the quantum is below -1, or the lifetime is 0 without a quantum of her own
above 0: an endless life must always be cut. A child calling it faults. The
limits belong to that life, so the next life in her slot starts with the
defaults. See [the test](tests/limits.masm).

`rv64/talk_lives.py` holds random conversations between the root and up to
eight cats on the host build of the kitchen, and checks every line against a
small model. Both sides keep a marker under the words they exchange, so an
extra or missing word shows at once. `TALK_RANDOM=1` tries new ones.

`rv64/buffer_lives.py` checks successive workers in the same slot against
fresh Python byte arrays. A return, a fault and a kill must all give the
next worker four clean buffers. One case goes from 1024 bytes to 1 and
back to 1024: the last byte must be zero even though the middle worker
couldn't see it. `BUFFER_RANDOM=1` tries new histories.

`rv64/slice_lives.py` runs random programs for two cats with no slices, then
with a slice of 1 and with a random slice for each cat, switching cats at
every cut. Everything each cat prints, her answers, her faults and the line
where her fuel runs out must match the uncut run. `SLICE_RANDOM=1` tries
new programs.

**Read-only boot archive.** From the repository root, run
`sh rv64/test_images.sh` for two boots of the same kitchen and
[MEOW supervisor](tests/archive/supervisor.masm). The second archive changes
just the greeting. To pack your own already assembled files:

```sh
python3 tools/pack_archive.py boot.cat supervisor=root.meow hello=hello.meow
sh rv64/kitchen.sh out/kitchen.bin
sh rv64/boot.sh out/kitchen.bin boot.cat
```

The first entry (index 0) runs on boot. A raw recipe is still accepted as a
single image named `main`. The total initrd limit is 256 KiB. The
[packer](tools/pack_archive.py) describes the framing: 1–8 entries with
unique case-sensitive names matching `[A-Za-z][A-Za-z0-9_-]{0,30}`.
With `--needs MANIFEST.toml` the archive also says how many task slots, crash
records and send rights in one life its system uses at its fullest. A kitchen
with fewer stops before the root starts, with a line such as `this archive
needs 33 task slots, and this kitchen has 32`. It says so too when the archive
is a version it can't read. Kitchens from before version 3, which has these
needs, stop without a reason.
The loader validates all entries before starting the root. If it refuses one
it says which image, which line and why, such as `image alleycat, line 19:
slots and globals go from 0 to 7`. Each image has
its own labels and literal pool; all lives of an image reuse its code.
The kitchen reserves space for eight decoded images even with a raw boot.

`sys34` gives the new worker one integer on its stack. As with `sys2`,
it waits for the root to resume it. The same task, fuel, mailbox and
retained fault limits apply across the whole boot. Its diagnostic starts
with the image name and a colon, even after slot reuse. The loader tracks
which code to run; MEOW chooses when to start, resume or replace a worker.
In the stock RV64 kitchen, `sys34` workers enter the
[U-mode interpreter](rv64/protection/README.md#curiosity-apps) when resumed.
They share physical memory, but PMP restricts which pages they can access.
Local `sys2` workers stay in machine mode. At the
[prompt](MEOW/shell.masm), `ls` names them, `run NAME` runs one until
it finishes or faults, and `spawn NAME` runs one in the background; the
shell is one of them too. There is no dynamic unloading. A native image has no
archive: it answers as a boot with one image named `main`.

**Mail (RV64).** Each life has a one-word mailbox and four send rights. An
endpoint is `generation<<8 | slot`, a positive integer: the root's record of
one life. Nobody posts to an endpoint directly. The root grants a right with
`sys19`, and `sys16` names an index in the caller's own table, so an integer
a worker makes up, or copies from another, reaches nobody she wasn't
granted. An index of 0, above 4 or with no right there is a checked fault.
A post through a right to an earlier generation returns 0. A new life
starts with an empty mailbox and no rights, so mail and rights meant for a
cat never pass to her replacement. A take checks there is room for both
words before it removes the mail. `sys19` refuses an endpoint of zero or
below, and `sys18` refuses once a slot's generation no longer fits (about 8
million lives). Workers still share one address space; they share no MEOW
collections.

`rv64/mail_lives.py` starts, restarts, mails and crashes cats at random on a
host build of the kitchen and checks every answer against a small model. Old
endpoints stay in play after their cat is gone, granted to new cats and to
the root. It replays the same histories each run; `MAIL_RANDOM=1` tries new
ones. The host build has no board, interrupts or native image.

The guest keeps the small integer profile, so ticks wrap. `sys9` reads
mtime mod 2^30 (about 107 s at 10 MHz), which means that a reading plus
any delay below 2^30 is still a 32-bit integer. Ticks are serial numbers,
as in RFC 1982: y is after x when it is 1 to 2^29-1 ticks ahead (about
53.7 s). Compare ticks with `sys11`, never with integer `<`. `sys10`
reaches the deadline on the 64-bit hardware clock, so a boot may run
indefinitely. Keep each sleep below 2^29 ticks, and split longer waits
into shorter sleeps: a single 60 s wait returns at once. An old deadline
is only known mod 2^30, so one more than half a wrap in the past may read
as future, and one a whole wrap ago reads as now. Step a long schedule
from a fresh `sys9`, not by adding a period to a deadline forever, because that sum
leaves the integer profile. Arguments outside 0..2147483647 fault. Event
lines keep full 64-bit ticks.

The one-shot timer wakes the hart, not a specific fiber. MTIE is enabled
with global MIE clear across WFI so an alarm cannot be handled just before
the hart goes to sleep. The delivery window after WFI lets the machine trap
acknowledge the alarm and return. Unexpected traps panic. The one-shot wake
alarm doesn't preempt ordinary fibers: an ordinary fiber that never yields can monopolize a
native image or exhaust the kitchen’s shared budget. Isolated workers can
be cut off by instruction count with `sys37`.

**Faults in a cat.** A checked fault in a cat other than the root, such as an
empty stack, a bad handle, a full collection or an unset slot, ends that cat
only. Its parent's `resume` pushes the diagnostic, then -1, exactly as the
hosted VM does (`line 14 (drop): pop from empty list`), and the parent carries
on. The failing instruction is abandoned. A root fault, exhaustion of the
kitchen’s shared budget or an unexpected trap in machine mode still stops
the machine with a fond.

**Retained Fond (RV64).** A contained fault copies its diagnostic into a
boot-local record outside the task slot. The parent still receives a string
handle followed by -1. The record also holds the slot and generation, tracing
PID, source line, opcode, frame depth and raw stack words at fault time.
The words are not a deep copy of any referenced collections. A full parent
that faults during delivery has its own record if it is a child too.

The root can use `sys0` on the exact returned handle (an ordinary string
with the same bytes is not a diagnostic). Generation is on top. `sys1`
accepts a signed 32-bit number; an unknown number returns integer zero.
[The ritual](tests/retained.masm) faults slot 2 before slot 1 at the same
instruction. Both PIDs are zero and the messages match byte for byte, but
each lookup returns the original identity.

Fault numbers start at 1 and are never reused within a boot. The table holds
16 faults, and each live child reserves one record until it finishes or
faults. Records don't change, and the runtime never evicts one: the root
decides with `sys3`, which takes a fault number. After that `sys1` returns
zero for the number. The message handle holds the number, not an address, so
showing it or passing it to `sys0` is a checked fault, even after another
crash takes the storage. In the root that stops the machine; keep the number
and ask `sys1` first. Retiring an unknown or already retired number is a
checked fault too. [The ritual](tests/retire.masm) keeps fault 1 while 39
later crashes come and go.

These calls do not emit a serial dump or alter the terminal format. The
hosted VM and `meow rehearse` do not accept them.

**Shedding (RV64).** Use `sys2` in place of `fiber` when the worker needs
only a signed 32-bit starting value. Only the root can create, bind or
resume a live isolated worker. The worker can use its own locals, vectors
and maps, but cannot read or write globals, spawn children or resume another
task. These restrictions keep collection handles inside the worker. Its
private pool survives a yield. On return or fault the guest resets the pool
after recording any Fond, before delivering the result. Raw stack words
in a Fond are evidence, not a way to recover an old collection.

Ordinary `fiber` still shares objects and globals. A root that passes a
handle as the initial value to `sys2` faults at admission.

**Worker fuel (RV64).** By default each `sys2` worker gets 4096 MEOW
instructions for its whole life, not per resume; root can give her a
different lifetime with `sys43` before her first turn. Both the kitchen and the native image
charge one before each instruction, including labels and jumps. Instruction
4097 faults with `worker out of fuel` before taking effect. Its line and
opcode appear in the diagnostic. The parent can restart the worker with
a fresh budget or decline.

Workers do not spend the kitchen’s shared budget, and a root wait doesn't
refill theirs. The native image has no shared limit. This bounds an isolated worker’s instruction count, not the
time spent inside an instruction or waiting on I/O. It is not preemption.

**Nine Lives (RV64).** [The supervisor](tests/nine-lives.masm) puts PID 2
to sleep, keeps a 7 on its stack and starts PID 1 with input 9. A nonzero
input makes the worker underflow its stack. The supervisor names the fault
it is answering, decrements the input and starts a fresh worker. After nine
restarts the input is zero and the worker returns cleanly. The root reads
the first Fond again and wakes PID 2 on the original schedule.

Run `sh rv64/test.sh` to compare this with a zero retry budget. Only the
budget changes: the first fault is identical but MEOW prints `decline 1`.
[The checker](rv64/check_supervisor.py) requires a complete trace, including
the sleeper waking less than 1 ms late in QEMU virtual time. A separate
[pool test](tests/shed-reuse.masm) parks thirty siblings so slot 31 must serve
three lives in a row, each starting empty and filling all 16 collections.

**Terminal Fond.** A panic prints `!`, then what the cat was holding, and exits 1:

```
!
@fond:runtime                      or  @fond:trap:mcause:mepc:mtval
@line:N                                source line, left out if none ran yet
@task*:slot:pid:sp:fp:active:closed    (* marks the running slot)
@stack:slot:value...                   bottom first, raw 64-bit words
```

One `@task`/`@stack` pair per slot in use. Stack values are raw words printed
unsigned: -1 is 18446744073709551615, and a string, vector, map or fiber is a
large number whose top byte is its type tag (0x81 to 0x86; 0x85 is a retained diagnostic, by fault number; 0x86 is a byte buffer). Trap registers appear only when
`kitchen_trap` itself panicked on an unexpected cause; after an acknowledged
alarm they still describe that alarm, so a later runtime fault says `runtime`.
A fault while writing the fond stops without finishing it.

Clock streams start after the transcript with `@clock:mtime:10000000` and
use `@kind:pid:ticks` (LF, decimal; 100 ns per tick). Without sys8 the third field is cycles.
When at least one event is recorded, `@enqueue:recipe` precedes the first
frame, after the clock header if present. This marks the source of all
enqueues in this capture. It takes no event slot. Older unmarked captures
have unknown enqueue provenance. Kinds 0–5 are enqueue, resume, cancel, yield,
fault, done. Kinds 6–9 are sleep, wake, interrupt, idle. PID 0 is the hart.
A sleeper yields before sleep and wakes before enqueue. Count ready wait
from enqueue to resume, not from sleep. Idle to interrupt measures the
wait interval including setup and trap overhead, not just WFI residency.
