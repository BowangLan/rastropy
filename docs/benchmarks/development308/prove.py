"""Prove arithmetic lemmas for the Rust nearest-neighbor traversal."""

import z3 as z

from docs.benchmarks.development279.prove import chunks, prove
from docs.benchmarks.development308.prove_rounding import rounding


def index():
    n, a, b, p, i = z.Ints("n start end partition_point i")
    bounds = [1 <= n, n <= 5_000_000, 0 <= a, a < b, b <= n]
    cut = z.If(z.Or(p == a, p == b), (a + b) / 2, p)
    split = [*bounds, b - a > 24, a <= p, p <= b]
    prove("proper split without assuming spatial order", split, z.And(a < cut, cut < b))
    prove(
        "disjoint range cover",
        [*split, a <= i, i < b],
        z.Xor(z.And(a <= i, i < cut), z.And(cut <= i, i < b)),
    )
    prove(
        "entry and coordinate span",
        [*bounds, a <= i, i < b],
        z.And(3 * i + 2 < 3 * n, 24 * i + 24 <= 120_000_000, b < 2**32),
    )
    left = z.Int("left")
    prove(
        "child slots",
        [*bounds, 1 <= left, left + 2 <= n / 4 + 65],
        z.And(left + 1 < n / 4 + 65, left + 1 < 2**32),
    )
    depth, stack = z.Ints("depth stack")
    ascend = [0 <= stack, stack <= depth, depth < 32]
    prove(
        "push fits the stack and increases depth", ascend, z.And(stack < 32, stack + 1 <= depth + 1)
    )
    # On a pop, pending siblings come only from strict ancestors.
    prove("pop cannot underflow", [1 <= stack, stack <= 32], z.And(stack - 1 >= 0, stack - 1 < 32))


def boxes():
    q, lo, hi, x = z.Reals("query low high point")
    gap = z.If(q < lo, lo - q, z.If(q > hi, q - hi, 0))
    prove("one-dimensional box lower bound", [lo <= x, x <= hi], gap * gap <= (x - q) ** 2)
    a, b, c, d = z.Reals("a b c d")
    prove(
        "union encloses both children",
        [a <= b, c <= d, z.Or(z.And(a <= x, x <= b), z.And(c <= x, x <= d))],
        z.And(z.If(a < c, a, c) <= x, x <= z.If(b > d, b, d)),
    )
    # Squared triangle bound applied to each coordinate, then summed.
    prove("squared triangle certificate", [], (a + b) ** 2 + (a - b) ** 2 == 2 * a * a + 2 * b * b)
    outside, move, radius = z.Reals("excluded_minimum displacement_sq radius_sq")
    prove(
        "a reused root excludes every nearby outsider",
        [
            outside > 0,
            move >= 0,
            radius >= 0,
            move < outside * 24 / 100,
            radius < outside * 24 / 100,
        ],
        2 * (move + radius) < outside,
    )
    err = z.Real("relative_error")
    # Even with multiplicative error in each complete squared distance,
    # the .24 factor leaves slack. The error budget is an assumption.
    prove(
        "relative error headroom",
        [0 <= err, err <= z.RealVal("0.001")],
        4 * 24 * (1 + err) < 100 * (1 - err),
    )


def candidates():
    best, second, d, lower = z.Reals("best second candidate bound")

    def margin(x):
        return x * z.RealVal("1.00000001") + z.RealVal("1e-290")

    # nearest and runner-up distances before examining the next point
    state = [0 <= best, best <= second, d >= 0]
    prove(
        "better candidate resets uniqueness",
        [*state, d < best],
        (best > margin(d)) == z.And(best > margin(d), second > margin(d)),
    )
    prove(
        "runner-up outside threshold preserves uniqueness",
        [*state, best <= d],
        (z.If(d < second, d, second) > margin(best))
        == z.And(d > margin(best), second > margin(best)),
    )
    prove(
        "earlier pruned node cannot contain winner or close tie",
        [*state, d <= best, lower > margin(best)],
        lower > margin(d),
    )
    prove("positive margin covers the incumbent", [best >= 0], margin(best) > best)


if __name__ == "__main__":
    chunks()
    index()
    boxes()
    candidates()
    rounding()
