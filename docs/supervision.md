# Who decides whether a cat gets another life?

**MEOW decides.** The RV64 runtime stops a failed worker and tells its
parent what happened. It does not choose a replacement. To see the
difference, [replay both endings](../tools/lives/index.html) or change the
retry budget in [Nine Lives](../tests/nine-lives.masm) from 9 to 0.

| Decision in MEOW | What the RV64 runtime guarantees |
| --- | --- |
| Start an isolated worker with `sys2`. | Reserve a fault record before admission. Give the worker a generation, a fresh private pool and 4,096 instructions. |
| Resume the worker. | Charge its own budget before each instruction. Yield preserves what remains. A checked fault returns a diagnostic and −1 to a parent with room for both. |
| Start another life or stop. | Record the fault before clearing the private pool. A replacement can reuse the slot, but an old handle cannot run it. |
| Choose which reports to keep. | `sys0` identifies a diagnostic. `sys1` looks up a number. Only the root can retire it with `sys3`; the number never names another fault. |
| Choose the next task and its deadline. | The timer wakes the processor. The [scheduler](../MEOW/clock.masm) still has to resume the task. |

## Where the limits are

- A fault number is safe to keep. After retirement, `sys1` returns zero.
  **Reading the old message itself faults.** In the root that ends the boot.
  The 16 records must cover both kept reports and live children.
- The kitchen gives the root and ordinary fibers a shared million
  instructions between waits. It refills when a wait reaches WFI with no
  enabled wake-up already pending. This stops a boot that never waits.
  It doesn't promise a sibling her turn. The native image does not cap
  them. Ordinary fibers share collections; only isolated workers get
  private pools.
- Instruction counts are not wall time. A long instruction can delay
  everyone. There is no hardware preemption or memory protection here.
- The guest sees the low 30 bits of the clock. Compare nearby readings
  with `sys11`, keep each interval below 2²⁹ ticks and read the full
  timestamps in the trace when measuring a long run.

See the [RV64 reference](../REFERENCE.md) for the stack effects and
[the runtime](../rv64/runtime.c) for the checks shared by both backends.

## Run the endurance test

From the repository root with the [RV64 tools](../README.md) installed:

```sh
sh rv64/long_lives.sh
```

This boots the kitchen once and two native images once each, at `-O0`
and `-O2`. It uses QEMU’s virtual clock, not wall time.

In each of 20 rounds, PID 2 sets a deadline 12 seconds ahead and yields.
The [supervisor](../tests/long-lives.masm) runs 5,000 clean workers and
one infinite loop before waking PID 2. Each clean worker fills all 16
private vectors, yields and returns. Ten workers share one loop counter
update so the supervisor stays within its own budget.

The workers have no trace PID. Instead, the spinner’s slot generation
advances by 5,001 each round, while its fault number advances by one.
That leaves room for every sleeper and timer event in the 256-event trace.
The [checker](../rv64/check_long_lives.py) reconstructs each deadline from
the sleeper’s own clock reading and rejects a wake even one tick early
or a millisecond late. It also checks one final clean admission, the
first fault’s original identity, a retired lookup and the root’s saved 7.
