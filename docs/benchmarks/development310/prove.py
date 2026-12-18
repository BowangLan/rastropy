"""Arithmetic lemmas for translated row indexing and the exceptional-value guard."""

from z3 import UGE, ULE, And, BitVecs, If, Ints, Not, Or, Solver, unsat


def prove(claim, *domain):
    solver = Solver()
    solver.set(timeout=10000)
    solver.add(*domain, Not(claim))
    if solver.check() != unsat:
        raise ValueError(str(solver))


def check():
    # Each chunk gets a disjoint subinterval of [0,n). An unused tail
    # chunk has no row in the domain. Sizes include nondivisible n.
    n, row, size = Ints("n row size")
    valid = And(1 <= n, n <= 2**26, 0 <= row, row < n)
    for workers in range(1, 9):
        chunk = (n + workers - 1) / workers
        hits = [If(And(i * chunk <= row, row < (i + 1) * chunk), 1, 0) for i in range(workers)]
        prove(sum(hits) == 1, valid)
    index = If(size == 1, 0, row)
    prove(And(index >= 0, index < size), valid, Or(size == 1, size == n))
    for step in (8, 24):
        prove(
            And(step * index + 8 <= (size - 1) * step + 8, (size - 1) * step + 8 < 2**31),
            valid,
            Or(size == 1, size == n),
        )

    # The two sign bits are intentionally retained for payload agreement.
    a, b = BitVecs("a b", 64)

    def ordinary(x):
        return ULE(x & 0x7FFFFFFFFFFFFFFF, (1023 + 400) << 52)

    def quiet(x):
        return UGE(x & 0x7FFFFFFFFFFFFFFF, 0x7FF8000000000000)

    def ieee_quiet(x):
        return (x & 0x7FF8000000000000) == 0x7FF8000000000000

    accepted = And(
        Or(ordinary(a), quiet(a)), Or(ordinary(b), quiet(b)), Or(ordinary(a), ordinary(b), a == b)
    )
    exceptional = Or(Not(ordinary(a)), Not(ordinary(b)))
    copied = If(quiet(a), a, b)
    prove(
        And(ieee_quiet(copied), Or(ordinary(a), copied == a), Or(ordinary(b), copied == b)),
        accepted,
        exceptional,
    )
    prove(Not(accepted), ieee_quiet(a), ieee_quiet(b), a != b)
    print("Proved 8 partitions, scalar indexing, 2 stride bounds and 2 NaN guard lemmas")


if __name__ == "__main__":
    check()
