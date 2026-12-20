"""Small integer proof obligations for stable FITS compaction, independent of PyO3."""

from z3 import And, If, Implies, Ints, Not, Solver, unsat


def prove(assumptions, claim):
    solver = Solver()
    solver.add(*assumptions, Not(claim))
    if solver.check() != unsat:
        raise ValueError(str(solver))
    print("unsat")


# At entry i, r is the next destination and d counts deletions in [0,i).
i, j, r, d, g, drop = Ints("i j r d g drop")
limit = 262144
base = [i == 0, d == 0, r == 0]
prove(base, r == i - d)
step = [0 <= i, i < limit, 0 <= d, d <= i, r == i - d, 0 <= drop, drop <= 1]
next_r = If(drop == 1, r, r + 1)
prove(
    step,
    And(
        next_r == i + 1 - (d + drop),
        0 <= next_r,
        next_r <= limit,
        Implies(drop == 0, And(0 <= r, r <= i, r < limit)),
    ),
)
# If i and j survive, g counts deleted cards strictly between them.
prove(
    [i >= 0, i < j, j < limit, 0 <= d, d <= i, 0 <= g, g <= j - i - 1],
    And(i - d < j - d - g, j - d - g <= j),
)
# Sorted list ending at j with undecremented last entry. No earlier entry moves.
prove([0 <= i, i <= j, j < limit, 0 <= d, d <= g, g <= j, j - g == j], And(d == 0, i - d == i))
# A matching name with multiplicity n loses the first occurrence exactly once.
n, k = Ints("n k")
prove(
    [0 < n, n <= limit, 0 <= k, k < n],
    And((k == 0) == (k - 1 < 0), Implies(k > 0, And(0 <= k - 1, k - 1 < n - 1))),
)
# No one-, two- or three-digit canonical decimal suffix can alias another.
a, b, c, x, y, z = Ints("a b c x y z")


def decimal(a, b, c):
    return a * 100 + b * 10 + c


prove(
    [And(v >= 0, v <= 9) for v in (a, b, c, x, y, z)] + [decimal(a, b, c) == decimal(x, y, z)],
    And(a == x, b == y, c == z),
)
