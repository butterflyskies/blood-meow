"""Random evenings on the disk kitchen, each typed slowly, all at once and in little bursts.

An evening is a list of commands: cats and jobs coming and going, the shell and the keeper
crashed on purpose, and `run memories` again and again. However it is typed, every command
must be answered once, every note must come out whole, and she must say goodnight. One more
evening for each setup asks for the same file forty times, to catch what one run leaves behind.

The setups are the real file server, an app who asks for more than her file, a server who never
answers, and one who crashes. test_split.py checks what each says. This checks that typing
ahead, a full house and repetition don't change it.

A failure prints its seed, and the setup and the exact bursts, pauses and all. It saves those in
FAILURE too. --replay types them again, even after this file picks its evenings another way.

usage: evenings.py [EVENINGS [FIRST_SEED]]      8 from seed 0 by default
       evenings.py --replay FAILURE
MEOW names an assembler already built; otherwise ./build.sh makes one.
"""
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time

from layout import layout

FAILURE = Path(os.environ.get("FAILURE", "evening.json"))
PROMPT, READ = "curiosity> ", "run memories"
NOTE = "".join(f"line {n:02} of the note\n" for n in range(20))
SETUPS = {"real": NOTE, "greedy app": "memories: transfer failed\n",
          "stuck server": "memories: service unavailable\n", "crashing server": "memories: service unavailable\n"}
# More naps than there are places for jobs, so some are refused.
FULL_HOUSE = ["start mochi", "start tofu", "start miso"] + ["spawn nap"] * 6
COMMANDS = [READ] * 6 + [
    "run hello", "spawn hello", "spawn nap", "spawn memories", "kill 1", "ps", "start mochi", "start tofu",
    "start miso", "pet mochi", "pet miso", "crash mochi", "crash shell", "crash keeper", "cats", "report",
    "uptime", "help"]


def evening(seed):
    """A setup and the commands typed in it."""
    random = Random(seed)
    commands = FULL_HOUSE if random.random() < .5 else []
    return random.choice(list(SETUPS)), commands + random.choices(COMMANDS, k=random.randint(3, 16)) + ["quit"]


def typings(seed, commands):
    """The same commands as bursts of (text, seconds to wait after it); None waits for her prompt first."""
    random = Random(seed)
    text = "".join(command + "\n" for command in commands)
    bursts, left = [], text
    while left:
        size = random.choice([1, 2, 3, 7, 19, 40])
        bursts.append((left[:size], random.choice([0, 0, .001, .004, .02])))
        left = left[size:]
    return {"slowly": [(command + "\n", None) for command in commands], "all at once": [(text, 0)], "in bursts": bursts}


def wrong(setup, commands, out):
    """What is wrong with the screen, or None."""
    reads = commands.count(READ)
    if out.count("goodnight!\n") != 1:
        return "she didn't say goodnight"
    for command in dict.fromkeys(commands):
        read = out.count(f"{PROMPT}{command}\n")
        if read != commands.count(command):
            return f"{command!r} was typed {commands.count(command)} times and read {read} times"
    if out.count(SETUPS[setup]) != reads:
        return f"{reads} reads, and {out.count(SETUPS[setup])} times {SETUPS[setup][:40]!r}"
    if out.count("files crashed!") != (reads if setup == "crashing server" else 0):
        return f"the file server crashed {out.count('files crashed!')} times"
    return None


class Kitchen:
    def __init__(self, work):
        self.work = work
        env = {**os.environ, "MEOW_DISK": "1"}
        self.meow = Path(os.environ["MEOW"]).resolve() if "MEOW" in os.environ else work / "meow"
        if "MEOW" not in os.environ:
            subprocess.run(["./build.sh", self.meow], check=True)
        subprocess.run(["sh", "rv64/kitchen.sh", work / "kitchen.bin"], env=env, check=True)
        subprocess.run(["sh", "rv64/curiosity.sh", self.meow, "MEOW/curiosity.masm", work / "built"], env=env, check=True)
        subprocess.run([sys.executable, "rv64/disk/scenic_fixture.py", work / "fixture.img"], check=True)
        image = layout((work / "fixture.img").read_bytes(), 300, [2], NOTE.encode())
        entry = 129*512 + 300*32
        image[entry:entry+11] = b"2026    TXT"
        (work / "disk.img").write_bytes(image)
        files, memories = work / "built/files.meow", self.assemble("MEOW/memories.masm")
        greedy = self.recipe("greedy", "drop\nnum 512\nyield_value\nsize\nsay\nret\n")
        stuck = self.recipe("stuck", "label 1\njump 1\n")
        crashes = self.recipe("crashes", 'num 512\nbytes\ngive_back\nnum 0\nyield_value\ntext "boom"\nfail\n')
        programs = [f"{name}={self.assemble(source)}" for name, source in
                    (("hello", "tests/archive/hello.masm"), ("nap", "MEOW/nap.masm"))]
        for setup, server, app in zip(SETUPS, (files, files, stuck, crashes), (memories, greedy, memories, memories)):
            subprocess.run([sys.executable, "tools/pack_archive.py", self.boot(setup),
                            *(f"{name}={work / 'built' / name}.meow" for name in ("curiosity", "shell", "keeper")),
                            f"files={server}", *programs, f"memories={app}", "--grant", "memories=2026.TXT",
                            "--needs", "MEOW/curiosity-split.toml"], check=True)

    def boot(self, setup):
        return self.work / f"{setup.replace(' ', '-')}.boot"

    def assemble(self, source):
        out = self.work / f"{Path(source).stem}.meow"
        out.write_bytes(subprocess.check_output([self.meow, "-a", source, "MEOW/lib"]))
        return out

    def recipe(self, name, text):
        source = self.work / f"{name}.masm"
        source.write_text(text)
        return self.assemble(source)

    def type(self, setup, bursts):
        """Type the bursts, and return all she printed. Hung for 40 seconds, she is stopped."""
        guest = subprocess.Popen(
            ["qemu-system-riscv64", "-machine", "virt", "-smp", "1", "-m", "128M", "-bios", "none", "-display", "none",
             "-monitor", "none", "-serial", "stdio", "-nic", "none", "-kernel", self.work / "kitchen.bin",
             "-initrd", self.boot(setup), "-global", "virtio-mmio.force-legacy=false", "-drive",
             f"file={self.work / 'disk.img'},format=raw,if=none,id=hd0", "-device", "virtio-blk-device,drive=hd0"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        out = bytearray()
        reader = Thread(target=lambda: [out.extend(part) for part in iter(lambda: os.read(guest.stdout.fileno(), 4096), b"")])
        reader.start()
        seen = 0
        for text, pause in bursts:
            if pause is None:
                # A prompt she printed after the last command, not one from before it.
                deadline = time.monotonic() + 10
                while out.find(PROMPT.encode(), seen) < 0 and guest.poll() is None and time.monotonic() < deadline:
                    time.sleep(.005)
                seen = len(out)
            try:
                guest.stdin.write(text.encode())
                guest.stdin.flush()
            except BrokenPipeError:
                break
            time.sleep(pause or 0)
        try:
            guest.wait(40)
        except subprocess.TimeoutExpired:
            guest.kill()
        reader.join()
        return out.decode(errors="replace")


def main(args):
    with TemporaryDirectory() as tmp:
        if args[:1] == ["--replay"]:
            saved = json.loads(Path(args[1]).read_text())
            out = Kitchen(Path(tmp)).type(saved["setup"], saved["bursts"])
            said = wrong(saved["setup"], "".join(text for text, _ in saved["bursts"]).splitlines(), out)
            print(out)
            sys.exit(f"still wrong: {said}" if said else None)
        count, first = int(args[0]) if args else 8, int(args[1]) if args[1:] else 0
        evenings = [(f"seed {seed}", seed, *evening(seed)) for seed in range(first, first + count)]
        plan = [(name, typed, setup, commands, bursts) for name, seed, setup, commands in evenings
                for typed, bursts in typings(seed, commands).items()]
        for setup in SETUPS:
            commands = [READ] * 40 + ["run hello", "quit"]
            plan.append(("forty reads", "all at once", setup, commands, typings(0, commands)["all at once"]))
        kitchen = Kitchen(Path(tmp))
        for name, typed, setup, commands, bursts in plan:
            out = kitchen.type(setup, bursts)
            if said := wrong(setup, commands, out):
                typed_again = json.dumps({"setup": setup, "bursts": bursts})
                FAILURE.write_text(typed_again + "\n")
                screen = out.split("@clock:")[0].splitlines()
                sys.exit(f"{name}, typed {typed}, {setup}: {said}\n{' | '.join(commands)}\n"
                         + "\n".join(["the end of her screen:", *screen[-15:]]) + "\n"
                         f"{FAILURE}:\n{typed_again}\n"
                         f"type it again: python3 rv64/disk/evenings.py --replay {FAILURE}")
        print(f"PASS evenings: {count} from seed {first}, each typed three ways, and {len(SETUPS)} of forty reads")


main(sys.argv[1:])
