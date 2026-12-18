"""Check arithmetic and induction steps in the masked reduction model."""

from z3 import (
    And,
    BitVecSort,
    Bool,
    Consts,
    Function,
    If,
    Implies,
    Ints,
    Not,
    Solver,
    unsat,
)


def prove(name, hypotheses, conclusion):
    solver = Solver()
    solver.set(timeout=20000)
    solver.add(*hypotheses, Not(conclusion))
    if solver.check() != unsat:
        raise RuntimeError(f"Could not prove {name}: {solver}")
    print("Proved", name)


j, k, w, rows, plane = Ints("j k width rows plane")
n = w * rows
i = j * w + k
domain = [
    1 <= w,
    w <= 8192,
    1 <= rows,
    rows <= 1024,
    n <= 2**20,
    0 <= j,
    j < rows,
    0 <= k,
    k < w,
    0 <= plane,
    plane < 3,
]
prove(
    "row-major lookup and plane bounds",
    domain,
    And(
        j * w <= i,
        i < (j + 1) * w,
        0 <= i,
        i < n,
        plane * n <= plane * n + i,
        plane * n + i < (plane + 1) * n,
        plane * n + i < 3 * 2**20,
    ),
)

# Selection at the next index appends precisely the next item in both
# descriptions. Leave the sample and the sequence representation arbitrary.
state = BitVecSort(64)
append = Function("append", state, state, state)

old, prefix, value, sample = Consts("old prefix value sample", state)
keep = Bool("keep")
rank, length = Ints("rank length")
prove(
    "prefix selection and cardinality",
    [0 <= k, k < w, length == rank, 0 <= rank, rank <= k, old == prefix, value == sample],
    And(
        If(keep, append(old, value), old) == If(keep, append(prefix, sample), prefix),
        If(keep, length + 1, length) == rank + If(keep, 1, 0),
        If(keep, length + 1, length) <= k + 1,
    ),
)

size, pos = Ints("size pos")
stop = size - size % 8
prove(
    "eight accumulators and a disjoint tail",
    [8 <= size, size <= 128, 0 <= pos, pos < size],
    And(
        8 <= stop,
        stop <= size,
        0 <= size - stop,
        size - stop < 8,
        Implies(pos < stop, And(pos / 8 < stop / 8, pos == 8 * (pos / 8) + pos % 8)),
        Implies(pos >= stop, And(pos - stop >= 0, pos - stop < 7)),
    ),
)
mid = size / 2 - (size / 2) % 8
prove(
    "aligned recursive split covers each position once and terminates",
    [129 <= size, size <= 8192, 0 <= pos, pos < size],
    And(
        mid > 0,
        mid < size,
        mid % 8 == 0,
        0 < size - mid,
        size - mid < size,
        (pos < mid) != And(pos - mid >= 0, pos - mid < size - mid),
    ),
)

add = Function("binary64_add", state, state, state)
prove(
    "ordered outer fold under identical row sums",
    [old == prefix, value == sample],
    add(old, value) == add(prefix, sample),
)
