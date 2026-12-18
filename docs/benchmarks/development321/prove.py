"""Conditional SMT proof of position preservation and batch arithmetic."""

from z3 import (
    Array,
    BitVec,
    BitVecSort,
    Bool,
    Function,
    If,
    Int,
    IntSort,
    Or,
    Real,
    Select,
    Solver,
    Store,
    sat,
    unsat,
)


def prove(name, assumptions, failure):
    solver = Solver()
    solver.add(*assumptions)
    assert solver.check() == sat, name
    solver.add(failure)
    if solver.check() != unsat:
        raise AssertionError(name)
    print("Proved", name)


def lanes(bits):
    word = BitVecSort(bits)
    i = Int("i")
    n = Int("count")
    missing = Bool("missing")
    x = BitVec("x", bits)
    center = BitVec("center", bits)
    subtract = Function("subtract", word, word, word)
    square = Function("square", word, word)
    previous = Array("previous", IntSort(), word)
    # Induction step for one lane. Prefix equality and count equality are
    # assumed at the loop head. The empty prefix is equal by construction.
    ref1 = Store(previous, i, If(missing, 0, x))
    fast1 = If(missing, Store(previous, i, 0), Store(previous, i, x))
    prove(
        f"{bits}-bit first pass",
        [n >= 0, n <= i, i < 4096],
        Or(
            ref1 != fast1,
            n + If(missing, 0, 1) != If(missing, n, n + 1),
            n + If(missing, 0, 1) > 4096,
        ),
    )
    # NumPy centers all entries then resets missing differences to zero.
    # Rust leaves the zero from pass one at such positions.
    diff = If(missing, 0, subtract(Select(ref1, i), center))
    ref2 = Store(previous, i, square(diff))
    fast2 = If(
        missing,
        Store(previous, i, Select(fast1, i)),
        Store(previous, i, square(subtract(x, center))),
    )
    prove(f"{bits}-bit centered lanes", [square(0) == 0], ref2 != fast2)


def main():
    lanes(32)
    lanes(64)
    start, lo, hi, end = (Int(k) for k in ("start", "lo", "hi", "end"))
    axis = [0 <= start, start <= lo, lo < hi, hi <= end, end <= 32000000, end - start <= 10000000]
    prove(
        "intp starts within a complete batch",
        axis,
        Or(
            lo - start < 0,
            hi - start > 10000000,
            (hi - start) - (lo - start) != hi - lo,
            (lo - start) + start != lo,
            (hi - start) + start != hi,
        ),
    )
    width = Int("width")
    mid = (width / 16) * 8
    prove(
        "pairwise recursion decreases",
        [width >= 129, width <= 4096],
        Or(mid <= 0, mid >= width, width - mid >= width, mid % 8 != 0),
    )
    d = Real("abs_delta")
    prove(
        "binary32 real square bounds",
        [d * (2**63) >= 1, d <= 2**56],
        Or(d * d * (2**126) < 1, 4096 * d * d > 2**124),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
