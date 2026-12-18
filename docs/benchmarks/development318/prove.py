"""Prove index, angular range and epoch-key obligations over Z3 models."""

from z3 import And, BitVecs, Concat, If, Ints, Not, Reals, Solver, unsat


def check(name, assumptions, claim):
    s = Solver()
    s.add(*assumptions, Not(claim))
    s.set(timeout=10000)
    if s.check() != unsat:
        raise AssertionError(name)
    print("Verified", name)


def main():
    n, i, j, a, b = Ints("n i j a b")
    premises = [1 <= n, n <= 2**23, 0 <= i, i < n, 0 <= a, a < 2]
    for order, first, other in (
        ("planar", a * n + i, b * n + j),
        ("interleaved", 2 * i + a, 2 * j + b),
    ):
        check(
            order + " byte bounds", premises, And(0 <= first, first < 2 * n, 8 * first + 7 < 2**27)
        )
        check(
            order + " disjoint lanes",
            [*premises, 0 <= j, j < n, 0 <= b, b < 2, first == other],
            And(a == b, i == j),
        )
    x, t = Reals("angle turn")
    shifted = If(x < 0, x + t, x)
    wrapped = If(shifted >= t, shifted - t, shifted)
    domain = [t > 0, -t <= x, x < 2 * t]
    check("one turn is sufficient", domain, And(wrapped >= 0, wrapped < t))
    check("preserve in-range angle", [*domain, x >= 0, x < t], wrapped == x)
    check("periodicity", [*domain, x >= t], wrapped == x - t)
    check("negative angle", [*domain, x < 0], wrapped == x + t)
    check("rounded seam correction", [t > 0, x == t], wrapped == 0)
    d1, d2, e1, e2 = BitVecs("d1 d2 e1 e2", 64)
    check(
        "two separate TT parts", [], (Concat(d1, d2) == Concat(e1, e2)) == And(d1 == e1, d2 == e2)
    )
    size, block = Ints("size block")
    batches = (size - 1) / block + 1
    check(
        "last block bounds",
        [size > 0, block > 0],
        And((batches - 1) * block < size, size <= batches * block),
    )


if __name__ == "__main__":
    main()
