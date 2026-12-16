"""Check integer traversal and the last real-arithmetic implication of the score bound."""

import z3 as z


def prove(name, premises, claim):
    solver = z.Solver()
    solver.set(timeout=15000)
    solver.add(*premises)
    if solver.check() != z.sat:
        raise AssertionError(f"{name}: no witness for assumptions")
    solver.add(z.Not(claim))
    if solver.check() != z.unsat:
        raise AssertionError(f"{name}: counterexample or unknown")
    print(name, "proved")


def blocks():
    n, i, j, block, lane = z.Ints("n i j block lane")
    point = [2 <= n, n <= 2_000_000, 0 <= i, i < n]
    tail = 8 * (n / 8)
    prove("Tail bounds", point, z.And(tail <= n, n - tail < 8))
    prove(
        "Full groups of eight",
        [*point, i < tail],
        z.And(8 * (i / 8) + i % 8 == i, 8 * (i / 8) + 7 < n),
    )
    prove(
        "Tail consumes only initialized lanes",
        [*point, i >= tail],
        z.And(i - tail >= 0, i - tail < n - tail, i - tail < 8, i - tail == i % 8),
    )
    prove(
        "Unique location",
        [*point, i == 8 * block + lane, 0 <= lane, lane < 8],
        z.And(block == i / 8, lane == i % 8),
    )
    prove(
        "Collision order",
        [*point, i < j, j < n],
        z.Or(i / 8 < j / 8, z.And(i / 8 == j / 8, i % 8 < j % 8)),
    )


def windows():
    u, a, b, v, width, i, n = z.Ints("u a b v width i n")
    valid = [0 <= u, u < a, a <= b, b < v, v <= n + 1, width > 0]
    first = z.If(u > b - width, u, b - width)
    feasible = z.And(b - a < width, width < v - u)

    def contains(k):
        return z.And(0 <= k, u <= k, k < a, b <= k + width, k + width < v, k + width <= n)

    prove("First feasible start exists", [*valid, feasible], contains(first))
    prove("Necessary bounds and earliest start", [*valid, contains(i)], z.And(feasible, first <= i))
    maximum, outer, prior = z.Ints("maximum outer prior")
    # Inductive step even when arbitrarily many spans between two visits are skipped.
    prove(
        "Discarded widths stay too small",
        [*valid, 0 <= outer, outer <= a, width <= prior, prior <= b - a],
        width <= b - outer,
    )
    k, last = z.Ints("k last")
    widths = z.Function("widths", z.IntSort(), z.IntSort())
    prove(
        "Cursor increment stays in bounds",
        [*valid, 0 <= k, k <= last, widths(last) > b - a, widths(k) <= b - a],
        k + 1 <= last,
    )
    earlier, later = z.Ints("earlier later")
    prove(
        "Earlier width cannot be feasible",
        [*valid, earlier > 0, earlier <= b - a, u <= i, i < a],
        i + earlier < b,
    )
    prove(
        "Larger widths cannot repair a failed upper bound",
        [*valid, width >= v - u, maximum >= later, later >= width, i >= u],
        i + later >= v,
    )


def score():
    w, b = z.Reals("w b")
    prove("Disabled test", [w >= 0, b >= 0], w * (0 - w * b) <= 0)
    x = z.Real("x")
    prove("Depth factor", [0 < x, 2 * x < 1], (1 - x) ** 2 >= 1 - 2 * x)
    # T = B*w, Z = T*(1-2*x), H2 = w²(1-x)²d², M2 = (w*m)².
    t, weighted, h2, m2, left, right = z.Reals("T Z H2 M2 L R")
    tiny = z.Q(1, 10**160)
    margins = [
        t >= z.Q(2, 10**116),
        0 <= weighted,
        weighted <= t,
        m2 >= 0,
        left >= 0,
        h2 >= 0,
        h2 <= (1 + z.Q(1, 10**8)) * left + z.Q(1, 10**13) * m2 + tiny,
        right <= weighted - z.Q(5, 10**8) * t - z.Q(5, 10**13) * m2 + tiny,
    ]
    winner = h2 >= (1 - z.Q(2, 10**12)) * weighted - tiny
    prove("A winner or tie survives", [*margins, winner, right > 0], left >= right)
    prove("Strict rejection excludes a tie", [*margins, left < right], z.Not(winner))


if __name__ == "__main__":
    blocks()
    windows()
    score()
