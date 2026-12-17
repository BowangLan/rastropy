"""Elementary proofs for integer layout, panel order and the QAGSE stopping test."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def layout():
    n, i, j, a, b = z.Ints("n i j a b")
    region = [1 <= n, n <= 65536, i >= 0, i < n]
    for step in (256, 4096):
        start = step * (i / step)
        stop = z.If(start + step <= n, start + step, n)
        prove(
            f"{step} cell batch covers i once",
            [*region, a >= 0, step * a <= i, i < step * (a + 1)],
            z.And(start <= i, i < stop, stop <= n, stop - start <= step, step * a == start),
        )
    prove(
        "node pair slots",
        [*region, 0 <= a, a < 10, 0 <= b, b <= 1],
        z.And(21 * i < 21 * i + 1 + 2 * a + b, 21 * i + 1 + 2 * a + b < 21 * n),
    )
    flat = 441 * i + 21 * a + b
    prove(
        "two-dimensional node address and inverse",
        [*region, 0 <= a, a < 21, 0 <= b, b < 21],
        z.And(
            0 <= flat,
            flat < n * 441,
            flat / 441 == i,
            (flat / 21) % 21 == a,
            flat % 21 == b,
            8 * 441 * n < 2**31,
        ),
    )
    prove(
        "each noncentral node belongs to one pair",
        [0 < j, j < 21],
        z.And((j - 1) / 2 < 10, (j - 1) / 2 >= 0, j == 1 + 2 * ((j - 1) / 2) + (j - 1) % 2),
    )
    # Work with twice the physical coordinate, in half-pixel units.
    mid = z.Int("mid")
    prove(
        "exact edges and midpoint on the half-pixel grid",
        [-20000000 <= mid, mid <= 20000000],
        z.And(
            mid - 1 >= -(2**53),
            mid + 1 <= 2**53,
            (mid - 1) + (mid + 1) == 2 * mid,
            (mid + 1) - (mid - 1) == 2,
        ),
    )


def half_guard():
    # Order nonnegative finite binary64 numbers by their unsigned bit
    # patterns, mapping either zero to 0. An exponent step is 2**52.
    # For exponents 0 and 1 the unit is 2**-1074. Halving an odd
    # significand rounds up exactly when the retained low bit is odd.
    unit = 2**52
    limit = 2047 * unit
    e, actual, b = z.Ints("estimate_bits actual_bits bound_bits")
    half = z.If(b < 2 * unit, b / 2 + z.If(b % 4 == 3, 1, 0), b - unit)
    twice = z.If(e < unit, 2 * e, e + unit)
    prove(
        "strict half guard for nonnegative binary64 including gradual underflow",
        [
            0 <= e,
            e < limit,
            0 < b,
            b < limit,
            0 <= actual,
            actual < limit,
            e < half,
            actual <= twice,
        ],
        z.And(twice < limit, twice < b, actual < b),
    )


def stopping():
    error, actual, spread, tolerance = z.Reals("rust scipy spread tolerance")
    domain = [
        error >= 0,
        actual >= 0,
        actual <= 2 * error,
        2 * error < tolerance,
        2 * error < spread,
    ]
    prove(
        "accepted panel satisfies the QAGSE exit and avoids roundoff rejection",
        domain,
        z.And(actual <= tolerance, actual != spread, z.Not(actual > tolerance)),
    )
    # Bound the binary exponent of all positive weighted sums for two
    # nested panels. Each of the 21 positive Kronrod weights lies in
    # [2^-7, 1]. Use a single midpoint term for the lower bound, and
    # a factor 2^6 for the upper bound including all rounding errors.
    from fractions import Fraction

    assert (1 + Fraction(1, 2**53)) ** 32 * 21 < 64
    assert Fraction(1, 10**240) >= Fraction(1, 2**798)
    assert 10**100 <= 2**333
    lo, hi, depth = z.Ints("lo hi depth")
    prove(
        "normal positive panel totals and active error floor",
        [0 <= depth, depth <= 2, lo == -798 - 8 * depth, hi == 333 + 6 * depth],
        z.And(lo > -970, lo - 53 > -1022, hi < 1023),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    layout()
    half_guard()
    stopping()
