"""Discharge arithmetic obligations for dense_names and ascii_bytes."""

from z3 import And, BitVecs, Concat, Extract, If, Ints, Not, Solver, ZeroExt, unsat


def prove(label, domain, statement):
    solver = Solver()
    solver.add(*domain, Not(statement))
    if solver.check() != unsat:
        raise AssertionError(label)
    print("Proved", label)


prior, pair = BitVecs("prior pair", 64)
mask = 0xFFFFFF80FFFFFF80
lo, hi = Extract(31, 0, pair), Extract(63, 32, pair)
ascii_pair = And(Extract(31, 7, lo) == 0, Extract(31, 7, hi) == 0)
prove(
    "one OR step rejects exactly a previous error or non-ASCII code point",
    [],
    ((prior | pair) & mask == 0) == And(prior & mask == 0, ascii_pair),
)
prove(
    "narrowing both accepted lanes is reversible",
    [ascii_pair],
    Concat(ZeroExt(24, Extract(7, 0, hi)), ZeroExt(24, Extract(7, 0, lo))) == pair,
)
prove(
    "the final odd lane also participates",
    [],
    ((prior | ZeroExt(32, lo)) & mask == 0) == And(prior & mask == 0, Extract(31, 7, lo) == 0),
)

n, q, w, start, end, used = Ints("n q w start end used")
domain = [n >= 1, n <= 32_000_000, q >= 64, q <= 2_000_000, 8 <= w, w <= 32]
needed = If(2 * n < 4 * q, 2 * n, 4 * q)
prove(
    "capacity before rounding fits a power of two no larger than 2^23",
    domain,
    And(2 <= needed, needed <= 2**23),
)
prove(
    "nonempty run has a nonzero u32 end and in-bounds byte slices",
    [*domain, start >= 0, start < end, end <= n],
    And(end > 0, end < 2**32, start * w >= 0, (start + 1) * w <= n * w, n * w < 2**31),
)
prove(
    "a successful append preserves the answer budget",
    [0 <= used, used <= 4_000_000, start < end, end - start <= 4_000_000 - used],
    And(used < used + end - start, used + end - start <= 4_000_000),
)
# Tiny tables can wrap within 48 probes. They need only insert each run once.
# Model both insertion and search as the same cyclic walk.
base, step = Ints("base step")
for bits in range(1, 24):
    size = 1 << bits
    prove(
        f"cyclic offset stays in range for 2^{bits} buckets",
        [0 <= base, base < size, 0 <= step, step < 48],
        And(base + step < 2**32, (base + step) % size >= 0, (base + step) % size < size),
    )
