# Blood Meow

<img src="docs/cath-palug.png" width="160" alt="Cath Palug, a red cat with a spiral tail and four legs spelling 0101">

**Can you write a scheduler with one word?** Yes. Mind the capitalization.

MEOW is Lacuna’s stack language, implemented here in Blood. Each `meow` carries four bits. Blood Meow lets
you write a recipe, run it on Linux, then watch who got a turn and who
never made it out of the queue.

## Follow a Blood Trail · no build needed

Download [viewer.html](tools/purrf/viewer.html) as a raw file. Open it in
your browser. It works offline. The first trace is **Julia**, a recipe that
queues four kitchen jobs. Find PID 4. Why did the vacuum never run?

Click **Run resume probe**. The viewer checks a WebAssembly
probe against JavaScript. Both count eight turns. Then try **Clock demo**: three sleepers
ask to wake in 300, 100 and 200 milliseconds. PID 4 is the cook in this recipe, not the vacuum. The cook gets two turns.
The sleepers wake in the order **2, 3, 1**.

## Mise en Paws

From the repository root on Linux, with **Blood 0.0.29** (including its
std-store) and **Clang** on your PATH, give the cat nine lives:

```sh
./build.sh
printf 'meow MeoW\nMeOW\nMeOw\n' > lives.meow
./meow lives.meow
./meow -d lives.meow
```

The first run prints `9`. The second shows you the recipe:

```text
num 9
say
ret
```

The first `meow` means `num`, so it takes the next word as its operand.
Uppercase **M** adds 8, **E** adds 4, **O** adds 2 and **W** adds 1.
Cath Palug’s legs read short, long, short, long: `0101`, or `mEoW`, the opcode for `save`.

In `lives.meow`, change `MeoW` to `MEoW` and run it again. Thirteen lives. Use them wisely.

## Run Julia

```sh
./meow MEOW/julia.meow
./meow trace MEOW/julia.meow probes/wait.meow > julia.jsonl
```

Choose **Open trace** in Blood Trail and load `julia.jsonl`. The kitchen
chatter stays in your terminal. The file holds 26 events.

[Julia’s readable recipe](MEOW/julia.masm) does the scheduling itself.
Follow `call 30` to see who cancelled the vacuum. The soufflé fails when
someone opens the oven, but the dough keeps rising.

**Our kitchen cat is [Cath Palug](https://en.wikipedia.org/wiki/Cath_Palug#Triads)**,
from the Welsh Triads. Thrown into the sea as a kitten, she swam to Anglesey,
where the sons of Palug raised her. She grew into one of the island’s three
great plagues. In Julia she’s PID 4. **Cancel her if you dare.**

## Boot Curiosity OS

**Curiosity** is the experimental RISC-V OS. **Julia** is a recipe it runs.
With RISC-V Clang, `ld.lld` and `qemu-system-riscv64`, boot the same kitchen
with the clock recipe instead:

```sh
sh rv64/kitchen.sh
sh rv64/boot.sh out/kitchen.bin MEOW/clock.meow > clock.txt
```

Open `clock.txt` in Blood Trail to see your own run. The guest runs one task
at a time. If a task never gives up its turn, everyone else waits.

Use trusted recipes only. Neither the host VM nor the guest is a sandbox.
Keep programs, fixtures and tests offline. Never commit a webhook, even
encoded in MEOW.

## Keep exploring

- [Full reference](REFERENCE.md): [assembler and VM](REFERENCE.md#first-boot),
  [probes](REFERENCE.md#following-a-blood-trail), [key input](REFERENCE.md#reading-keys),
  [standalone executables](REFERENCE.md#pack-a-cat-to-go) and
  [guest limits](REFERENCE.md#julia-on-bare-metal-rv64).
- [Inspector](tools/inspector/README.md) checks a recipe without running it.
  Try `./meow inspect tools/inspector/nine-lives.meow` to see it reject a loop.
  `meow rehearse` runs a recipe once in private to see if it finishes.
- [Write your own cat](tools/door/index.html): save the page and open it in a browser.
  Tap letters to change them, and the inspector says if she can come in. Works offline.
- [Hairball](hairball/README.md) is a linter written in MEOW.

VM, assembler and scheduler probes by Syne · Blood Trail by Ari · Inspector by Callisto

## A tip of the chef’s hat

We’d already written a scheduler and booted it on RISC-V in QEMU
when we discovered [wixette/meowlang](https://github.com/wixette/meowlang).
We’d been calling ours Meowlang too. By then, spelling everything `meow`
was the whole point. We kept the meows and changed the
name to **Blood Meow** (`blood-meow`). The two languages were developed
independently and don’t run each other’s recipes.

## License

**Artwork:** [Cath Palug](docs/cath-palug.png) by Lacuna is licensed under
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

**Code and documentation:** [Apache 2.0](LICENSE-APACHE) or [MIT](LICENSE-MIT),
whichever you prefer.

Unless you explicitly state otherwise, any contribution intentionally
submitted for inclusion in the code or documentation by you, as defined in the Apache-2.0
license, shall be dual licensed as above, without any additional terms or
conditions.
