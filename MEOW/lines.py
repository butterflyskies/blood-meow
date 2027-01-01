"""Emit the lines application as MASM. It counts LF bytes, not display rows."""
def count(index):
    # Accumulator stays under the comparison; eq produces exactly zero or one.
    return f"load 0\n{index}\nget\nnum 10\neq\nadd\n"


def block(width, smaller):
    offsets = count("load 1") + "".join(
        count(f"load 1\nnum {i}\nadd") for i in range(1, width))
    return f"""label block{width}
load 1
num {width-1}
add
load 2
lt
unless {smaller}
{offsets}load 1
num {width}
add
store 1
jump block{width}
"""


def lines():
    # The price of dynamic indexing is two extra instructions per byte.
    # At 512 bytes, even eight instructions each leaves nothing for control.
    # Peel 160 fixed offsets when safe, saving 320 for the loops and protocol.
    first = "".join(count(f"num {i}") for i in range(160))
    return f"""# Drop the first resume word. Report zero or a negative status as is.
drop
store 2
num 0
load 2
lt
unless status
load 2
yield_value
dup
store 0
size
load 2
eq
unless wrong_size
# Stack: count. Local 0: copy, 1: cursor, 2: byte length.
num 0
num 0
store 1
num 159
load 2
lt
unless block32
{first}num 160
store 1
{block(32, "block8")}{block(8, "tail")}label tail
load 1
load 2
lt
unless done
{count("load 1")}load 1
num 1
add
store 1
jump tail
label done
say
ret
label status
load 2
say
ret
label wrong_size
text "wrong file size"
fail
"""


if __name__ == "__main__":
    print(lines(), end="")
