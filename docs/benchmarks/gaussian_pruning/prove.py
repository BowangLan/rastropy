"""Check conditional real-arithmetic lemmas. See PROOF.md for the binary64 assumptions."""

import z3 as z


def prove(label, assumptions, result):
    solver = z.SolverFor("QF_NRA")
    solver.set(timeout=20_000)
    solver.add(*assumptions)
    if solver.check() != z.sat:
        raise AssertionError(f"inconsistent or undecided assumptions for {label}")
    solver.add(z.Not(result))
    status = solver.check()
    if status != z.unsat:
        raise AssertionError(f"{label} failed with {status}")
    print("proved", label)


def main():
    a, b, m = z.Reals("a b mean")
    fixed = 2 * b * m - a * m * m
    prove(
        "the best constant mean and its loss, after clearing 2A",
        [a > 0],
        z.And(b**2 - a * fixed == (b - a * m) ** 2, b**2 >= a * fixed),
    )
    # Unit for the next two queries is eps*M. i and j are prefix lengths.
    i, j, prev, fit, add = z.Reals("i j prev fit add")
    prove(
        "prefix error propagation across one candidate",
        [i >= 0, j >= i + 1, z.Abs(prev) <= 16 * i, z.Abs(fit) <= 8 * (j - i), z.Abs(add) <= 8],
        z.Abs(prev + fit + add) <= 16 * j,
    )
    # Unit in the remaining score comparisons is d*M.
    high, low, ref_high, ref_low = z.Reals("high low ref_high ref_low")
    prove(
        "separated scores imply a unique reference winner",
        [high - low > 120, z.Abs(high - ref_high) <= 16, z.Abs(low - ref_low) <= 16],
        ref_high > ref_low,
    )
    proposed, actual, err_i, err_j, loss, advantage = z.Reals(
        "proposed actual err_i err_j loss advantage"
    )
    errors = [z.Abs(proposed - actual) <= 36, z.Abs(err_i) <= 8, z.Abs(err_j) <= 8, loss >= 0]
    prove(
        "necessary inequality for an older start at its own best future mean",
        [*errors, advantage >= 0, advantage <= actual - loss + err_i - err_j],
        loss <= proposed + 52,
    )
    prove(
        "necessary inequality for the new start at its own best future mean",
        [*errors, advantage <= 0, advantage >= actual - loss + err_i - err_j],
        loss >= proposed - 52,
    )
    prove(
        "an improvement too small to pay for any split",
        [
            z.Abs(proposed - actual) <= 8,
            actual >= 0,
            advantage <= actual + 24,
            proposed + 120 < m,
        ],
        advantage < m,
    )
    # u=d*M. R and r are radii in units of sqrt(p/A), both bounded by 2.
    # Differences of squared radii exceed twice the score gap divided by p.
    r, R, v = z.Reals("smaller larger unit_over_prior")
    prove(
        "the 128-unit guard covers endpoint errors including cancellation",
        [v > 0, r >= 0, r <= 2, R >= 0, R <= 2, R**2 - r**2 >= 2 * (128 - 4 - 52) * v],
        R - r > 10 * v,
    )
    # A single fixed mean must survive every constraint. Open gaps may not
    # be bridged merely because both pieces exclude part of the interval.
    left, right, x, y = z.Reals("left right x y")
    prove(
        "union of overlapping forbidden intervals leaves no gap",
        [
            left <= right,
            x <= y,
            x <= right,
            y >= left,
            z.Or(m >= left, m >= x),
            z.Or(m <= right, m <= y),
        ],
        z.Or(z.And(m >= left, m <= right), z.And(m >= x, m <= y)),
    )


if __name__ == "__main__":
    main()
