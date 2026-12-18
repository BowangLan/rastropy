"""Symbolic checks of matrix address, update and range invariants."""

from z3 import (
    UGE,
    ULT,
    And,
    BitVec,
    Bools,
    If,
    Ints,
    Not,
    Or,
    Solver,
    unsat,
)


def prove(name, assumptions, claim):
    solver = Solver()
    solver.set(timeout=20_000)
    solver.add(*assumptions, Not(claim))
    if solver.check() != unsat:
        raise AssertionError((name, solver))
    print("No counterexample for", name)


def main():
    n, i, j, a, b = Ints("n i j a b")
    shape = [n >= 1, n <= 1024]
    cell = [*shape, i >= 0, i < n, j >= 0, j < n]
    prove(
        "addresses fit a 32-bit byte offset",
        cell,
        And(i * n + j >= 0, i * n + j < n * n, 8 * (i * n + j) + 7 < 2**31),
    )
    # For distinct rows the entire earlier row precedes the later row.
    prove("ordered row ranges", [*cell, i < a, a < n, b >= 0, b < n], i * n + j < a * n + b)
    prove("distinct columns", [*cell, j != b], i * n + j != i * n + b)
    row, col, close = Bools("row col close")
    old, block = Ints("old block")
    after_row = If(And(Not(close), row), 0, old)
    after_col = If(And(Not(close), col), 0, after_row)
    actual = If(And(row, col), block, after_col)
    expected = If(And(row, col), block, If(Or(close, Not(Or(row, col))), old, 0))
    prove("cell contents after two clears and a scatter", [], actual == expected)

    word = BitVec("input", 64)
    mag = word & 0x7FFF_FFFF_FFFF_FFFF
    lo, hi = (1023 - 450) << 52, (1023 + 450) << 52
    accepted = Not(And(UGE(mag - lo, hi - lo), mag != 0))
    prove(
        "finite magnitude or signed zero",
        [],
        accepted == Or(mag == 0, And(UGE(mag, lo), ULT(mag, hi))),
    )


if __name__ == "__main__":
    main()
