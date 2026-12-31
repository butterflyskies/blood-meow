# The cat inspector

Reads a cat before you let it in the house. It never runs the program.

```sh
./meow inspect FILE...
```

A cat may come in only if:

- every `jump`, `unless` and `call` goes forward, so it can't loop or recurse
- there is only one cat: no `fiber`, `resume` or `yield`
- it uses the 31 base instructions and no `sys` calls

It reads the whole program, including lines that would never run. So it turns away
some harmless cats. `nine-lives.meow` is one of them. Its loop always ends, but the
inspector pushes it off the table for chasing its own tail.

Coming in doesn't mean the cat is well behaved. It can still fail partway or print a lot.
It can't loop, but it can still take a very long time: calls that go forward can branch
until the VM's million-instruction limit stops the cat.

Exit status: 0 if every cat may come in, 1 if any was pushed off the table, and 2 if a
file couldn't be read. The probes have their own verifier; see the main README.
