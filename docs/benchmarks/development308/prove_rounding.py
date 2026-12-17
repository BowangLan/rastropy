"""Conditional binary64 error bounds for nearest.rs, including gradual underflow.

Use exact rationals and an enclosure of round-to-nearest. Inputs to every
rounded operation modeled here have absolute value below 64. An ulp at the
bottom of the binary64 range is 2**-1074. The proof does not assume that a
relative bound holds on subnormal results.
"""

import z3 as z

from docs.benchmarks.development279.prove import prove

U = z.Q(1, 2**53)
TINY = z.Q(1, 2**1074)
SQUARE = (8, 16)
PAIR = (24, 64)
TOTAL = (64, 256)


def binary(x):
    """Use the stored binary constant, not its decimal spelling."""
    return z.Q(*x.as_integer_ratio())


def within(value, exact, factors=(1, 1)):
    rel, absolute = factors
    delta = rel * U * exact + absolute * TINY
    return z.And(value >= 0, exact - delta <= value, value <= exact + delta)


def distances():
    # Magnitudes suffice by symmetry of roundTiesToEven. The true gap
    # between two coordinates or from a coordinate to a box is at most 4.
    gap, diff, sq = z.Reals("gap rounded_difference rounded_square")
    prove(
        "rounded subtraction and multiplication bound a squared component",
        [gap >= 0, gap <= 4, within(diff, gap), within(sq, diff * diff)],
        z.And(diff <= 5, sq <= 17, within(sq, gap * gap, SQUARE)),
    )
    a, b, x, y, result = z.Reals("a b x y result")
    for count, prior, final in ((2, SQUARE, PAIR), (3, PAIR, TOTAL)):
        prove(
            f"error after {count} squared terms",
            [
                0 <= a,
                a <= (count - 1) * 16,
                0 <= b,
                b <= 16,
                within(x, a, prior),
                within(y, b, SQUARE),
                within(result, x + y),
            ],
            z.And(x + y < 49, result < 49, within(result, a + b, final)),
        )


def pruning():
    # margin(d) = fl(fl(d * fl(1 + 1e-8)) + 1e-290)
    factor = binary(1.0 + 1e-8)
    offset = binary(1e-290)
    d, product, pad = z.Reals("d product margin")
    scale = 1 + z.Q(9, 10**9)
    floor = z.Q(9, 10**291)
    prove(
        "margin dominates distance and underflow error",
        [
            0 <= d,
            d <= 49,
            within(product, d * factor),
            within(pad, product + offset),
        ],
        z.And(product < 50, pad < 51, pad >= d * scale + floor),
    )
    winner, other, rival = z.Reals("exact_winner exact_rival computed_rival")
    prove(
        "an accepted winner is strictly nearest in exact Cartesian arithmetic",
        [
            0 <= winner,
            winner <= 48,
            0 <= other,
            other <= 48,
            within(d, winner, TOTAL),
            within(rival, other, TOTAL),
            rival > d * scale + floor,
        ],
        other > winner * (1 + z.Q(8, 10**9)) + z.Q(8, 10**291),
    )

    # A cached subtree omits only points behind an excluded sibling.
    # E is <= each such point's computed squared distance to the old query.
    # Reuse tests both the displacement and the padded seed against radius.
    e, radius, old, move, near = z.Reals("excluded radius old move near")
    old_fp, move_fp, near_fp = z.Reals("old_fp move_fp near_fp")
    prove(
        "reused subtree excludes every point within the rounded radius",
        [
            0 <= e,
            e <= 49,
            within(radius, e * binary(0.24)),
            radius > floor,
            0 <= old,
            old <= 48,
            0 <= move,
            move <= 48,
            0 <= near,
            near <= 48,
            old <= 2 * (move + near),
            within(old_fp, old, TOTAL),
            within(move_fp, move, TOTAL),
            within(near_fp, near, TOTAL),
            old_fp >= e,
            move_fp < radius,
        ],
        near_fp > radius,
    )


def thresholds():
    # Each rounded value must be at least as close as any other
    # representable value, including the other operation's result.
    x, y, rx, ry = z.Reals("x y rx ry")
    prove(
        "deterministic nearest rounding preserves order",
        [
            x <= y,
            z.Implies(x == y, rx == ry),
            (x - rx) ** 2 <= (x - ry) ** 2,
            (y - ry) ** 2 <= (y - rx) ** 2,
        ],
        rx <= ry,
    )
    # The first visited point can be slightly worse than the seed. Its
    # padded limit can therefore increase. All limits still dominate the
    # padded final minimum because the seed is a real candidate.
    minimum, seed, best, pad_min, pad_seed, pad_best = z.Reals(
        "minimum seed best pad_min pad_seed pad_best"
    )
    limit = z.If(best < 0, pad_seed, pad_best)
    prove(
        "seed and every subsequent limit cover the padded global minimum",
        [
            0 <= minimum,
            minimum <= seed,
            z.Or(best == -1, minimum <= best),
            pad_min >= minimum,
            z.Implies(minimum <= seed, pad_min <= pad_seed),
            z.Implies(minimum <= best, pad_min <= pad_best),
        ],
        limit >= pad_min,
    )


def rounding():
    distances()
    pruning()
    thresholds()


if __name__ == "__main__":
    rounding()
