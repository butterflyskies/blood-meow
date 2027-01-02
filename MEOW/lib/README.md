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

## Next: lookup tickets

The planned slot table solves a different problem: replies can arrive out of
order, after a slot has been reused. For the file server, keep each record in
the supervisor and send only an opaque ticket for the server to echo.
`slots.new` takes capacity 1–16; `slots.insert` returns ticket then flag;
`slots.get` and `slots.remove` return value then flag; `slots.count` counts
live records. Tickets belong to one table. Never let an old ticket name a
new record. The table doesn't decide when a buffer is safe to reuse.

## Adding a structure

Start with a caller and show why an existing primitive isn't enough.
Document ownership, failure results, allocation and linked cost. Keep each
structure separately adoptable: unused labels still cost space. Compare
operation sequences against a simple independent model, then run a boundary
case on the RV64 kitchen and AOT. See [the FIFO test](../../tests/queue.py).
