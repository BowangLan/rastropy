"""Model the extra invariants needed for reading cache pairs without copies."""

from z3 import And, BitVecs, If, Ints, Not, Or, Solver, unsat


def prove(claim, *assumptions):
    solver = Solver()
    solver.set(timeout=10000)
    solver.add(*assumptions, Not(claim))
    if solver.check() != unsat:
        raise AssertionError(solver)


if __name__ == "__main__":
    # One step of an OR reduction. Base case diff=0, applied to every pair.
    diff, x, y, expected_x, expected_y = BitVecs("diff x y expected_x expected_y", 64)
    changed = diff | (x ^ expected_x) | (y ^ expected_y)
    prove((changed == 0) == And(diff == 0, x == expected_x, y == expected_y))
    h, w, row, col, k, n = Ints("h w row col k n")
    domain = And(2 <= w, 2 <= h, h * w <= 2**24)
    prove(
        And(k >= 0, k < n),
        domain,
        n == h * w,
        row >= 0,
        row < h,
        col >= 0,
        col < w,
        k == row * w + col,
    )
    # The first nonzero y in a regular grid starts at row one.
    prove((row == 0) == (k < w), domain, row >= 0, row < h, col >= 0, col < w, k == row * w + col)
    # Both flattened representations address elements inside a 2n-vector.
    valid = And(1 <= n, n <= 2**24, 0 <= k, k < n)
    prove(And(2 * k >= 0, 2 * k + 1 < 2 * n, n + k < 2 * n, 16 * n < 2**31), valid)
    # Axis 0 is y, axis 1 is x in Reproject's stack. The cache is xy.
    axis = Ints("axis")[0]
    cached = 2 * k + 1 - axis
    stacked = axis * n + k
    prove(
        And(cached / 2 == k, cached % 2 == 1 - axis, stacked == If(axis == 0, k, n + k)),
        valid,
        Or(axis == 0, axis == 1),
    )
    print("Proved five grid recognition, indexing and layout obligations")
