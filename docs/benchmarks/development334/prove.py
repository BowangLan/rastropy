"""Conditional algebraic lemmas for scalar rows. No solver runs in the library."""

from z3 import Array, BitVec, BitVecVal, Concat, Extract, If, Ints, IntSort, Not, Solver, unsat


def prove(name, assumptions, claim):
    s = Solver()
    s.add(*assumptions)
    s.add(Not(claim))
    if s.check() != unsat:
        raise ValueError(name)
    print("Proved", name)


def reverse(value, width):
    return Concat(*(Extract(8 * i + 7, 8 * i, value) for i in range(width)))


n, m, i, j, other, col = Ints("n m i j other col")
domain = [
    1 <= m,
    m <= 128,
    128 <= n,
    n <= 4_000_000,
    n * m <= 32_000_000,
    0 <= i,
    i < n,
    0 <= j,
    j < m,
]
prove("transpose offsets are bounded", domain, (j * n + i < 32_000_000) & (j * n + i >= 0))
prove(
    "different cells have different output offsets",
    domain + [0 <= other, other < n, 0 <= col, col < m, j * n + i == col * n + other],
    (i == other) & (j == col),
)
data = Array("input", IntSort(), IntSort())
order = Array("index", IntSort(), IntSort())
length, step, start = Ints("length step start")
gathered = data[start + step * order[i]]
prove(
    "duplicate references read identical bits even for negative strides",
    domain + [0 <= order[i], order[i] < length, 0 <= other, other < n, order[i] == order[other]],
    gathered == data[start + step * order[other]],
)
byte = BitVec("byte", 8)
boolean = If(byte == 0, BitVecVal(0, 8), BitVecVal(1, 8))
prove(
    "canonical bool preserves truth and uses one bit",
    [],
    ((boolean != 0) == (byte != 0)) & ((boolean & 254) == 0),
)
for width in (2, 4, 8):
    raw = BitVec("raw", 8 * width)
    prove(
        f"endian conversion is reversible for {width}-byte components",
        [],
        reverse(reverse(raw, width), width) == raw,
    )
