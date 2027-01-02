# Data structures in MEOW

Use a vector directly when a single owner can check the bounds and a small
shift is cheap. Use a queue when a producer can outrun its consumer and you
want a fixed amount of work per operation, even when the queue is full.

## A bounded FIFO

Assemble with `meow -a example.masm MEOW/lib > example.meow`. This prints
`0`: zero is a value, not the empty signal.

```text
adopt "queue"
num 16
call queue.new
store 0
load 0
num 0
call queue.push
unless full
load 0
call queue.pop
unless empty
say
ret
label empty
drop
ret
label full
ret
```

| Call | Stack, top at right |
| --- | --- |
| `queue.new` | integer capacity 1–16 → queue; out of range → 0 |
| `queue.push` | queue value → 1; full → 0, queue unchanged |
| `queue.pop` | queue → oldest value 1; empty → 0 0 |
| `queue.count` | queue → number of entries |

For a console, compare count with capacity **before** reading a key. A
failed push can't put a key back in the UART. This assumes one owner:
don't share the queue between workers or mutate it between check and push.
Pass messages to the owner instead. The queue needs no system calls, grants
or globals. If its owner dies the queue dies with it. To keep typeahead
across shell restarts, let the supervisor own it.

Construction takes O(capacity) time and two RV64 collection slots out of 16.
Budget them up front: exhausting the pool still faults. The queue holds
values as-is, not copies of objects. Pop clears the old slot; it doesn't
return an object to the runtime pool. Push, pop and count take O(1) time
and allocate nothing. Adopting the library adds 132 instructions including
labels (`meow -d` on a recipe with and without the adoption).

## Lookup tickets

[`slots`](slots.masm) matches out-of-order replies to a bounded set
of live records. Keep the table private to one owner. Give the other task
only an integer ticket to echo, never a vector index or the record itself.
See [a late reply after reuse](../../tests/adopt/lookup.masm).

| Call | Stack, top at right |
| --- | --- |
| `slots.new` | integer capacity 1–16 → table; out of range → 0 |
| `slots.insert` | table value → ticket 1; full or exhausted → 0 0 |
| `slots.get` | table ticket → value 1; absent → 0 0 |
| `slots.remove` | as get, releasing the slot on success |
| `slots.count` | table → number of live records |

Use only successfully constructed tables and integer tickets. Failed calls
leave the table unchanged. Each successful insertion issues the next positive
ticket starting at 1. At 2,147,483,647 the table stops issuing tickets even
if room remains. Existing tickets still work until removed. Use a whole
message word, not the 24-bit launch argument. Tickets are neither secret nor
unique across tables: check the sender and the owner's generation separately.
If the owner dies, discard its table and route no old replies to a new one.

Only construction creates MEOW collections. Budget three of the 16 RV64
collection slots up front; pool exhaustion faults. Hosted vectors may grow
on insert. Values can be integers (including zero) or shared references
within the owner. Removing a record doesn't free the referenced object
or say whether a device is finished with its buffer.

On RV64, construction, insert and count take constant time. Get and remove
take at most a linear scan and shifts of 16 entries. No globals or device
grants are needed. Adopting `slots` adds 126 instructions including labels.

## Adding a structure

Start with a caller and show why an existing primitive isn't enough.
Document ownership, failure results, allocation and linked cost. Keep each
structure separately adoptable: unused labels still cost space. Compare
operation sequences against a simple independent model, then run a boundary
case on the RV64 kitchen and AOT. See [the FIFO test](../../tests/queue.py).
