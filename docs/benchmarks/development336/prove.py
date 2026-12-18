"""Check the integer arithmetic behind position packing and dense relabeling."""

from z3 import Array, BitVec, BitVecVal, BV2Int, Ints, IntSort, Not, Solver, Store, unsat


def prove(label, assumptions, conclusion):
    solver = Solver()
    solver.add(*assumptions)
    solver.add(Not(conclusion))
    if solver.check() != unsat:
        raise ValueError(label)
    print("Proved", label)


n, k, i, j, old, other = Ints("n k i j old other")
limits = [1 <= n, n <= 10_000_000, 128 <= k, k <= 4_000_000, 0 <= old, old < n, 0 <= i, i < k]
word = BitVec("row", 64)
prove(
    "signed and unsigned interpretations agree on a nonnegative position",
    [word >= 0, word < BitVecVal(10_000_000, 64)],
    BV2Int(word, True) == BV2Int(word),
)
prove("the position buffer is bounded", limits, (8 * i + 7 < 32_000_000) & (8 * i >= 0))
source = Array("source", IntSort(), IntSort())
request = Array("request", IntSort(), IntSort())
packed = Array("packed", IntSort(), IntSort())
# Inductive step for building the contiguous intp vector.
written = Store(packed, i, request[i])
prove(
    "the new cell selects the requested row",
    limits + [request[i] == old],
    source[written[i]] == source[old],
)
prove(
    "a later write leaves earlier cells unchanged",
    limits + [0 <= j, j < i],
    written[j] == packed[j],
)
inverse = Array("inverse", IntSort(), IntSort())
new = Store(inverse, old, i)
prove("an inverse update yields the new row number", limits, new[old] == i)
prove(
    "an inverse update preserves every other row",
    limits + [0 <= other, other < n, old != other],
    new[other] == inverse[other],
)
prove(
    "different requested rows cannot share an inverse position",
    limits
    + [
        i == inverse[old],
        j == inverse[other],
        0 <= other,
        other < n,
        request[i] == old,
        request[j] == other,
        old != other,
    ],
    i != j,
)
rank, remaining = Ints("rank remaining")
prove(
    "each retained label fits in the output vector",
    limits + [rank >= 0, remaining > 0, rank + remaining == k],
    (rank < k) & (rank + 1 <= k),
)
