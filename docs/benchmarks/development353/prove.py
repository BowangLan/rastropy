"""Prove selected comparison, counter and placement implications."""

from z3 import (
    FP,
    ULE,
    And,
    BitVec,
    BitVecVal,
    Bool,
    Float64,
    If,
    Implies,
    Int,
    Not,
    Or,
    Solver,
    Sum,
    fpIsInf,
    fpIsNaN,
    fpLT,
    sat,
    unsat,
)


def prove(label, assumptions, claim):
    s = Solver()
    s.set(timeout=15000)
    s.add(*assumptions)
    assert s.check() == sat, label
    s.add(Not(claim))
    if s.check() != unsat:
        raise AssertionError(label)
    print("Proved", label)


lo, x, hi = [FP(name, Float64()) for name in ("lower", "point", "upper")]
inside = And(fpLT(lo, x), fpLT(x, hi))
prove(
    "nonfinite or unordered components cannot pass",
    [],
    Implies(Or(fpIsInf(x), fpIsNaN(x), fpIsNaN(lo), fpIsNaN(hi), Not(fpLT(lo, hi))), Not(inside)),
)

# Masks are all set for true, all clear for false. In each 128-bit half
# the permutation with immediate 0b1111 broadcasts its odd (y) lane.
low = [Bool("low" + str(i)) for i in range(4)]
high = [Bool("high" + str(i)) for i in range(4)]
ones = BitVecVal(-1, 64)
z = BitVecVal(0, 64)
mask = [If(left, ones, z) & If(h, ones, z) for left, h in zip(low, high, strict=True)]
pairs = [v & mask[(i // 2) * 2 + ((15 >> i) & 1)] for i, v in enumerate(mask)]
for i in (0, 2):
    prior = BitVec("prior" + str(i), 64)
    succeeds = And(low[i], high[i], low[i + 1], high[i + 1])
    prove(
        f"counter lane {i} matches one ordered pair",
        [ULE(prior, 2**23 - 1)],
        And(
            prior - pairs[i] == prior + If(succeeds, BitVecVal(1, 64), z),
            ULE(prior - pairs[i], 2**23),
        ),
    )

n, first, second, tail = [Int(k) for k in ("n", "first", "second", "tail")]
prove(
    "sum of both counters and the scalar tail fits the array",
    [
        n >= 256,
        n <= 2**24,
        first >= 0,
        second >= 0,
        first <= n / 2,
        second <= n / 2,
        tail >= 0,
        tail <= n % 2,
    ],
    And(first + second + tail >= 0, first + second + tail <= n, first + second + tail < 2**31),
)

# The Matplotlib placement loop retains the minimum tuple (score, index,
# coordinates) and exits on zero. Model a single iteration of this loop.
stock, fast, previous, best = [Int(k) for k in ("stock", "fast", "previous", "best")]
other = [Int("other" + str(i)) for i in range(3)]
a, b = stock + Sum(other), fast + Sum(other)
prove(
    "same stop decision and stable tie selection at each step",
    [stock == fast, previous == best],
    And((a == 0) == (b == 0), (a < previous) == (b < best)),
)
