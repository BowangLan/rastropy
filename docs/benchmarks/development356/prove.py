"""Conditional checks on rounded intermediates, table size and RGBA offsets."""

from z3 import Abs, And, If, Int, Not, Or, Real, Solver, ToInt, sat, unsat


def prove(label, premises, claim):
    s = Solver()
    s.set(timeout=10000)
    s.add(*premises)
    if s.check() != sat:
        raise ValueError("unsatisfied premises for " + label)
    s.add(Not(claim))
    if s.check() != unsat:
        raise ValueError("unproved " + label)
    print("Proved", label)


# Bound each rounded result conservatively by 2 * |exact| + 1. The
# inequalities bound the exact inputs to each binary64 rounding step.
diff, quotient, product, span = map(Real, ("difference", "normalized", "scaled", "span"))
n = Int("palette")
limits = [span * 2 * 10**100 >= 1, 1 <= n, n <= 65536]
prove(
    "rounded difference divided by span stays in range",
    [*limits, Abs(diff) <= 4 * (10**150 + 10**100) + 1],
    Abs(diff) <= span * 10**251,
)
prove(
    "rounded quotient times palette length stays in range",
    [*limits, Abs(quotient) <= 2 * 10**251 + 1],
    Abs(quotient) * 65536 < 10**257,
)

# Subtraction, division and multiplication use identical operands, ordering
# and binary64 rounding in the two implementations. Treat their common
# rounded product as arbitrary, including negatives and signed-zero values.
adjusted = If(product == n, n - 1, product)
stock = If(adjusted < 0, n, If(adjusted >= n, n + 1, ToInt(adjusted)))
fused = If(product < 0, n, If(product > n, n + 1, If(ToInt(product) < n, ToInt(product), n - 1)))
prove(
    "the same palette row including endpoint, under and over",
    [1 <= n, n <= 65536],
    And(stock == fused, 0 <= fused, fused < n + 2),
)
row, pixel, count, width = map(Int, ("row", "pixel", "count", "width"))
prove(
    "palette and output byte offsets",
    [
        1 <= n,
        n <= 65536,
        0 <= row,
        row < n + 2,
        0 <= pixel,
        pixel < count,
        count <= 2**26,
        Or(width == 4, width == 32),
    ],
    And((row + 1) * width <= (n + 3) * width, (pixel + 1) * width <= 2**31),
)
