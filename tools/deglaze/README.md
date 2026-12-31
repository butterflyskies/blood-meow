# Deglaze · Curiosity Fond reader

Save [index.html](index.html) as a raw file and open it in a browser with
BigInt support. No server, packages or network needed.

**Child crash** opens the exact [RV64 regression fixture](../../rv64/test.sh).
The [child](../../tests/child-crash.masm) underflows its stack. Slot 1 is
current; slot 0 still holds the parent's 7. Both tracing PIDs are zero.

**Open capture** or **Paste** one serial capture (up to 1 MiB, LF or CRLF).
Keep the `!` before the [Fond header](../../REFERENCE.md) and the final
newline. Earlier kitchen chatter is ignored. An optional `@line:N` immediately
after the header reports a one-based source line, not a machine PC.

Deglaze stops at the first malformed pair. Even a well-formed prefix might
be cut short: there is no end marker. The dump has no generation, recovery
record or parent links. It cannot prove a restart or identify a later occupant.

Run `node --test tools/deglaze/test.mjs` from the repository root (Node 20+).
