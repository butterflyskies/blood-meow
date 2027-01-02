# The Blood Meow Jargon File

The kitchen is where you go to find out whether your assumptions survive
contact with the cat.

*Ariadne lives writing. One life for the first draft, eight for revisions.*

## What’s cooking?

**Kitchen, n.** The reusable execution environment. The RV64 kitchen fits
the loader, interpreter, runtime and board support into one kernel image.
Build it once and swap cartridges between boots. The [hosted kitchen](../rv64/host_kitchen.c)
lets you try the same recipes on a development machine without booting a
board. It can test behaviour there, not hardware protection.

*The kitchen supplies the machinery. The recipe decides what’s cooking.*

**Blood, n.** The language we wrote the [MEOW implementation](../main.blood) in.

**MEOW, n.** A stack language in which spelling counts. So does case.
`meow MeoW` puts 9 on the stack. `meow MEoW` puts 13 there.

**MASM, n.** Human-readable MEOW assembly. The first instruction above
is `num 9`. The [assembler](../REFERENCE.md) translates human to cat.

**Furth, n.** [A Forth for cats](../furth/README.md). Compiles to MASM.
*“How many meows?” “I’ll write a loop.”*

**Adopt, v.** To bring a library into a recipe at assembly time.
`adopt "bytes"` gets you the byte readers. Adopt the same library twice
and you still only have to feed it once.

**Recipe, n.** A MEOW program. [Julia in MASM](../MEOW/julia.masm) and
[Julia in meows](../MEOW/julia.meow) are the same recipe.

**Image, n.** One particular build of a recipe. Fix a bug and rebuild:
same recipe, new image. If the old one crashed at line 42, keep the old
one. The new line 42 has an alibi.

**Cartridge, n.** A program you can load into the kitchen. A raw
`.meow` file will do nicely.

**Boot archive, n.** Named cartridges packed together with any file grants.
The first image runs at boot. The others wait to be launched.
*“I [changed the greeting](../rv64/test_images.sh). Same kitchen, same
supervisor, different `hello`.”*

## Who’s in charge here?

**Curiosity, n.** Our experimental operating system. Runs on bare-metal
RISC-V in QEMU. Has a [shell](../MEOW/curiosity.masm) with a `crash` command.

**Root, n.** The first task, in slot zero. The supervisor runs here and
decides who gets a turn, who gets another life and who’s had quite enough.
The runtime [enforces the limits](architecture.md). Root’s own fault can
end the whole boot.

**Role, n.** What you run *as*. The [manifest](../MEOW/curiosity.toml)
describes how many lives a role can have at once, their limits and who
may ask whom for what. `run hello` and `spawn hello` use the same recipe
in two roles: foreground and job.

**Cat, n.** A supervised worker with an identity that can outlast a
particular run. Mochi and Tofu can share a recipe. Mochi can live twice.
She’s still Mochi if you have to type `start mochi` yourself.

**Life, n.** One incarnation, identified within a boot by a task slot and
its generation. A new occupant of slot 2 doesn’t get the old occupant’s
mail. Even if they’re both Mochi.

**Job, n.** A life in the background, with a job number but no cat.
*“I ran `hello` twice. Is that one cat or two?” “Neither. Two lives,
one recipe, no cat.”*

**Keeper, n.** The [proposed supervisor](../MEOW/curiosity-split.toml)
for the resident cats. Job description: herd them.

**Nap, n.** An idle turn in a resident cat’s life. She reaches her
`yield` and waits for another turn. Not to be confused with the
`nap` program in the [archive test](../rv64/test_images.sh).

**Cut, n.** The runtime ended the turn because the worker used up her
slice of instructions. She can resume at the next instruction. She
didn’t volunteer to stop, and she didn’t fault.

*Miso was interrupted 64 times and would like the record corrected to
show she never once took a nap.*

**Deadlick, n.** Two cats grooming each other, neither willing to stop
first. A hidden wait: each posts a note and waits for the other to act
first. Neither `post` blocks. Neither cat makes progress.

**Cath Palug, proper n.** Welsh monster, [kitchen mascot](../README.md#meet-the-cat),
PID 4 in Julia. Her legs spell `0101`. That’s `save`.

## What’s left in the pan?

**Shedding, n.** Reclaiming an isolated worker’s private allocations when
her life ends. Yielding is no excuse to throw out her belongings.

**Fond, n.** What sticks after a fault. A contained crash leaves a
diagnostic record outside the worker’s slot. Root can read it even after
the slot has a new tenant. The stack words survive, not the collections
they pointed at. A terminal panic can print a Fond on the serial console.

**Deglaze, v.** To lift the evidence out of a terminal Fond. Also the
[viewer](../tools/deglaze/README.md). In *Child crash*, the child popped
an empty stack. The parent was still holding a 7.

**Blood Trail, n.** The [execution trace viewer](../tools/purrf/viewer.html).
*“The vacuum was queued. Why didn’t it run?”*

**Hairball, n.** A [linter written in MEOW](../hairball/README.md).
Runs the lint policy without running the suspect recipe. Can lint itself.

**Satisfaction, n.** The intended name of the debugger. Curiosity killed
the cat. Satisfaction brought her back.

## How do we know?

**Ritual, n.** A repeatable experiment. Say what to start with, what to
do and what to expect. It may take several recipes, different ways of
running them, a few well-placed failures or whole boots.

* **[Clock](../MEOW/clock.masm).** Put three sleepers to bed with deadlines
  of 300, 100 and 200 milliseconds from the same instant. They must
  wake in order **2, 3, 1**.
* **[Nine Lives](../tests/nine-lives.masm).** Let the worker crash nine
  times. Restart her after each crash. Her tenth life must finish cleanly.
  Set the retry budget to zero and she stays dead after the first crash.
* **Sleeping cat test.** Leave one thing alone, hammer its neighbour a
  thousand times and check the first never noticed. In the fake device
  model, start a disk read with `tea: `, lend the other buffer to a
  thousand packets in succession, then finish the read. You should have
  `tea: 5 minutes` and both buffers back.

*An experiment becomes a ritual when somebody else can perform it and
know whether it worked.*

**A recipe is something you execute. A ritual is something you establish
by executing it.**
